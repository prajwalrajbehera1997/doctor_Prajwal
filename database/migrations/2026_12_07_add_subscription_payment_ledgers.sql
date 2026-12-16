CREATE TABLE IF NOT EXISTS stripe_payments (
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

CREATE TABLE IF NOT EXISTS stripe_payouts (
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
