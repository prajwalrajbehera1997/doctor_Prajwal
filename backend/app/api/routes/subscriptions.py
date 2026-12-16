import calendar
import logging
from datetime import date, datetime, timezone
from decimal import Decimal

import stripe
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.config import settings
from app.database import get_db
from app.models.models import Clinic, ClinicSubscription, StripePayment, StripePayout, SubscriptionPlan, User
from app.schemas.schemas import SubscriptionCheckoutRequest
from app.services.subscriptions import (
    add_no_charge_activation_invoice,
    amount_from_minor_units,
    calculate_subscription_tax,
    CountryCurrencyError,
    convert_plan_price,
    ExchangeRateError,
    ensure_clinic_subscription,
    ensure_free_plan,
    invoice_amount_breakdown,
    invoice_number_for,
    minor_unit_exponent,
    StripeTaxCalculationError,
)

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/subscription",
    tags=["Subscription"],
    dependencies=[Depends(require_roles("Admin"))],
)
webhook_router = APIRouter(prefix="/stripe", tags=["Stripe"])

def _minor_units(amount: Decimal, currency: str) -> int:
    return int(amount * (10 ** minor_unit_exponent(currency)))


def _billing_expiry_date(start_date: date, interval: str) -> date:
    if interval == "year":
        try:
            return start_date.replace(year=start_date.year + 1)
        except ValueError:
            return start_date.replace(year=start_date.year + 1, day=28)
    year = start_date.year + (start_date.month == 12)
    month = 1 if start_date.month == 12 else start_date.month + 1
    day = min(start_date.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _plan_payload(plan: SubscriptionPlan) -> dict:
    return {
        "id": plan.id,
        "name": plan.name,
        "description": plan.description,
        "price": plan.price,
        "currency": plan.currency,
        "billing_interval": plan.billing_interval,
        "features": plan.features or [],
        "is_active": plan.is_active,
    }


def _localized_price(
    plan: SubscriptionPlan,
    country: str | None,
    preferred_currency: str | None = None,
) -> tuple[Decimal, str, Decimal, date]:
    try:
        return convert_plan_price(
            plan.price,
            plan.currency,
            country,
            preferred_currency,
        )
    except CountryCurrencyError as exc:
        raise HTTPException(422, str(exc)) from exc
    except ExchangeRateError as exc:
        logger.exception("Could not localize subscription plan %s", plan.name)
        raise HTTPException(503, "Local subscription prices are temporarily unavailable.") from exc


def _subscription_tax(amount: Decimal, currency: str, clinic: Clinic) -> Decimal | None:
    try:
        return calculate_subscription_tax(amount, currency, clinic)
    except CountryCurrencyError as exc:
        raise HTTPException(422, str(exc)) from exc
    except StripeTaxCalculationError as exc:
        logger.exception("Could not calculate subscription tax for clinic %s", clinic.id)
        raise HTTPException(503, str(exc)) from exc


def _localized_plan_payload(
    plan: SubscriptionPlan,
    country: str | None,
    preferred_currency: str | None,
) -> dict:
    amount, currency, _, rate_date = _localized_price(
        plan,
        country,
        preferred_currency,
    )
    return {
        **_plan_payload(plan),
        "local_price": amount,
        "local_currency": currency,
        "price_rate_date": rate_date,
    }


def _subscription_payload(db: Session, clinic_id: int) -> dict:
    subscription, changed = ensure_clinic_subscription(db, clinic_id)
    if changed:
        db.commit()
        db.refresh(subscription)
    plan = db.get(SubscriptionPlan, subscription.plan_id) if subscription.plan_id else None
    if not plan:
        plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.name == subscription.plan))
    return {
        "plan": _plan_payload(plan) if plan else {
            "id": None,
            "name": subscription.plan,
            "description": "",
            "price": Decimal("0.00"),
            "currency": "INR",
            "billing_interval": "month",
            "features": [],
            "is_active": True,
        },
        "status": subscription.status,
        "start_date": subscription.start_date,
        "expiry_date": subscription.expiry_date,
        "can_manage_billing": bool(subscription.stripe_customer_id),
        "has_active_stripe_subscription": bool(subscription.stripe_subscription_id),
        "clinic_name": db.scalar(select(Clinic.name).where(Clinic.id == clinic_id)),
    }


@router.get("")
def get_subscription(
    currency: str | None = Query(default=None, min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    free_plan = ensure_free_plan(db)
    subscription = _subscription_payload(db, user.clinic_id)
    clinic = db.get(Clinic, user.clinic_id)
    if not clinic:
        raise HTTPException(404, "Clinic not found")
    plans = db.scalars(
        select(SubscriptionPlan)
        .where(SubscriptionPlan.is_active.is_(True))
        .order_by(SubscriptionPlan.price, SubscriptionPlan.name)
    ).all()
    if not any(plan.id == free_plan.id for plan in plans):
        plans.insert(0, free_plan)
    db.commit()
    return {
        "subscription": subscription,
        "plans": [
            _localized_plan_payload(plan, clinic.country, currency)
            for plan in plans
        ],
        "stripe_configured": bool(settings.stripe_secret_key and settings.stripe_webhook_secret),
    }


@router.get("/payments")
def list_clinic_subscription_payments(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    clinic = db.get(Clinic, user.clinic_id)
    if not clinic:
        raise HTTPException(404, "Clinic not found")
    offset = (page - 1) * page_size
    total = db.scalar(
        select(func.count(StripePayment.id)).where(StripePayment.clinic_id == clinic.id)
    ) or 0
    payments = db.scalars(
        select(StripePayment)
        .where(StripePayment.clinic_id == clinic.id)
        .order_by(StripePayment.created_at.desc(), StripePayment.id.desc())
        .offset(offset)
        .limit(page_size)
    ).all()
    return {
        "items": [
            {
                "id": payment.id,
                "plan_name": payment.plan_name,
                "amount": payment.amount,
                **invoice_amount_breakdown(payment),
                "refunded_amount": payment.refunded_amount,
                "currency": payment.currency,
                "status": payment.status,
                "paid_at": payment.paid_at,
                "created_at": payment.created_at,
                "invoice_id": invoice_number_for(payment.id),
            }
            for payment in payments
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "clinic": {
            "name": clinic.name,
            "clinic_type": clinic.clinic_type,
            "email": clinic.email,
            "phone": clinic.phone,
            "address": clinic.address,
            "city": clinic.city,
            "state": clinic.state,
            "country": clinic.country,
            "postal_code": clinic.postal_code,
        },
    }


@router.post("/checkout")
def create_checkout_session(
    payload: SubscriptionCheckoutRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    plan = db.get(SubscriptionPlan, payload.plan_id)
    if not plan or not plan.is_active:
        raise HTTPException(404, "This subscription plan is unavailable")
    if plan.name == "Free" or plan.price <= 0:
        raise HTTPException(422, "The Free plan does not require checkout")
    if not settings.stripe_secret_key or not settings.stripe_webhook_secret:
        raise HTTPException(503, "Stripe payments are not configured. Contact your platform administrator.")
    clinic = db.get(Clinic, user.clinic_id)
    if not clinic:
        raise HTTPException(404, "Clinic not found")
    current_subscription = db.scalar(
        select(ClinicSubscription).where(ClinicSubscription.clinic_id == clinic.id)
    )
    if current_subscription and current_subscription.stripe_subscription_id:
        raise HTTPException(
            409,
            "This clinic already has a Stripe subscription. Manage or cancel it before starting another plan.",
        )
    amount, currency, _, _ = _localized_price(
        plan,
        clinic.country,
        payload.preferred_currency,
    )

    stripe.api_key = settings.stripe_secret_key
    metadata = {"clinic_id": str(clinic.id), "plan_id": str(plan.id)}
    try:
        session = stripe.checkout.Session.create(
            mode="subscription",
            line_items=[{
                "price_data": {
                    "currency": currency.lower(),
                    "unit_amount": _minor_units(amount, currency),
                    "product_data": {
                        "name": f"SmartClinic {plan.name}",
                        "tax_code": "txcd_10103001",
                    },
                    "recurring": {"interval": plan.billing_interval},
                    "tax_behavior": "exclusive",
                },
                "quantity": 1,
            }],
            automatic_tax={"enabled": True},
            billing_address_collection="required",
            tax_id_collection={"enabled": True},
            customer_email=clinic.email,
            metadata=metadata,
            subscription_data={"metadata": metadata},
            success_url=f"{settings.frontend_url.rstrip('/')}/subscription?billing=success&plan_id={plan.id}",
            cancel_url=f"{settings.frontend_url.rstrip('/')}/subscription?billing=cancelled",
        )
    except stripe.StripeError:
        logger.exception("Could not create Stripe Checkout session for clinic %s", clinic.id)
        raise HTTPException(502, "Stripe could not start checkout. Please try again.")
    return {"checkout_url": session.url}


@router.post("/select")
def select_subscription_plan(
    payload: SubscriptionCheckoutRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if settings.stripe_secret_key and settings.stripe_webhook_secret:
        raise HTTPException(409, "Use secure checkout to activate a paid plan")
    plan = db.get(SubscriptionPlan, payload.plan_id)
    if not plan or not plan.is_active:
        raise HTTPException(404, "This subscription plan is unavailable")
    if plan.name == "Free" or plan.price <= 0:
        raise HTTPException(422, "Choose an active paid plan")
    clinic = db.get(Clinic, user.clinic_id)
    if not clinic:
        raise HTTPException(404, "Clinic not found")

    subscription, _ = ensure_clinic_subscription(db, clinic.id)
    if subscription.stripe_subscription_id:
        raise HTTPException(
            409,
            "This clinic already has a Stripe subscription. Manage or cancel it before changing plans.",
        )
    amount, currency, _, _ = _localized_price(
        plan,
        clinic.country,
        payload.preferred_currency,
    )
    tax_amount = _subscription_tax(amount, currency, clinic)
    start_date = date.today()
    subscription.plan_id = plan.id
    subscription.plan = plan.name
    subscription.status = "Active"
    subscription.start_date = start_date
    subscription.expiry_date = _billing_expiry_date(start_date, plan.billing_interval)
    add_no_charge_activation_invoice(
        db,
        clinic.id,
        plan,
        "Demo",
        amount,
        currency,
        tax_amount,
    )
    db.commit()
    return {"subscription": _subscription_payload(db, clinic.id)}


@router.post("/free")
def switch_to_free_plan(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    clinic = db.get(Clinic, user.clinic_id)
    if not clinic:
        raise HTTPException(404, "Clinic not found")
    subscription, _ = ensure_clinic_subscription(db, clinic.id)
    if subscription.stripe_subscription_id:
        raise HTTPException(
            409,
            "Cancel the active Stripe subscription through Manage billing before switching to Free.",
        )
    _set_free_plan(db, subscription)
    db.commit()
    return {"subscription": _subscription_payload(db, clinic.id)}


@router.post("/portal")
def create_billing_portal_session(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    subscription = db.scalar(
        select(ClinicSubscription).where(ClinicSubscription.clinic_id == user.clinic_id)
    )
    if not subscription or not subscription.stripe_customer_id:
        raise HTTPException(404, "No Stripe billing account is linked to this clinic")
    if not settings.stripe_secret_key:
        raise HTTPException(503, "Stripe payments are not configured. Contact your platform administrator.")
    stripe.api_key = settings.stripe_secret_key
    try:
        session = stripe.billing_portal.Session.create(
            customer=subscription.stripe_customer_id,
            return_url=f"{settings.frontend_url.rstrip('/')}/subscription",
        )
    except stripe.StripeError:
        logger.exception("Could not create Stripe billing portal session for clinic %s", user.clinic_id)
        raise HTTPException(502, "Stripe could not open billing management. Please try again.")
    return {"portal_url": session.url}


def _stripe_value(resource, key: str):
    if isinstance(resource, dict):
        return resource.get(key)
    return getattr(resource, key, None)


def _date_from_timestamp(timestamp) -> date | None:
    if timestamp is None:
        return None
    return datetime.fromtimestamp(int(timestamp), tz=timezone.utc).date()


def _invoice_tax_amount(invoice, currency: str) -> Decimal | None:
    tax_items = _stripe_value(invoice, "total_taxes")
    if tax_items is None:
        tax_items = _stripe_value(invoice, "total_tax_amounts")
    if tax_items is not None:
        tax_minor = sum(
            int(_stripe_value(item, "amount") or 0)
            for item in tax_items
        )
        return amount_from_minor_units(tax_minor, currency)

    total = _stripe_value(invoice, "total")
    total_excluding_tax = _stripe_value(invoice, "total_excluding_tax")
    if total is not None and total_excluding_tax is not None:
        return amount_from_minor_units(
            max(0, int(total) - int(total_excluding_tax)),
            currency,
        )
    return None


def _set_free_plan(db: Session, subscription: ClinicSubscription) -> None:
    free_plan = ensure_free_plan(db)
    subscription.plan_id = free_plan.id
    subscription.plan = free_plan.name
    subscription.status = "Active"
    subscription.start_date = date.today()
    subscription.expiry_date = None
    subscription.stripe_subscription_id = None


def _sync_stripe_subscription(db: Session, stripe_subscription) -> None:
    metadata = _stripe_value(stripe_subscription, "metadata") or {}
    stripe_subscription_id = _stripe_value(stripe_subscription, "id")
    subscription = db.scalar(
        select(ClinicSubscription).where(
            ClinicSubscription.stripe_subscription_id == stripe_subscription_id
        )
    )
    try:
        clinic_id = int(_stripe_value(metadata, "clinic_id")) if _stripe_value(metadata, "clinic_id") else None
        plan_id = int(_stripe_value(metadata, "plan_id")) if _stripe_value(metadata, "plan_id") else None
    except (TypeError, ValueError):
        clinic_id, plan_id = None, None
    if not subscription and clinic_id:
        if db.get(Clinic, clinic_id):
            clinic_subscription = db.scalar(
                select(ClinicSubscription).where(ClinicSubscription.clinic_id == clinic_id)
            )
            if (
                clinic_subscription
                and clinic_subscription.stripe_subscription_id
                and clinic_subscription.stripe_subscription_id != stripe_subscription_id
            ):
                logger.info(
                    "Ignoring stale Stripe subscription event %s for clinic %s",
                    stripe_subscription_id,
                    clinic_id,
                )
                return
            subscription, _ = ensure_clinic_subscription(db, clinic_id)
    if not subscription:
        logger.warning("Stripe subscription %s has no matching clinic", stripe_subscription_id)
        return

    stripe_status = _stripe_value(stripe_subscription, "status")
    plan = db.get(SubscriptionPlan, plan_id) if plan_id else None
    if plan:
        subscription.plan_id = plan.id
        subscription.plan = plan.name
    subscription.stripe_subscription_id = stripe_subscription_id
    subscription.stripe_customer_id = _stripe_value(stripe_subscription, "customer")
    subscription.start_date = (
        _date_from_timestamp(_stripe_value(stripe_subscription, "current_period_start"))
        or subscription.start_date
    )
    subscription.expiry_date = _date_from_timestamp(
        _stripe_value(stripe_subscription, "current_period_end")
    ) or subscription.expiry_date
    if stripe_status in {"canceled", "incomplete_expired"}:
        subscription.status = (
            "Active"
            if stripe_status == "canceled" and subscription.expiry_date and subscription.expiry_date >= date.today()
            else "Past due"
        )
        subscription.stripe_subscription_id = None
        return
    subscription.status = "Active" if stripe_status in {"active", "trialing"} else "Past due"


def _record_invoice_payment(db: Session, invoice, status: str) -> None:
    invoice_id = _stripe_value(invoice, "id")
    subscription_id = _stripe_value(invoice, "subscription")
    if not subscription_id:
        parent = _stripe_value(invoice, "parent")
        details = _stripe_value(parent, "subscription_details")
        subscription_id = _stripe_value(details, "subscription")
    subscription_id = _stripe_value(subscription_id, "id") or subscription_id
    customer_id = _stripe_value(_stripe_value(invoice, "customer"), "id") or _stripe_value(invoice, "customer")
    subscription = None
    if subscription_id:
        subscription = db.scalar(
            select(ClinicSubscription).where(
                ClinicSubscription.stripe_subscription_id == subscription_id
            )
        )
    if not subscription and customer_id:
        subscription = db.scalar(
            select(ClinicSubscription).where(
                ClinicSubscription.stripe_customer_id == customer_id
            )
        )
    if not subscription and subscription_id:
        stripe.api_key = settings.stripe_secret_key
        try:
            stripe_subscription = stripe.Subscription.retrieve(subscription_id)
        except stripe.StripeError:
            logger.exception("Could not retrieve Stripe subscription for invoice %s", invoice_id)
            raise HTTPException(502, "Could not verify the subscription for this invoice")
        _sync_stripe_subscription(db, stripe_subscription)
        subscription = db.scalar(
            select(ClinicSubscription).where(
                ClinicSubscription.stripe_subscription_id == subscription_id
            )
        )
    if not subscription:
        logger.warning("Stripe invoice %s has no matching clinic subscription", invoice_id)
        raise HTTPException(422, "The invoice is not linked to a clinic subscription")

    currency = _stripe_value(invoice, "currency") or "inr"
    minor_amount = _stripe_value(invoice, "amount_paid" if status == "Paid" else "amount_due") or 0
    tax_amount = _invoice_tax_amount(invoice, currency)
    transitions = _stripe_value(invoice, "status_transitions")
    paid_timestamp = _stripe_value(transitions, "paid_at") if status == "Paid" else None
    payment_intent = _stripe_value(invoice, "payment_intent")
    payment_intent_id = _stripe_value(payment_intent, "id") or payment_intent
    payment = db.scalar(
        select(StripePayment).where(StripePayment.stripe_invoice_id == invoice_id)
    )
    if not payment:
        payment = StripePayment(
            clinic_id=subscription.clinic_id,
            stripe_invoice_id=invoice_id,
            plan_name=subscription.plan,
            amount=amount_from_minor_units(int(minor_amount), currency),
            tax_amount=tax_amount,
            refunded_amount=Decimal("0.00"),
            currency=currency.upper(),
            status=status,
        )
        db.add(payment)
    elif payment.refunded_amount <= 0 and (payment.status != "Paid" or status == "Paid"):
        payment.clinic_id = subscription.clinic_id
        payment.plan_name = subscription.plan
        payment.amount = amount_from_minor_units(int(minor_amount), currency)
        if tax_amount is not None:
            payment.tax_amount = tax_amount
        payment.currency = currency.upper()
        payment.status = status
    if payment_intent_id:
        payment.stripe_payment_intent_id = payment_intent_id
    if status == "Paid" and paid_timestamp:
        payment.paid_at = datetime.fromtimestamp(int(paid_timestamp), tz=timezone.utc).replace(tzinfo=None)


def _sync_stripe_payout(db: Session, stripe_payout) -> None:
    payout_id = _stripe_value(stripe_payout, "id")
    payout = db.scalar(
        select(StripePayout).where(StripePayout.stripe_payout_id == payout_id)
    )
    if not payout:
        logger.info("Ignoring Stripe payout event %s; it was not created by SmartClinic", payout_id)
        return
    payout.status = _stripe_value(stripe_payout, "status") or payout.status


@webhook_router.post("/webhook")
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    db: Session = Depends(get_db),
):
    if not settings.stripe_webhook_secret or not settings.stripe_secret_key:
        raise HTTPException(503, "Stripe webhook signing is not configured")
    if not stripe_signature:
        raise HTTPException(400, "Missing Stripe signature")
    body = await request.body()
    try:
        event = stripe.Webhook.construct_event(
            body,
            stripe_signature,
            settings.stripe_webhook_secret,
        )
    except (ValueError, stripe.SignatureVerificationError):
        raise HTTPException(400, "Invalid Stripe webhook signature")

    event_type = _stripe_value(event, "type")
    data = _stripe_value(_stripe_value(event, "data"), "object")
    if event_type == "checkout.session.completed":
        if _stripe_value(data, "payment_status") not in {"paid", "no_payment_required"}:
            return {"received": True}
        stripe_subscription_id = _stripe_value(data, "subscription")
        if stripe_subscription_id:
            stripe.api_key = settings.stripe_secret_key
            try:
                stripe_subscription = stripe.Subscription.retrieve(stripe_subscription_id)
            except stripe.StripeError:
                logger.exception("Could not retrieve completed Stripe subscription %s", stripe_subscription_id)
                raise HTTPException(502, "Could not verify the completed Stripe subscription")
            _sync_stripe_subscription(db, stripe_subscription)
    elif event_type in {"customer.subscription.updated", "customer.subscription.deleted"}:
        _sync_stripe_subscription(db, data)
    elif event_type == "invoice.paid":
        _record_invoice_payment(db, data, "Paid")
    elif event_type == "invoice.payment_failed":
        _record_invoice_payment(db, data, "Failed")
    elif event_type == "charge.refunded":
        payment_intent = _stripe_value(_stripe_value(data, "payment_intent"), "id") or _stripe_value(data, "payment_intent")
        if payment_intent:
            payment = db.scalar(
                select(StripePayment).where(
                    StripePayment.stripe_payment_intent_id == payment_intent
                )
            )
            if payment:
                currency = _stripe_value(data, "currency") or payment.currency
                payment.refunded_amount = amount_from_minor_units(
                    int(_stripe_value(data, "amount_refunded") or 0),
                    currency,
                )
                payment.status = (
                    "Refunded"
                    if payment.refunded_amount >= payment.amount
                    else "Partially refunded"
                )
    elif event_type in {"payout.paid", "payout.failed", "payout.canceled"}:
        _sync_stripe_payout(db, data)
    db.commit()
    return {"received": True}
