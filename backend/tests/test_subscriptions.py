import unittest
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace
import time
import uuid
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.routes import subscriptions, super_admin
from app.core.security import create_access_token
from app.database import Base, get_db
from app.services import subscriptions as subscription_service
from app.models.models import (
    Clinic, ClinicSubscription, Role, StripePayment, StripePayout, SubscriptionPlan, User,
)
from app.services.subscriptions import currency_for_country, ensure_clinic_subscription


class SubscriptionTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        super_role = Role(name="SuperAdmin")
        admin_role = Role(name="Admin")
        self.db.add_all([super_role, admin_role])
        self.db.flush()
        self.clinic = Clinic(
            name="Clinic Billing",
            status="Active",
            email="billing@example.test",
            country="United States",
        )
        self.db.add(self.clinic)
        self.db.flush()
        self.super_admin = User(
            role_id=super_role.id,
            email="super@example.test",
            password_hash="test",
            full_name="Super Admin",
            is_active=True,
        )
        self.admin = User(
            role_id=admin_role.id,
            clinic_id=self.clinic.id,
            email="admin@example.test",
            password_hash="test",
            full_name="Clinic Admin",
            is_active=True,
        )
        self.db.add_all([self.super_admin, self.admin])
        self.db.commit()

        app = FastAPI()
        app.include_router(super_admin.router, prefix="/api")
        app.include_router(subscriptions.router, prefix="/api")
        app.include_router(subscriptions.webhook_router, prefix="/api")

        def override_get_db():
            session = Session(self.engine)
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.db.close()
        self.engine.dispose()

    def _auth_header(self, user):
        token = create_access_token(str(user.id), user.role.name)
        return {"Authorization": f"Bearer {token}"}

    def _paid_plan(self):
        plan = SubscriptionPlan(
            name="Growth",
            description="For growing clinics.",
            price=Decimal("25.00"),
            currency="USD",
            billing_interval="month",
            features=["Unlimited appointments"],
            is_active=True,
        )
        self.db.add(plan)
        self.db.commit()
        return plan

    def test_country_currency_maps_common_locales(self):
        self.assertEqual(currency_for_country("India"), "INR")
        self.assertEqual(currency_for_country("United States"), "USD")
        self.assertEqual(currency_for_country("United Kingdom"), "GBP")

    def test_super_admin_can_create_plans_and_clinic_admin_can_view_them(self):
        created = self.client.post(
            "/api/super-admin/subscription-plans",
            headers=self._auth_header(self.super_admin),
            json={
                "name": "Growth",
                "description": "For growing clinics.",
                "price": "25.00",
                "currency": "USD",
                "billing_interval": "month",
                "features": ["Unlimited appointments"],
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(created.json()["name"], "Growth")

        response = self.client.get(
            "/api/subscription",
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["subscription"]["plan"]["name"], "Free")
        self.assertEqual([plan["name"] for plan in response.json()["plans"]], ["Free", "Growth"])

    def test_super_admin_plan_list_uses_selected_currency_for_display(self):
        plan = self._paid_plan()
        subscription_service._latest_exchange_rate.cache_clear()
        with patch.object(
            subscription_service,
            "urlopen",
            return_value=BytesIO(b'{"date":"2026-12-04","rates":{"GBP":0.8}}'),
        ):
            response = self.client.get(
                "/api/super-admin/subscription-plans?currency=GBP",
                headers=self._auth_header(self.super_admin),
            )

        self.assertEqual(response.status_code, 200, response.text)
        localized_plan = next(item for item in response.json() if item["id"] == plan.id)
        self.assertEqual(localized_plan["price"], 25)
        self.assertEqual(localized_plan["currency"], "USD")
        self.assertEqual(localized_plan["local_price"], 20)
        self.assertEqual(localized_plan["local_currency"], "GBP")

    def test_super_admin_can_delete_an_unused_plan(self):
        plan = self._paid_plan()
        plan_id = plan.id
        response = self.client.delete(
            f"/api/super-admin/subscription-plans/{plan_id}",
            headers=self._auth_header(self.super_admin),
        )
        self.assertEqual(response.status_code, 204, response.text)
        self.db.expire_all()
        self.assertIsNone(self.db.get(SubscriptionPlan, plan_id))

    def test_free_and_assigned_plans_cannot_be_deleted(self):
        free_plan = self.client.get(
            "/api/super-admin/subscription-plans",
            headers=self._auth_header(self.super_admin),
        ).json()[0]
        free_response = self.client.delete(
            f"/api/super-admin/subscription-plans/{free_plan['id']}",
            headers=self._auth_header(self.super_admin),
        )
        self.assertEqual(free_response.status_code, 409)

        plan = self._paid_plan()
        self.db.add(ClinicSubscription(
            clinic_id=self.clinic.id,
            plan_id=plan.id,
            plan=plan.name,
            status="Active",
            start_date=date.today(),
        ))
        self.db.commit()
        assigned_response = self.client.delete(
            f"/api/super-admin/subscription-plans/{plan.id}",
            headers=self._auth_header(self.super_admin),
        )
        self.assertEqual(assigned_response.status_code, 409)
        self.assertIn("archive", assigned_response.json()["detail"].lower())

    def test_expired_paid_plan_returns_to_free_on_clinic_request(self):
        plan = self._paid_plan()
        subscription = ClinicSubscription(
            clinic_id=self.clinic.id,
            plan_id=plan.id,
            plan=plan.name,
            status="Active",
            start_date=date.today() - timedelta(days=31),
            expiry_date=date.today() - timedelta(days=3),
            stripe_subscription_id="sub_expired",
        )
        self.db.add(subscription)
        self.db.commit()

        response = self.client.get(
            "/api/subscription",
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["subscription"]["plan"]["name"], "Free")
        self.assertIsNone(response.json()["subscription"]["expiry_date"])

        self.db.refresh(subscription)
        self.assertIsNone(subscription.stripe_subscription_id)
        self.assertEqual(subscription.status, "Active")

    def test_paid_plan_remains_available_during_two_day_grace_period(self):
        plan = self._paid_plan()
        subscription = ClinicSubscription(
            clinic_id=self.clinic.id,
            plan_id=plan.id,
            plan=plan.name,
            status="Expired",
            start_date=date(2026, 1, 1),
            expiry_date=date(2026, 1, 31),
        )
        self.db.add(subscription)
        self.db.commit()

        updated, changed = ensure_clinic_subscription(self.db, self.clinic.id, date(2026, 2, 1))
        self.assertTrue(changed)
        self.assertEqual(updated.plan, "Growth")
        self.assertEqual(updated.status, "Past due")
        updated, changed = ensure_clinic_subscription(self.db, self.clinic.id, date(2026, 2, 2))
        self.assertFalse(changed)
        self.assertEqual(updated.plan, "Growth")
        updated, changed = ensure_clinic_subscription(self.db, self.clinic.id, date(2026, 2, 3))
        self.assertTrue(changed)
        self.assertEqual(updated.plan, "Free")
        self.assertIsNone(updated.expiry_date)

    def test_checkout_uses_configured_stripe_and_recurring_price(self):
        plan = self._paid_plan()
        session = SimpleNamespace(url="https://checkout.stripe.test/session")
        subscription_service._latest_exchange_rate.cache_clear()
        with (
            patch.object(subscriptions.settings, "stripe_secret_key", "sk_test_example"),
            patch.object(subscriptions.settings, "stripe_webhook_secret", "whsec_example"),
            patch.object(subscriptions.stripe.checkout.Session, "create", return_value=session) as create_session,
            patch.object(
                subscription_service,
                "urlopen",
                return_value=BytesIO(b'{"date":"2026-12-04","rates":{"GBP":0.8}}'),
            ),
        ):
            response = self.client.post(
                "/api/subscription/checkout",
                headers=self._auth_header(self.admin),
                json={"plan_id": plan.id, "preferred_currency": "GBP"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["checkout_url"], session.url)
        self.assertEqual(create_session.call_args.kwargs["mode"], "subscription")
        price_data = create_session.call_args.kwargs["line_items"][0]["price_data"]
        self.assertEqual(price_data["unit_amount"], 2000)
        self.assertEqual(price_data["currency"], "gbp")
        self.assertEqual(price_data["recurring"]["interval"], "month")
        self.assertEqual(price_data["tax_behavior"], "exclusive")
        self.assertEqual(price_data["product_data"]["tax_code"], "txcd_10103001")
        self.assertEqual(create_session.call_args.kwargs["automatic_tax"], {"enabled": True})
        self.assertEqual(create_session.call_args.kwargs["billing_address_collection"], "required")
        self.assertEqual(create_session.call_args.kwargs["tax_id_collection"], {"enabled": True})

    def test_checkout_reports_missing_stripe_configuration(self):
        plan = self._paid_plan()
        with (
            patch.object(subscriptions.settings, "stripe_secret_key", None),
            patch.object(subscriptions.settings, "stripe_webhook_secret", None),
        ):
            response = self.client.post(
                "/api/subscription/checkout",
                headers=self._auth_header(self.admin),
                json={"plan_id": plan.id},
            )
        self.assertEqual(response.status_code, 503)

    def test_paid_plan_can_be_activated_without_payment_when_stripe_is_unconfigured(self):
        plan = self._paid_plan()
        with (
            patch.object(subscriptions.settings, "stripe_secret_key", None),
            patch.object(subscriptions.settings, "stripe_webhook_secret", None),
        ):
            response = self.client.post(
                "/api/subscription/select",
                headers=self._auth_header(self.admin),
                json={"plan_id": plan.id},
            )
        self.assertEqual(response.status_code, 200, response.text)
        subscription = response.json()["subscription"]
        self.assertEqual(subscription["plan"]["id"], plan.id)
        self.assertEqual(subscription["status"], "Active")
        self.assertEqual(subscription["expiry_date"], subscriptions._billing_expiry_date(date.today(), "month").isoformat())
        self.db.expire_all()
        persisted = self.db.scalar(select(ClinicSubscription).where(
            ClinicSubscription.clinic_id == self.clinic.id,
        ))
        self.assertEqual(persisted.plan_id, plan.id)
        self.assertIsNone(persisted.stripe_subscription_id)
        activation_invoice = self.db.scalar(select(StripePayment).where(
            StripePayment.clinic_id == self.clinic.id,
        ))
        self.assertEqual(activation_invoice.status, "Demo - no charge")
        self.assertEqual(activation_invoice.amount, Decimal("25.00"))
        self.assertEqual(activation_invoice.currency, "USD")
        payments_response = self.client.get(
            "/api/subscription/payments",
            headers=self._auth_header(self.admin),
        )
        self.assertIsNone(payments_response.json()["items"][0]["total_amount"])
        self.assertEqual(payments_response.json()["items"][0]["collected_amount"], 0)
        self.assertEqual(
            payments_response.json()["items"][0]["subtotal_amount"],
            25,
        )

    def test_demo_checkout_records_stripe_tax_when_tax_is_configured(self):
        plan = self._paid_plan()
        calculation = SimpleNamespace(tax_amount_exclusive=250)
        with (
            patch.object(subscriptions.settings, "stripe_secret_key", "sk_test_example"),
            patch.object(subscriptions.settings, "stripe_webhook_secret", None),
            patch.object(
                subscription_service.stripe.tax.Calculation,
                "create",
                return_value=calculation,
            ) as create_calculation,
        ):
            response = self.client.post(
                "/api/subscription/select",
                headers=self._auth_header(self.admin),
                json={"plan_id": plan.id},
            )

        self.assertEqual(response.status_code, 200, response.text)
        invoice = self.db.scalar(select(StripePayment))
        self.assertEqual(invoice.tax_amount, Decimal("2.50"))
        self.assertEqual(invoice.amount, Decimal("27.50"))
        self.assertEqual(invoice.status, "Demo - no charge")
        tax_request = create_calculation.call_args.kwargs
        self.assertEqual(tax_request["currency"], "usd")
        self.assertEqual(tax_request["line_items"][0]["tax_behavior"], "exclusive")
        self.assertEqual(tax_request["customer_details"]["address"]["country"], "US")
        payment = self.client.get(
            "/api/subscription/payments",
            headers=self._auth_header(self.admin),
        ).json()["items"][0]
        self.assertEqual(payment["subtotal_amount"], 25)
        self.assertEqual(payment["tax_amount"], 2.5)
        self.assertEqual(payment["total_amount"], 27.5)
        self.assertEqual(payment["collected_amount"], 0)

    def test_international_demo_plan_uses_country_currency_and_converted_price(self):
        plan = self._paid_plan()
        self.clinic.country = "India"
        self.db.commit()
        response_data = b'{"date":"2026-12-04","rates":{"INR":84.0}}'
        subscription_service._latest_exchange_rate.cache_clear()

        with (
            patch.object(subscriptions.settings, "stripe_secret_key", None),
            patch.object(subscriptions.settings, "stripe_webhook_secret", None),
            patch.object(
                subscription_service,
                "urlopen",
                return_value=BytesIO(response_data),
            ),
        ):
            plans_response = self.client.get(
                "/api/subscription",
                headers=self._auth_header(self.admin),
            )
            response = self.client.post(
                "/api/subscription/select",
                headers=self._auth_header(self.admin),
                json={"plan_id": plan.id},
            )

        self.assertEqual(plans_response.status_code, 200, plans_response.text)
        localized_plan = next(
            item for item in plans_response.json()["plans"] if item["id"] == plan.id
        )
        self.assertEqual(localized_plan["local_price"], 2100)
        self.assertEqual(localized_plan["local_currency"], "INR")
        self.assertEqual(response.status_code, 200, response.text)
        invoice = self.db.scalar(select(StripePayment).where(
            StripePayment.clinic_id == self.clinic.id,
        ))
        self.assertEqual(invoice.amount, Decimal("2100.00"))
        self.assertEqual(invoice.currency, "INR")

    def test_clinic_currency_preference_overrides_country_currency(self):
        plan = self._paid_plan()
        self.clinic.country = "India"
        self.db.commit()
        subscription_service._latest_exchange_rate.cache_clear()

        with (
            patch.object(
                subscription_service,
                "urlopen",
                return_value=BytesIO(b'{"date":"2026-12-04","rates":{"GBP":0.8}}'),
            ),
        ):
            plans_response = self.client.get(
                "/api/subscription?currency=GBP",
                headers=self._auth_header(self.admin),
            )
            response = self.client.post(
                "/api/subscription/select",
                headers=self._auth_header(self.admin),
                json={"plan_id": plan.id, "preferred_currency": "GBP"},
            )

        localized_plan = next(
            item for item in plans_response.json()["plans"] if item["id"] == plan.id
        )
        self.assertEqual(localized_plan["local_price"], 20)
        self.assertEqual(localized_plan["local_currency"], "GBP")
        self.assertEqual(response.status_code, 200, response.text)
        invoice = self.db.scalar(select(StripePayment).where(
            StripePayment.clinic_id == self.clinic.id,
        ))
        self.assertEqual(invoice.amount, Decimal("20.00"))
        self.assertEqual(invoice.currency, "GBP")

    def test_paid_plan_cannot_bypass_configured_stripe_checkout(self):
        plan = self._paid_plan()
        with (
            patch.object(subscriptions.settings, "stripe_secret_key", "sk_test_example"),
            patch.object(subscriptions.settings, "stripe_webhook_secret", "whsec_example"),
        ):
            response = self.client.post(
                "/api/subscription/select",
                headers=self._auth_header(self.admin),
                json={"plan_id": plan.id},
            )
        self.assertEqual(response.status_code, 409)

    def test_billing_expiry_handles_month_end_and_leap_day(self):
        self.assertEqual(
            subscriptions._billing_expiry_date(date(2026, 1, 31), "month"),
            date(2026, 2, 28),
        )
        self.assertEqual(
            subscriptions._billing_expiry_date(date(2024, 2, 29), "year"),
            date(2025, 2, 28),
        )

    def test_clinic_can_switch_manual_subscription_to_free(self):
        plan = self._paid_plan()
        self.db.add(ClinicSubscription(
            clinic_id=self.clinic.id,
            plan_id=plan.id,
            plan=plan.name,
            status="Active",
            start_date=date.today(),
            expiry_date=date.today() + timedelta(days=30),
        ))
        self.db.commit()

        response = self.client.post(
            "/api/subscription/free",
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(response.status_code, 200, response.text)
        subscription = response.json()["subscription"]
        self.assertEqual(subscription["plan"]["name"], "Free")
        self.assertIsNone(subscription["expiry_date"])

    def test_clinic_cannot_switch_to_free_while_stripe_subscription_is_active(self):
        plan = self._paid_plan()
        self.db.add(ClinicSubscription(
            clinic_id=self.clinic.id,
            plan_id=plan.id,
            plan=plan.name,
            status="Active",
            start_date=date.today(),
            stripe_subscription_id="sub_active",
        ))
        self.db.commit()

        response = self.client.post(
            "/api/subscription/free",
            headers=self._auth_header(self.admin),
        )
        self.assertEqual(response.status_code, 409)
        self.db.expire_all()
        subscription = self.db.scalar(select(ClinicSubscription).where(
            ClinicSubscription.clinic_id == self.clinic.id,
        ))
        self.assertEqual(subscription.stripe_subscription_id, "sub_active")
        self.assertEqual(subscription.plan_id, plan.id)

    def test_verified_stripe_subscription_update_syncs_the_clinic_plan(self):
        plan = self._paid_plan()
        stripe_subscription = {
            "id": "sub_webhook",
            "customer": "cus_clinic",
            "status": "active",
            "metadata": {"clinic_id": str(self.clinic.id), "plan_id": str(plan.id)},
            "current_period_start": int(time.time()),
            "current_period_end": int(time.time()) + 30 * 24 * 60 * 60,
        }
        event = SimpleNamespace(
            type="customer.subscription.updated",
            data=SimpleNamespace(object=stripe_subscription),
        )
        with (
            patch.object(subscriptions.settings, "stripe_secret_key", "sk_test_example"),
            patch.object(subscriptions.settings, "stripe_webhook_secret", "whsec_example"),
            patch.object(subscriptions.stripe.Webhook, "construct_event", return_value=event),
        ):
            response = self.client.post(
                "/api/stripe/webhook",
                content=b"{}",
                headers={"Stripe-Signature": "test_signature"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        subscription = self.db.scalar(
            select(ClinicSubscription).where(ClinicSubscription.clinic_id == self.clinic.id)
        )
        self.assertEqual(subscription.plan_id, plan.id)
        self.assertEqual(subscription.plan, "Growth")
        self.assertEqual(subscription.stripe_customer_id, "cus_clinic")
        self.assertEqual(subscription.stripe_subscription_id, "sub_webhook")

    def test_paid_invoice_webhook_records_payment_once(self):
        plan = self._paid_plan()
        self.db.add(ClinicSubscription(
            clinic_id=self.clinic.id,
            plan_id=plan.id,
            plan=plan.name,
            status="Active",
            start_date=date.today(),
            stripe_customer_id="cus_clinic",
            stripe_subscription_id="sub_invoice",
        ))
        self.db.commit()
        invoice = {
            "id": "in_test_payment",
            "subscription": "sub_invoice",
            "customer": "cus_clinic",
            "currency": "usd",
            "amount_paid": 2750,
            "total": 2750,
            "total_excluding_tax": 2500,
            "total_taxes": [{"amount": 250}],
            "payment_intent": "pi_test_payment",
            "status_transitions": {"paid_at": int(time.time())},
        }
        event = SimpleNamespace(
            type="invoice.paid",
            data=SimpleNamespace(object=invoice),
        )
        with (
            patch.object(subscriptions.settings, "stripe_secret_key", "sk_test_example"),
            patch.object(subscriptions.settings, "stripe_webhook_secret", "whsec_example"),
            patch.object(subscriptions.stripe.Webhook, "construct_event", return_value=event),
        ):
            for _ in range(2):
                response = self.client.post(
                    "/api/stripe/webhook",
                    content=b"{}",
                    headers={"Stripe-Signature": "test_signature"},
                )
                self.assertEqual(response.status_code, 200, response.text)

        payments = self.db.scalars(select(StripePayment)).all()
        self.assertEqual(len(payments), 1)
        self.assertEqual(payments[0].amount, Decimal("27.50"))
        self.assertEqual(payments[0].status, "Paid")
        self.assertEqual(payments[0].stripe_payment_intent_id, "pi_test_payment")
        self.assertEqual(payments[0].tax_amount, Decimal("2.50"))

    def test_super_admin_can_payout_all_available_balance_idempotently(self):
        request_id = str(uuid.uuid4())
        stripe_balance = SimpleNamespace(
            available=[SimpleNamespace(currency="usd", amount=4321)],
        )
        stripe_payout = SimpleNamespace(id="po_test_payout", status="pending")
        with (
            patch.object(super_admin.settings, "stripe_secret_key", "sk_test_example"),
            patch.object(super_admin.stripe.Balance, "retrieve", return_value=stripe_balance) as get_balance,
            patch.object(super_admin.stripe.Payout, "create", return_value=stripe_payout) as create_payout,
        ):
            for _ in range(2):
                response = self.client.post(
                    "/api/super-admin/payments/payout",
                    headers=self._auth_header(self.super_admin),
                    json={"request_id": request_id},
                )
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["payouts"][0]["amount"], 43.21)

        self.assertEqual(get_balance.call_count, 1)
        self.assertEqual(create_payout.call_count, 1)
        self.assertEqual(create_payout.call_args.kwargs["amount"], 4321)
        self.assertEqual(create_payout.call_args.kwargs["currency"], "usd")
        self.assertEqual(self.db.scalar(select(StripePayout.id).limit(1)), 1)

    def test_super_admin_payment_page_reports_refunded_revenue(self):
        self.db.add(StripePayment(
            clinic_id=self.clinic.id,
            stripe_invoice_id="in_refunded_payment",
            stripe_payment_intent_id="pi_refunded_payment",
            plan_name="Growth",
            amount=Decimal("25.00"),
            tax_amount=Decimal("2.50"),
            refunded_amount=Decimal("5.00"),
            currency="USD",
            status="Partially refunded",
        ))
        self.db.commit()
        with patch.object(super_admin.settings, "stripe_secret_key", None):
            response = self.client.get(
                "/api/super-admin/payments",
                headers=self._auth_header(self.super_admin),
            )
            unauthorized = self.client.get(
                "/api/super-admin/payments",
                headers=self._auth_header(self.admin),
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["total"], 1)
        self.assertEqual(response.json()["items"][0]["refunded_amount"], 5)
        self.assertEqual(response.json()["items"][0]["subtotal_amount"], 22.5)
        self.assertEqual(response.json()["items"][0]["tax_amount"], 2.5)
        self.assertEqual(response.json()["items"][0]["total_amount"], 25)
        self.assertEqual(response.json()["items"][0]["collected_amount"], 20)
        self.assertEqual(response.json()["revenue"][0]["amount"], 18)
        self.assertEqual(unauthorized.status_code, 403)

    def test_clinic_admin_can_download_only_their_own_invoice_records(self):
        other_clinic = Clinic(name="Another Clinic", status="Active", email="other@example.test")
        self.db.add(other_clinic)
        self.db.flush()
        for clinic, invoice_id in (
            (self.clinic, "in_current_clinic"),
            (other_clinic, "in_other_clinic"),
        ):
            self.db.add(StripePayment(
                clinic_id=clinic.id,
                stripe_invoice_id=invoice_id,
                plan_name="Growth",
                amount=Decimal("25.00"),
                refunded_amount=Decimal("0.00"),
                currency="USD",
                status="Paid",
            ))
        self.db.commit()

        response = self.client.get(
            "/api/subscription/payments",
            headers=self._auth_header(self.admin),
        )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["total"], 1)
        self.assertEqual(response.json()["clinic"]["name"], self.clinic.name)
        self.assertEqual(response.json()["items"][0]["invoice_id"], "INV-1001")
        self.assertEqual(response.json()["items"][0]["amount"], 25)
        self.assertEqual(response.json()["items"][0]["currency"], "USD")

    def test_super_admin_plan_assignment_creates_a_no_charge_invoice(self):
        plan = self._paid_plan()
        payload = {
            "plan": plan.name,
            "status": "Active",
            "start_date": date.today().isoformat(),
            "expiry_date": (date.today() + timedelta(days=30)).isoformat(),
        }

        response = self.client.put(
            f"/api/super-admin/subscriptions/{self.clinic.id}",
            headers=self._auth_header(self.super_admin),
            json=payload,
        )
        self.assertEqual(response.status_code, 200, response.text)

        response = self.client.put(
            f"/api/super-admin/subscriptions/{self.clinic.id}",
            headers=self._auth_header(self.super_admin),
            json=payload,
        )
        self.assertEqual(response.status_code, 200, response.text)

        invoice = self.db.scalar(select(StripePayment).where(
            StripePayment.clinic_id == self.clinic.id,
        ))
        self.assertEqual(invoice.status, "Manual - no charge")
        self.assertEqual(invoice.amount, Decimal("25.00"))
        self.assertEqual(self.db.scalar(select(func.count()).select_from(StripePayment)), 1)

        payments = self.client.get(
            "/api/super-admin/payments",
            headers=self._auth_header(self.super_admin),
        )
        self.assertEqual(payments.status_code, 200, payments.text)
        self.assertEqual(payments.json()["items"][0]["invoice_id"], "INV-1001")
        self.assertEqual(payments.json()["items"][0]["amount"], 25)
        self.assertEqual(payments.json()["items"][0]["currency"], "USD")
        self.assertEqual(payments.json()["revenue"], [])

    def test_stripe_webhook_rejects_invalid_signatures(self):
        with (
            patch.object(subscriptions.settings, "stripe_secret_key", "sk_test_example"),
            patch.object(subscriptions.settings, "stripe_webhook_secret", "whsec_example"),
        ):
            response = self.client.post(
                "/api/stripe/webhook",
                content=b"{}",
                headers={"Stripe-Signature": "invalid"},
            )
        self.assertEqual(response.status_code, 400)
