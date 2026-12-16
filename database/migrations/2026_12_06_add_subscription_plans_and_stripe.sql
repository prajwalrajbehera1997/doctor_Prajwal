CREATE TABLE subscription_plans (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(30) NOT NULL UNIQUE,
  description VARCHAR(500) NOT NULL DEFAULT '',
  price DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  currency CHAR(3) NOT NULL DEFAULT 'INR',
  billing_interval VARCHAR(10) NOT NULL DEFAULT 'month',
  features JSON NOT NULL,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO subscription_plans
  (name, description, price, currency, billing_interval, features, is_active)
VALUES
  ('Free', 'Essential tools to get started.', 0.00, 'INR', 'month',
   JSON_ARRAY('Manage appointments', 'Clinic dashboard'), TRUE);

INSERT INTO subscription_plans
  (name, description, price, currency, billing_interval, features, is_active)
SELECT DISTINCT plan, 'Legacy plan. Review pricing before making this plan available.',
       0.00, 'INR', 'month', JSON_ARRAY(), FALSE
FROM clinic_subscriptions
WHERE plan <> 'Free'
  AND plan NOT IN (SELECT name FROM subscription_plans);

ALTER TABLE clinic_subscriptions
  ADD COLUMN plan_id INT NULL,
  ADD COLUMN stripe_customer_id VARCHAR(255) NULL,
  ADD COLUMN stripe_subscription_id VARCHAR(255) NULL,
  ADD CONSTRAINT fk_clinic_subscription_plan
    FOREIGN KEY (plan_id) REFERENCES subscription_plans(id),
  ADD UNIQUE INDEX uq_clinic_subscription_stripe_id (stripe_subscription_id);

UPDATE clinic_subscriptions AS clinic_subscription
JOIN subscription_plans AS subscription_plan
  ON subscription_plan.name = clinic_subscription.plan
SET clinic_subscription.plan_id = subscription_plan.id;

CREATE TABLE stripe_payments (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  clinic_id BIGINT NOT NULL,
  stripe_invoice_id VARCHAR(255) NOT NULL UNIQUE,
  stripe_payment_intent_id VARCHAR(255),
  plan_name VARCHAR(30) NOT NULL,
  amount DECIMAL(12,2) NOT NULL,
  refunded_amount DECIMAL(12,2) NOT NULL DEFAULT 0.00,
  currency CHAR(3) NOT NULL,
  status VARCHAR(20) NOT NULL,
  paid_at DATETIME,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_stripe_payment_clinic FOREIGN KEY (clinic_id) REFERENCES clinics(id),
  INDEX idx_stripe_payment_clinic (clinic_id),
  INDEX idx_stripe_payment_status (status)
);

CREATE TABLE stripe_payouts (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  stripe_payout_id VARCHAR(255) NOT NULL UNIQUE,
  request_id CHAR(36) NOT NULL,
  amount DECIMAL(12,2) NOT NULL,
  currency CHAR(3) NOT NULL,
  status VARCHAR(20) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE INDEX uq_stripe_payout_request_currency (request_id, currency),
  INDEX idx_stripe_payout_status (status)
);
