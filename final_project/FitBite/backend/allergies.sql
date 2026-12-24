-- Food allergies per user (safe to run more than once)
CREATE TABLE IF NOT EXISTS user_allergies (
  user_id    INTEGER PRIMARY KEY REFERENCES profiles(user_id) ON DELETE CASCADE,
  allergens  TEXT[] NOT NULL DEFAULT '{}',   -- keys: peanuts, tree_nuts, milk, eggs, gluten, fish, shellfish, soy, sesame
  other_text VARCHAR(300) NOT NULL DEFAULT '', -- anything else, free text (comma separated)
  updated_at TIMESTAMP NOT NULL DEFAULT now()
);
