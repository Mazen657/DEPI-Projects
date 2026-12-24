import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { useNavigate } from "react-router-dom";
import { api, ApiError, DietPlan, PlanAnswers, PlanMeal } from "./api";
import PlanQuestions from "./PlanQuestions";
import "./diet.css";
import { useT, locale } from "./i18n";

const LABEL: Record<PlanMeal["meal_type"], string> = { breakfast: "Breakfast", lunch: "Lunch", dinner: "Dinner", snack: "Snack" };
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const name = (f: { food_name: string; name_ar: string | null }) =>
  locale.value.startsWith("ar") ? f.name_ar ?? f.food_name : f.name_ar ? `${f.food_name} · ${f.name_ar}` : f.food_name;

// Layout preview only: NOT a real plan and never saved. Real plans come from the diet model (backend/ai.py).
const it = (id: number, food_name: string, name_ar: string, grams: number, calories: number, protein: number, carbs: number, fats: number) =>
  ({ plan_item_id: id, food_id: id, food_name, name_ar, grams, calories, protein, carbs, fats });
const SAMPLE: DietPlan = {
  plan_id: 0, daily_calories: 1900, goal_type: "lose", notes: "Sample data to preview the layout.", source: "sample", created_at: "",
  days: [{
    day_index: 1, totals: { calories: 1790, protein: 118, carbs: 190, fats: 62 },
    meals: [
      { plan_meal_id: 1, meal_type: "breakfast", title: "Eggs & oats", totals: { calories: 430, protein: 28, carbs: 45, fats: 15 }, items: [it(1, "Boiled egg", "بيض مسلوق", 100, 155, 13, 1, 11), it(2, "Oats", "شوفان", 50, 190, 7, 34, 3), it(3, "Banana", "موز", 100, 89, 1, 23, 0)] },
      { plan_meal_id: 2, meal_type: "lunch", title: "Chicken & rice", totals: { calories: 620, protein: 52, carbs: 70, fats: 12 }, items: [it(4, "Chicken breast, grilled", "صدور فراخ مشوية", 200, 330, 62, 0, 7), it(5, "White rice, cooked", "رز أبيض", 200, 260, 5, 56, 1)] },
      { plan_meal_id: 3, meal_type: "dinner", title: "Tuna salad", totals: { calories: 480, protein: 30, carbs: 40, fats: 22 }, items: [it(6, "Tuna", "تونة", 120, 139, 31, 0, 1), it(7, "Baladi bread", "عيش بلدي", 80, 208, 7, 43, 1)] },
      { plan_meal_id: 4, meal_type: "snack", title: "Yogurt", totals: { calories: 260, protein: 8, carbs: 35, fats: 13 }, items: [it(8, "Yogurt, plain", "زبادي", 200, 122, 7, 9, 7)] },
    ],
  }],
};

export default function DietPlanPage() {
  const { t } = useT();
  const navigate = useNavigate();
  const onBack = () => navigate("/");
  const [plan, setPlan] = useState<DietPlan | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [sample, setSample] = useState(false);
  const [dayIdx, setDayIdx] = useState(1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");
  const [asking, setAsking] = useState(false);   // the questions shown before a plan is built
  const [notice, setNotice] = useState("");      // foods that could not be used, shown after a plan is built

  const fail = (e: unknown) => setError(e instanceof ApiError ? e.message : t("Something went wrong."));
  useEffect(() => {
    api.dietPlan().then((r) => { setPlan(r.plan); setLoaded(true); }).catch((e) => { fail(e); setLoaded(true); });
  }, []);

  const shown = sample ? SAMPLE : plan;
  const day = shown?.days.find((d) => d.day_index === dayIdx) ?? shown?.days[0];

  const generate = async (answers: PlanAnswers) => {
    setBusy(true); setError(""); setNotice("");
    try {
      const r = await api.generatePlan(answers);
      setPlan(r.plan); setSample(false); setAsking(false); setDayIdx(r.plan.days[0]?.day_index ?? 1);
      const parts: string[] = [];
      if (r.unmatched.length) parts.push(t("Not found in our foods list: {list}.", { list: r.unmatched.join(", ") }));
      if (r.skipped.length) parts.push(t("Left out because of an allergy or a dislike: {list}.", { list: r.skipped.join(", ") }));
      setNotice(parts.join(" "));
    } catch (e) { fail(e); }
    setBusy(false);
  };
  const startAsking = () => { setError(""); setNotice(""); setSample(false); setAsking(true); };
  const addToToday = (m: PlanMeal) =>
    api.logPlanMeal(m.plan_meal_id, iso(new Date())).then((r) => { setToast(t("Added {name} to today ({n} items)", { name: t(m.title ?? LABEL[m.meal_type]), n: r.added })); setTimeout(() => setToast(""), 3000); }).catch(fail);

  return (
    <div className="dp">
      <button className="pf-back" onClick={onBack}>{t("‹ Back to dashboard")}</button>
      <div className="dp-head">
        <h1 className="pf-title">{t("Diet plan")}</h1>
        {shown && !sample && !asking && <button className="dp-btn ghost" disabled={busy} onClick={startAsking}>{t("Regenerate")}</button>}
      </div>

      {error && <div className="banner" role="alert">{t(error)}</div>}
      {sample && <div className="dp-sample">{t("Sample data, only to preview the layout.")}{" "}<button onClick={() => setSample(false)}>{t("Close preview")}</button></div>}

      {notice && <div className="dp-sample" role="status">{notice}</div>}

      {asking ? <PlanQuestions busy={busy} onSubmit={generate} onCancel={() => setAsking(false)} /> : !loaded ? <p className="loading">{t("Loading…")}</p> : !shown ? (
        <motion.div className="dp-empty" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}>
          <h2>{t("No diet plan yet")}</h2>
          <p>{t("Your plan is built from your profile and goal: one card per meal, with the foods, amounts and calories.")}</p>
          <div className="dp-actions">
            <button className="dp-btn" disabled={busy} onClick={startAsking}>{t("Generate my plan")}</button>
            <button className="dp-btn ghost" onClick={() => { setSample(true); setError(""); }}>{t("Preview the layout")}</button>
          </div>
        </motion.div>
      ) : (
        <>
          {shown.days.length > 1 && (
            <div className="dp-tabs" role="tablist">
              {shown.days.map((d) => <button key={d.day_index} role="tab" aria-selected={day?.day_index === d.day_index} onClick={() => setDayIdx(d.day_index)}>{t("Day {n}", { n: d.day_index })}</button>)}
            </div>
          )}
          {shown.notes && !sample && <p className="dp-notes">{shown.notes}</p>}
          {day && (
            <>
              <div className="dp-total">
                <div><strong>{day.totals.calories}</strong> {t("kcal planned")} <span>{t("of your {goal} kcal target", { goal: shown.daily_calories })}</span></div>
                <div className="track"><motion.i animate={{ width: `${Math.min(day.totals.calories / shown.daily_calories, 1) * 100}%` }} /></div>
                <small>{t("Protein {p} g · Carbs {c} g · Fats {f} g", { p: day.totals.protein, c: day.totals.carbs, f: day.totals.fats })}</small>
              </div>
              <motion.div className="dp-grid" key={`${shown.plan_id}-${day.day_index}`} initial="h" animate="v" variants={{ v: { transition: { staggerChildren: 0.07 } } }}>
                {day.meals.map((m) => (
                  <motion.article key={m.plan_meal_id} className="dp-meal" variants={{ h: { opacity: 0, y: 16 }, v: { opacity: 1, y: 0 } }}>
                    <span className="dp-type">{t(LABEL[m.meal_type])}</span>
                    <h3>{t(m.title ?? LABEL[m.meal_type])}</h3>
                    <ul>
                      {m.items.map((i) => <li key={i.plan_item_id}><span>{name(i)}<small>{i.grams} {t("g")}</small></span><b>{i.calories}</b></li>)}
                    </ul>
                    <div className="dp-foot">
                      <div><strong>{m.totals.calories} {t("kcal")}</strong><small>{t("P {p} · C {c} · F {f}", { p: m.totals.protein, c: m.totals.carbs, f: m.totals.fats })}</small></div>
                      <button className="dp-btn small" disabled={sample} title={sample ? t("Not available in the preview") : ""} onClick={() => addToToday(m)}>{t("Add to today")}</button>
                    </div>
                  </motion.article>
                ))}
              </motion.div>
            </>
          )}
          <p className="muted">{t("Calories are calculated from the foods table, not by the model. An estimate, not medical advice.")}</p>
        </>
      )}
      <AnimatePresence>{toast && <motion.div className="dp-toast" role="status" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>{toast}</motion.div>}</AnimatePresence>
    </div>
  );
}
