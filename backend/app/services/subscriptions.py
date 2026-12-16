import json
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from urllib.parse import urlencode
from urllib.request import urlopen
from uuid import uuid4

from babel import Locale
from babel.core import get_global
from babel.numbers import get_territory_currencies
import stripe
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import Clinic, ClinicSubscription, StripePayment, SubscriptionPlan

COUNTRY_ALIASES = {
    "uk": "GB",
    "usa": "US",
    "united states of america": "US",
    "great britain": "GB",
    "england": "GB",
    "scotland": "GB",
    "wales": "GB",
    "northern ireland": "GB",
}
ZERO_DECIMAL_CURRENCIES = {
    "bif", "clp", "djf", "gnf", "jpy", "kmf", "krw", "mga", "pyg",
    "rwf", "ugx", "vnd", "vuv", "xaf", "xof", "xpf",
}
THREE_DECIMAL_CURRENCIES = {"bhd", "jod", "kwd", "omr", "tnd"}


class CountryCurrencyError(ValueError):
    pass


class ExchangeRateError(RuntimeError):
    pass


class StripeTaxCalculationError(RuntimeError):
    pass


def invoice_number_for(payment_id: int) -> str:
    return f"INV-{payment_id + 1000}"


def territory_code_for_country(country: str | None) -> str:
    normalized = (country or "").strip().casefold()
    if not normalized:
        raise CountryCurrencyError("Set the clinic country before calculating tax.")

    territories = Locale.parse("en").territories
    territory = COUNTRY_ALIASES.get(normalized)
    if territory is None:
        territory = next(
            (
                code for code, name in territories.items()
                if isinstance(name, str) and name.casefold() == normalized
            ),
            None,
        )
    if territory is None:
        raise CountryCurrencyError(
            "The clinic country is not recognized. Update it in the clinic profile."
        )
    return territory


def currency_for_country(country: str | None) -> str:
    territory = territory_code_for_country(country)
    currencies = get_territory_currencies(
        territory,
        start_date=date.today(),
        end_date=date.today(),
        tender=True,
    )
    if not currencies:
        raise CountryCurrencyError(
            "No active local currency is configured for the clinic country."
        )
    return currencies[0]


def calculate_subscription_tax(
    amount: Decimal,
    currency: str,
    clinic: Clinic,
) -> Decimal | None:
    if not settings.stripe_secret_key:
        return None

    territory = territory_code_for_country(clinic.country)
    address = {
        key: value
        for key, value in {
            "country": territory,
            "line1": clinic.address,
            "city": clinic.city,
            "state": clinic.state,
            "postal_code": clinic.postal_code,
        }.items()
        if value
    }
    stripe.api_key = settings.stripe_secret_key
    try:
        calculation = stripe.tax.Calculation.create(
            currency=currency.lower(),
            line_items=[{
                "amount": int(
                    (amount * (10 ** minor_unit_exponent(currency))).quantize(
                        Decimal("1"),
                        rounding=ROUND_HALF_UP,
                    )
                ),
                "reference": "subscription-plan",
                "tax_behavior": "exclusive",
                "tax_code": "txcd_10103001",
            }],
            customer_details={
                "address": address,
                "address_source": "billing",
            },
        )
    except stripe.StripeError as exc:
        raise StripeTaxCalculationError(
            "Stripe Tax could not calculate tax for this clinic address."
        ) from exc

    tax_minor = getattr(calculation, "tax_amount_exclusive", None)
    if tax_minor is None:
        raise StripeTaxCalculationError(
            "Stripe Tax returned no exclusive tax total for this plan."
        )
    return amount_from_minor_units(int(tax_minor), currency)


@lru_cache(maxsize=256)
def _latest_exchange_rate(
    source_currency: str,
    target_currency: str,
    requested_on: date,
) -> tuple[Decimal, date]:
    query = urlencode({
        "base": source_currency,
        "symbols": target_currency,
    })
    url = f"https://api.frankfurter.dev/v1/latest?{query}"
    try:
        with urlopen(url, timeout=8) as response:
            data = json.loads(response.read().decode("utf-8"))
        rate = Decimal(str(data["rates"][target_currency]))
        rate_date = date.fromisoformat(data["date"])
        if rate <= 0:
            raise ValueError("Exchange rate must be positive")
        return rate, rate_date
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ExchangeRateError(
            f"Could not retrieve the {source_currency}/{target_currency} exchange rate."
        ) from exc


def convert_plan_price(
    amount: Decimal,
    source_currency: str,
    country: str | None = None,
    target_currency: str | None = None,
) -> tuple[Decimal, str, Decimal, date]:
    target_currency = (
        target_currency.upper()
        if target_currency
        else currency_for_country(country)
    )
    source_currency = source_currency.upper()
    supported_currencies = get_global("all_currencies")
    if source_currency not in supported_currencies:
        raise ExchangeRateError("The plan currency is not a valid ISO currency code.")
    if target_currency not in supported_currencies:
        raise CountryCurrencyError("Choose a supported regional currency.")

    if source_currency == target_currency or amount == 0:
        rate, rate_date = Decimal("1"), date.today()
    else:
        rate, rate_date = _latest_exchange_rate(
            source_currency,
            target_currency,
            date.today(),
        )

    precision = minor_unit_exponent(target_currency)
    quantum = Decimal(1).scaleb(-precision)
    local_amount = (amount * rate).quantize(quantum, rounding=ROUND_HALF_UP)
    return local_amount, target_currency, rate, rate_date


def minor_unit_exponent(currency: str) -> int:
    normalized = currency.lower()
    if normalized in ZERO_DECIMAL_CURRENCIES:
        return 0
    if normalized in THREE_DECIMAL_CURRENCIES:
        return 3
    return 2


def amount_from_minor_units(amount: int, currency: str) -> Decimal:
    return Decimal(amount) / (10 ** minor_unit_exponent(currency))


def invoice_amount_breakdown(payment: StripePayment) -> dict:
    tax_amount = payment.tax_amount
    no_charge = "no charge" in payment.status.casefold()
    payment_status = payment.status.casefold()
    if tax_amount is not None:
        subtotal = payment.amount - tax_amount
        total = payment.amount
    elif no_charge:
        subtotal = payment.amount
        total = None
    else:
        subtotal = None
        total = payment.amount
    collected = (
        max(Decimal("0.000"), payment.amount - payment.refunded_amount)
        if not no_charge and payment_status in {"paid", "partially refunded", "refunded"}
        else Decimal("0.000")
    )
    return {
        "subtotal_amount": subtotal,
        "tax_amount": tax_amount,
        "total_amount": total,
        "collected_amount": collected,
    }


def add_no_charge_activation_invoice(
    db: Session,
    clinic_id: int,
    plan: SubscriptionPlan,
    source: str,
    amount: Decimal,
    currency: str,
    tax_amount: Decimal | None = None,
) -> StripePayment:
    invoice = StripePayment(
        clinic_id=clinic_id,
        stripe_invoice_id=f"SC-{source.upper()}-{uuid4().hex.upper()}",
        plan_name=plan.name,
        amount=amount + tax_amount if tax_amount is not None else amount,
        tax_amount=tax_amount,
        refunded_amount=Decimal("0.00"),
        currency=currency,
        status=f"{source} - no charge",
    )
    db.add(invoice)
    return invoice


def ensure_free_plan(db: Session) -> SubscriptionPlan:
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.name == "Free"))
    if plan:
        return plan
    plan = SubscriptionPlan(
        name="Free",
        description="Essential tools to get started.",
        price=Decimal("0.00"),
        currency="INR",
        billing_interval="month",
        features=["Manage appointments", "Clinic dashboard"],
        is_active=True,
    )
    db.add(plan)
    db.flush()
    return plan


def ensure_clinic_subscription(
    db: Session,
    clinic_id: int,
    today: date | None = None,
) -> tuple[ClinicSubscription, bool]:
    today = today or date.today()
    free_plan = ensure_free_plan(db)
    subscription = db.scalar(
        select(ClinicSubscription).where(ClinicSubscription.clinic_id == clinic_id)
    )
    changed = False
    if not subscription:
        subscription = ClinicSubscription(
            clinic_id=clinic_id,
            plan_id=free_plan.id,
            plan=free_plan.name,
            status="Active",
            start_date=today,
        )
        db.add(subscription)
        db.flush()
        return subscription, True

    if subscription.plan_id is None:
        matching_plan = db.scalar(
            select(SubscriptionPlan).where(SubscriptionPlan.name == subscription.plan)
        )
        if matching_plan:
            subscription.plan_id = matching_plan.id
            changed = True

    if subscription.status == "Expired" and subscription.expiry_date is None:
        subscription.expiry_date = today
        changed = True

    if subscription.expiry_date and today > subscription.expiry_date + timedelta(days=2):
        subscription.plan_id = free_plan.id
        subscription.plan = free_plan.name
        subscription.status = "Active"
        subscription.start_date = today
        subscription.expiry_date = None
        subscription.stripe_subscription_id = None
        changed = True
    elif (
        subscription.expiry_date
        and today > subscription.expiry_date
        and subscription.status in {"Active", "Expired"}
    ):
        subscription.status = "Past due"
        changed = True
    return subscription, changed


def refresh_expired_subscriptions(db: Session) -> bool:
    changed = False
    for clinic_id in db.scalars(select(Clinic.id)).all():
        _, subscription_changed = ensure_clinic_subscription(db, clinic_id)
        changed = changed or subscription_changed
    if changed:
        db.commit()
    return changed
