-- Run once on the Fitbite database. Safe to re-run.
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS avatar_path TEXT;
