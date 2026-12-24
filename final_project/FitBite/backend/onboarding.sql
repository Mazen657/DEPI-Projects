-- Run once on the Fitbite database
ALTER TABLE profiles
  ADD COLUMN IF NOT EXISTS activity_level  VARCHAR(20),
  ADD COLUMN IF NOT EXISTS onboarding_done BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE goals ADD COLUMN IF NOT EXISTS goal_type VARCHAR(20);

CREATE TABLE IF NOT EXISTS inbody_reports (
  report_id     SERIAL PRIMARY KEY,
  user_id       INTEGER NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
  file_path     TEXT NOT NULL,
  original_name VARCHAR(255),
  content_type  VARCHAR(50),
  uploaded_at   TIMESTAMP NOT NULL DEFAULT now()
);
