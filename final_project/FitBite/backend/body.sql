-- Run once on the Fitbite database. Safe to re-run.
-- One row per user per day; entering more values on the same day merges into that row.
CREATE TABLE IF NOT EXISTS body_measurements (
  measure_id  SERIAL PRIMARY KEY,
  user_id     INTEGER NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
  measured_on DATE NOT NULL,
  waist_cm    NUMERIC(5,1) CHECK (waist_cm BETWEEN 40 AND 250),
  hips_cm     NUMERIC(5,1) CHECK (hips_cm  BETWEEN 40 AND 250),
  chest_cm    NUMERIC(5,1) CHECK (chest_cm BETWEEN 40 AND 250),
  arm_cm      NUMERIC(4,1) CHECK (arm_cm   BETWEEN 10 AND 80),
  thigh_cm    NUMERIC(4,1) CHECK (thigh_cm BETWEEN 20 AND 120),
  calf_cm     NUMERIC(4,1) CHECK (calf_cm  BETWEEN 15 AND 80),
  created_at  TIMESTAMP NOT NULL DEFAULT now(),
  UNIQUE (user_id, measured_on)
);

-- values typed by hand from an InBody result sheet (separate from the uploaded files in inbody_reports)
CREATE TABLE IF NOT EXISTS inbody_entries (
  entry_id        SERIAL PRIMARY KEY,
  user_id         INTEGER NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
  measured_on     DATE NOT NULL,
  body_fat_pct    NUMERIC(4,1) CHECK (body_fat_pct   BETWEEN 2 AND 70),
  body_water_pct  NUMERIC(4,1) CHECK (body_water_pct BETWEEN 30 AND 80),
  protein_pct     NUMERIC(4,1) CHECK (protein_pct    BETWEEN 5 AND 30),
  bone_mass_kg    NUMERIC(4,2) CHECK (bone_mass_kg   BETWEEN 0.5 AND 10),
  created_at      TIMESTAMP NOT NULL DEFAULT now(),
  UNIQUE (user_id, measured_on)
);
