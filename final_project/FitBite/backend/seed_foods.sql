-- Starter foods (values per 100 g, approximate: cooked/ready-to-eat). Replace with verified data later.
INSERT INTO foods (food_name, name_ar, calories_per_100g, protein_per_100g, carbs_per_100g, fats_per_100g)
SELECT * FROM (VALUES
 ('Boiled egg','بيض مسلوق',155,13,1.1,11),
 ('Chicken breast, grilled','صدور فراخ مشوية',165,31,0,3.6),
 ('Beef, grilled lean','لحمة مشوية',217,26,0,12),
 ('Kofta, grilled','كفتة مشوية',250,17,3,19),
 ('Fish (tilapia), grilled','سمك بلطي مشوي',128,26,0,2.7),
 ('Tuna, canned in water','تونة معلبة',116,26,0,0.8),
 ('White rice, cooked','رز أبيض مسلوق',130,2.7,28,0.3),
 ('Pasta, cooked','مكرونة مسلوقة',131,5,25,1.1),
 ('Koshari','كشري',150,5,27,2.5),
 ('Foul medames','فول مدمس',125,7.5,16,3),
 ('Ta''meya (falafel), fried','طعمية',333,13,32,18),
 ('Baladi bread','عيش بلدي',260,9,54,1.7),
 ('White toast bread','توست أبيض',265,9,49,3.2),
 ('Oats, rolled (dry)','شوفان',379,13.2,67.7,6.5),
 ('Milk, whole','لبن كامل الدسم',61,3.2,4.8,3.3),
 ('Yogurt, plain','زبادي',61,3.5,4.7,3.3),
 ('White cheese (feta-style)','جبنة بيضاء',264,14,4,21),
 ('Banana','موز',89,1.1,22.8,0.3),
 ('Apple','تفاح',52,0.3,13.8,0.2),
 ('Orange','برتقال',47,0.9,11.8,0.1),
 ('Dates','بلح',282,2.5,75,0.4),
 ('Potato, boiled','بطاطس مسلوقة',87,1.9,20,0.1),
 ('Sweet potato, baked','بطاطا مشوية',90,2,21,0.2),
 ('French fries','بطاطس مقلية',312,3.4,41,15),
 ('Cucumber','خيار',15,0.7,3.6,0.1),
 ('Tomato','طماطم',18,0.9,3.9,0.2),
 ('Broccoli','بروكلي',34,2.8,7,0.4),
 ('Lentils, cooked','عدس مطبوخ',116,9,20,0.4),
 ('Hummus','حمص بالطحينة',166,8,14,10),
 ('Tahini','طحينة',595,17,21,54),
 ('Almonds','لوز',579,21,22,50),
 ('Peanut butter','زبدة فول سوداني',588,25,20,50),
 ('Olive oil','زيت زيتون',884,0,0,100),
 ('Honey','عسل',304,0.3,82,0)
) AS v(food_name, name_ar, kcal, p, c, f)
WHERE NOT EXISTS (SELECT 1 FROM foods x WHERE lower(x.food_name) = lower(v.food_name));

-- give Arabic names to matching foods you already had
UPDATE foods SET name_ar = v.name_ar FROM (VALUES ('Banana','موز'),('Apple','تفاح'),('Boiled egg','بيض مسلوق')) AS v(n, name_ar)
WHERE lower(foods.food_name) = lower(v.n) AND foods.name_ar IS NULL;
