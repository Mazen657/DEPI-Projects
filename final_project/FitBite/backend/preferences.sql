-- Food likes / dislikes per user (safe to run more than once)
CREATE TABLE IF NOT EXISTS user_food_preferences (
  user_id        INTEGER PRIMARY KEY REFERENCES profiles(user_id) ON DELETE CASCADE,
  disliked_ids   INTEGER[] NOT NULL DEFAULT '{}',      -- foods.food_id the user does not want in the plan
  disliked_other VARCHAR(300) NOT NULL DEFAULT '',     -- free text, comma separated
  liked_ids      INTEGER[] NOT NULL DEFAULT '{}',      -- foods.food_id the user wants in the plan
  liked_other    VARCHAR(300) NOT NULL DEFAULT '',     -- free text, comma separated
  updated_at     TIMESTAMP NOT NULL DEFAULT now()
);
