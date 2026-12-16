INSERT INTO stripe_payments (
  clinic_id,
  stripe_invoice_id,
  plan_name,
  amount,
  refunded_amount,
  currency,
  status,
  paid_at,
  created_at
)
SELECT
  clinic_subscription.clinic_id,
  CONCAT('SC-MANUAL-', UPPER(REPLACE(UUID(), '-', ''))),
  subscription_plan.name,
  0.00,
  0.00,
  subscription_plan.currency,
  'Manual - no charge',
  NULL,
  CAST(clinic_subscription.start_date AS DATETIME)
FROM clinic_subscriptions AS clinic_subscription
JOIN subscription_plans AS subscription_plan
  ON subscription_plan.id = clinic_subscription.plan_id
WHERE subscription_plan.price > 0
  AND clinic_subscription.stripe_subscription_id IS NULL
  AND NOT EXISTS (
    SELECT 1
    FROM stripe_payments AS payment
    WHERE payment.clinic_id = clinic_subscription.clinic_id
  );
