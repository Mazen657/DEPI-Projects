-- Run once on the Fitbite database. Safe to re-run.
CREATE TABLE IF NOT EXISTS diet_plans (
  plan_id        SERIAL PRIMARY KEY,
  user_id        INTEGER NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
  daily_calories INTEGER NOT NULL,
  goal_type      VARCHAR(20),
  notes          TEXT,
  source         VARCHAR(60),               -- which model/version produced the plan
  is_active      BOOLEAN NOT NULL DEFAULT TRUE,
  created_at     TIMESTAMP NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS diet_plans_user_active ON diet_plans (user_id, is_active, created_at DESC);

CREATE TABLE IF NOT EXISTS diet_plan_meals (
  plan_meal_id SERIAL PRIMARY KEY,
  plan_id      INTEGER NOT NULL REFERENCES diet_plans(plan_id) ON DELETE CASCADE,
  day_index    SMALLINT NOT NULL CHECK (day_index BETWEEN 1 AND 7),
  meal_type    VARCHAR(20) NOT NULL CHECK (meal_type IN ('breakfast','lunch','dinner','snack')),
  title        VARCHAR(120)
);

-- every item points at a row of foods: calories and macros are always computed from that table, never by the model
CREATE TABLE IF NOT EXISTS diet_plan_items (
  plan_item_id SERIAL PRIMARY KEY,
  plan_meal_id INTEGER NOT NULL REFERENCES diet_plan_meals(plan_meal_id) ON DELETE CASCADE,
  food_id      INTEGER NOT NULL REFERENCES foods(food_id),
  grams        NUMERIC(6,2) NOT NULL CHECK (grams > 0)
);
