from sqlalchemy import func, select

from app.database import SessionLocal
from app.models.models import Clinic, StripePayment, SubscriptionPlan
from app.services.subscriptions import convert_plan_price


def main() -> None:
    no_charge_zero_amount = (
        StripePayment.status.in_(("Demo - no charge", "Manual - no charge"))
        & (StripePayment.amount == 0)
    )
    with SessionLocal.begin() as db:
        pending_count = db.scalar(
            select(func.count()).select_from(StripePayment).where(no_charge_zero_amount)
        )
        entries = db.execute(
            select(StripePayment, Clinic, SubscriptionPlan)
            .join(Clinic, Clinic.id == StripePayment.clinic_id)
            .join(SubscriptionPlan, SubscriptionPlan.name == StripePayment.plan_name)
            .where(no_charge_zero_amount)
        ).all()
        if len(entries) != pending_count:
            raise RuntimeError(
                f"Could not match all zero-value activation records to clinics and plans "
                f"({len(entries)} of {pending_count})."
            )

        for payment, clinic, plan in entries:
            if plan.price <= 0:
                raise RuntimeError(
                    f"Plan {plan.name} has no positive price for activation invoice {payment.id}."
                )
            amount, currency, _, _ = convert_plan_price(
                plan.price,
                plan.currency,
                clinic.country,
            )
            payment.amount = amount
            payment.currency = currency

        print(f"Localized {len(entries)} historical activation invoice(s).")


if __name__ == "__main__":
    main()
