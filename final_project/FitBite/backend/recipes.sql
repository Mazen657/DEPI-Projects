-- Recipes: complete dishes (moussaka, koshari...) built from rows of the `foods` table.
-- Nutrition is NEVER stored: it is computed from the ingredients, so it always agrees with `foods`.
-- Safe to run more than once.

CREATE TABLE IF NOT EXISTS recipes (
  recipe_id        SERIAL PRIMARY KEY,
  slug             VARCHAR(80)  NOT NULL UNIQUE,            -- stable id used by the importer, e.g. 'moussaka-baked'
  name_ar          VARCHAR(150) NOT NULL,
  name_en          VARCHAR(150) NOT NULL,
  description_ar   TEXT         NOT NULL DEFAULT '',
  meal_types       TEXT[]       NOT NULL,                   -- breakfast / lunch / dinner / snack
  servings         INTEGER      NOT NULL CHECK (servings > 0),
  serving_label_ar VARCHAR(80)  NOT NULL,                   -- the household measure: "طبق متوسط", "طبق صغير"...
  total_yield_g    NUMERIC(8,1) NOT NULL CHECK (total_yield_g > 0),  -- weight of the WHOLE dish after cooking
  prep_minutes     INTEGER,
  cook_minutes     INTEGER,
  tags             TEXT[]       NOT NULL DEFAULT '{}',      -- vegetarian, vegan, high_protein...
  serve_with_ar    VARCHAR(200) NOT NULL DEFAULT '',        -- side dishes (not counted in the nutrition)
  review_notes_ar  TEXT         NOT NULL DEFAULT '',        -- what the reviewer must double-check
  reviewed         BOOLEAN      NOT NULL DEFAULT false,     -- only reviewed recipes are shown to users
  reviewed_by      VARCHAR(100),
  created_at       TIMESTAMP    NOT NULL DEFAULT now(),
  CHECK (meal_types <@ ARRAY['breakfast','lunch','dinner','snack']::text[])
);

CREATE TABLE IF NOT EXISTS recipe_ingredients (
  recipe_id  INTEGER      NOT NULL REFERENCES recipes(recipe_id) ON DELETE CASCADE,
  position   INTEGER      NOT NULL,
  food_id    INTEGER      REFERENCES foods(food_id),        -- NULL for seasonings (salt, cumin...)
  grams      NUMERIC(8,1),                                  -- weight in the state the foods row describes (cooked/raw)
  label_ar   VARCHAR(120),                                  -- text for seasoning lines ("ملح وفلفل وكمون")
  note_ar    VARCHAR(120) NOT NULL DEFAULT '',              -- "شرائح", "مفروم ناعم"...
  PRIMARY KEY (recipe_id, position),
  CHECK ((food_id IS NOT NULL AND grams IS NOT NULL AND grams > 0) OR (food_id IS NULL AND label_ar IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS recipe_steps (
  recipe_id INTEGER NOT NULL REFERENCES recipes(recipe_id) ON DELETE CASCADE,
  step_no   INTEGER NOT NULL,
  text_ar   TEXT    NOT NULL,
  PRIMARY KEY (recipe_id, step_no)
);

-- Nutrition per serving and per 100 g of the cooked dish.
CREATE OR REPLACE VIEW recipe_nutrition AS
SELECT r.recipe_id,
       r.servings,
       ROUND(r.total_yield_g / r.servings)                                              AS serving_grams,
       ROUND(SUM(f.calories_per_100g * i.grams / 100) / r.servings)                     AS kcal_per_serving,
       ROUND(SUM(f.protein_per_100g  * i.grams / 100) / r.servings, 1)                  AS protein_per_serving,
       ROUND(SUM(f.carbs_per_100g    * i.grams / 100) / r.servings, 1)                  AS carbs_per_serving,
       ROUND(SUM(f.fats_per_100g     * i.grams / 100) / r.servings, 1)                  AS fats_per_serving,
       ROUND(SUM(f.calories_per_100g * i.grams / 100) / r.total_yield_g * 100)          AS kcal_per_100g
FROM recipes r
JOIN recipe_ingredients i ON i.recipe_id = r.recipe_id AND i.food_id IS NOT NULL
JOIN foods f ON f.food_id = i.food_id
GROUP BY r.recipe_id, r.servings, r.total_yield_g;
