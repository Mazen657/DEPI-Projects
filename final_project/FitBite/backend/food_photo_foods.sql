-- OPTIONAL. Dishes the photo model knows that the starter foods lack.
-- Values per 100 g are ROUGH ESTIMATES: replace them with verified data.
INSERT INTO foods (food_name, name_ar, calories_per_100g, protein_per_100g, carbs_per_100g, fats_per_100g)
SELECT * FROM (VALUES
 ('Fattah','فتة',180,8,22,6.5), ('Hawawshi','حواوشي',290,13,27,14), ('Kunafa','كنافة',370,6,48,17),
 ('Mahshi zucchini','محشي كوسة',120,3,18,4), ('Umm Ali','أم علي',260,6,29,13)
) AS v(food_name, name_ar, kcal, p, c, f)
WHERE NOT EXISTS (SELECT 1 FROM foods x WHERE x.name_ar = v.name_ar OR lower(x.food_name) = lower(v.food_name));
