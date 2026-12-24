-- Run once on your existing database (adds login fields to profiles)
ALTER TABLE profiles
  ADD COLUMN IF NOT EXISTS email         VARCHAR(255),
  ADD COLUMN IF NOT EXISTS password_hash TEXT,
  ADD COLUMN IF NOT EXISTS created_at    TIMESTAMP DEFAULT now();

-- age / height / gender are optional at signup
ALTER TABLE profiles
  ALTER COLUMN age DROP NOT NULL,
  ALTER COLUMN height DROP NOT NULL,
  ALTER COLUMN gender DROP NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS profiles_email_key ON profiles (lower(email));
