-- Run once on the Fitbite database (after schema.sql and onboarding.sql). Safe to re-run.
ALTER TABLE foods ADD COLUMN IF NOT EXISTS name_ar VARCHAR(100);

CREATE TABLE IF NOT EXISTS water_logs (
  log_id     SERIAL PRIMARY KEY,
  user_id    INTEGER NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
  log_date   DATE NOT NULL,
  amount_ml  INTEGER NOT NULL CHECK (amount_ml > 0),
  created_at TIMESTAMP NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS water_logs_user_date ON water_logs (user_id, log_date);

CREATE TABLE IF NOT EXISTS sleep_logs (
  log_id     SERIAL PRIMARY KEY,
  user_id    INTEGER NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
  sleep_date DATE NOT NULL,
  hours      NUMERIC(3,1) NOT NULL CHECK (hours >= 0 AND hours <= 24),
  UNIQUE (user_id, sleep_date)
);
