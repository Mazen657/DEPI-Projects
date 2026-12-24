import { useState } from "react";
import { api, ApiError, DietPlan, PlanMeal } from "./api";
import "./diet.css";
import { useT } from "./i18n";

const LABEL: Record<PlanMeal["meal_type"], string> = { breakfast: "Breakfast", lunch: "Lunch", dinner: "Dinner", snack: "Snack" };
const SLOTS = Object.keys(LABEL) as PlanMeal["meal_type"][];

// which day of the plan applies to the selected date: day 1 on the day it was created, then it repeats
function planDay(plan: DietPlan, day: string) {
  const n = plan.days.length;
  if (!n) return null;
  const c = new Date(plan.created_at);
  const start = new Date(c.getFullYear(), c.getMonth(), c.getDate());
  const diff = Math.floor((new Date(day + "T12:00:00").getTime() - start.getTime()) / 86400000);
  return plan.days[((diff % n) + n) % n];
}

interface Props {
  plan: DietPlan | null | undefined; // undefined = still loading
  day: string;
  onOpen: () => void;
  onGenerated: (p: DietPlan) => void;
  onLogged: () => void;
}

export default function DietCard({ plan, day, onOpen, onGenerated, onLogged }: Props) {
  const { t } = useT();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const fail = (e: unknown) => setMsg(e instanceof ApiError ? e.message : t("Something went wrong."));

  const generate = () => {
    setBusy(true); setMsg("");
    api.generatePlan().then((r) => onGenerated(r.plan)).catch(fail).finally(() => setBusy(false));
  };
  const add = (m: PlanMeal) =>
    api.logPlanMeal(m.plan_meal_id, day).then(() => { setMsg(t("Added {name} to your log.", { name: t(m.title ?? LABEL[m.meal_type]) })); onLogged(); }).catch(fail);

  const d = plan ? planDay(plan, day) : null;

  return (
    <>
      <div className="dc-head">
        <h2>{t("Diet plan")}</h2>
        <button className="dc-link" onClick={onOpen}>{plan ? t("View full plan") : t("Open")}</button>
      </div>

      {plan === undefined && <p className="muted">{t("Loading…")}</p>}

      {plan && d && (
        <>
          <p className="muted">{t("Day {day} of your plan · {cal} of {goal} kcal planned", { day: d.day_index, cal: d.totals.calories, goal: plan.daily_calories })}</p>
          <div className="dc-grid">
            {d.meals.map((m) => (
              <article key={m.plan_meal_id} className="dc-meal">
                <span className="dp-type">{t(LABEL[m.meal_type])}</span>
                <strong>{t(m.title ?? LABEL[m.meal_type])}</strong>
                <span className="dc-kcal">{m.totals.calories} {t("kcal")}</span>
                <small>{m.items.length} {m.items.length === 1 ? t("item") : t("items")}</small>
                <button className="dp-btn small" onClick={() => add(m)}>{t("Add to log")}</button>
              </article>
            ))}
          </div>
        </>
      )}

      {plan === null && (
        <>
          <div className="dc-grid">
            {SLOTS.map((s) => (
              <div key={s} className="dc-meal ghost">
                <span className="dp-type">{t(LABEL[s])}</span>
                <span className="dc-wait">{t("Waiting for your plan")}</span>
              </div>
            ))}
          </div>
          <p className="muted">{t("Your personalized plan will appear here, one card per meal.")}</p>
          <div className="dc-actions">
            <button className="dp-btn" disabled={busy} onClick={generate}>{busy ? t("Generating…") : t("Generate my plan")}</button>
            <button className="dp-btn ghost" onClick={onOpen}>{t("Open diet plan page")}</button>
          </div>
        </>
      )}

      {msg && <p className="dc-msg" role="status">{t(msg)}</p>}
    </>
  );
}
