import { useCallback, useEffect, useState } from "react";
import { AnimatePresence, motion, useMotionValue, useReducedMotion, useSpring } from "motion/react";
import { CountUp } from "./Interactive";
import { api, ApiError, Dashboard, DietPlan, Food, MealType, Profile } from "./api";
import DietCard from "./DietCard";
import "./progress.css";
import { Avatar } from "./Profile";
import { useNavigate } from "react-router-dom";
import "./home.css";
import { useT, locale, LangSwitch } from "./i18n";
import { DATA_CHANGED } from "./ChatPanel";
import AskHero from "./AskHero";

const MEALS: { id: MealType; label: string }[] = [
  { id: "breakfast", label: "Breakfast" },
  { id: "lunch", label: "Lunch" },
  { id: "dinner", label: "Dinner" },
  { id: "snack", label: "Snacks" },
];

// local date as YYYY-MM-DD (toISOString would shift the day for Cairo users near midnight)
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const shift = (day: string, n: number) => {
  const d = new Date(day + "T12:00:00");
  d.setDate(d.getDate() + n);
  return iso(d);
};
const label = (day: string) => new Date(day + "T12:00:00").toLocaleDateString(locale.value, { weekday: "short", day: "numeric", month: "short" });
const foodName = (f: { food_name: string; name_ar: string | null }) =>
  locale.value.startsWith("ar") ? f.name_ar ?? f.food_name : f.name_ar ? `${f.food_name} · ${f.name_ar}` : f.food_name;

export default function Home({ user, onLogout, avatarV }: { user: Profile; onLogout: () => void; avatarV: number }) {
  const { t } = useT();
  const navigate = useNavigate();
  const today = iso(new Date());
  const [day, setDay] = useState(today);
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState<MealType | null>(null);

  const load = useCallback(() => {
    api.dashboard(day).then((d) => { setData(d); setError(""); }).catch((e) => setError(e instanceof ApiError ? e.message : t("Something went wrong.")));
  }, [day]);
  useEffect(load, [load]);
  // the chat assistant logged water / sleep / weight: refresh the cards
  useEffect(() => { window.addEventListener(DATA_CHANGED, load); return () => window.removeEventListener(DATA_CHANGED, load); }, [load]);
  // the diet card: undefined while loading, null when there is no plan yet
  const [plan, setPlan] = useState<DietPlan | null | undefined>(undefined);
  useEffect(() => { api.dietPlan().then((r) => setPlan(r.plan)).catch(() => setPlan(null)); }, []);

  const act = (p: Promise<unknown>) => p.then(load).catch((e) => setError(e instanceof ApiError ? e.message : t("Something went wrong.")));

  return (
    <>
      <motion.header className="top" initial={{ opacity: 0, y: -18 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45, ease: "easeOut" }}>
        <img src="/logo.jpeg" alt="FitBite" className="mini-logo" />
        <button className="avatar-btn" aria-label={t("Edit profile")} onClick={() => navigate("/profile")}><Avatar version={avatarV} name={user.name} size={46} /></button>
        <div className="hello"><strong>{t("Hi, {name}", { name: user.name.split(" ")[0] })}</strong><span>{t("Here’s your day")}</span></div>
        <div className="daynav">
          <button aria-label={t("Previous day")} onClick={() => setDay(shift(day, -1))}>‹</button>
          <span>{day === today ? t("Today") : label(day)}</span>
          <button aria-label={t("Next day")} disabled={day >= today} onClick={() => setDay(shift(day, 1))}>›</button>
        </div>
        <button className="navbtn" onClick={() => navigate("/progress")}>{t("Progress")}</button>
        <button className="navbtn" onClick={() => navigate("/diet")}>{t("Diet plan")}</button>
        <button className="navbtn" onClick={() => navigate("/trainer")}>{t("Biceps trainer")}</button>
        <LangSwitch />
        <button className="logout" onClick={onLogout}>{t("Log out")}</button>
      </motion.header>

      <AskHero />

      {error && <div className="banner" role="alert">{t(error)}</div>}
      {!data ? <p className="loading">{t("Loading…")}</p> : (
        <motion.main className="grid" initial="h" animate="v" variants={{ v: { transition: { staggerChildren: 0.07 } } }}>
          <Card cls="c-cal"><CaloriesCard d={data} /></Card>
          <Card cls="c-water"><WaterCard d={data} onAdd={(ml) => act(api.addWater(ml, day))} onUndo={() => act(api.undoWater(day))} /></Card>
          <Card cls="c-sleep"><SleepCard d={data} onSave={(h) => act(api.saveSleep(h, day))} /></Card>
          <Card cls="c-diet"><DietCard plan={plan} day={day} onOpen={() => navigate("/diet")} onGenerated={setPlan} onLogged={load} /></Card>
          <Card cls="c-meals">
            <h2>{t("Meals")}</h2>
            {MEALS.map((m) => (
              <section key={m.id} className="meal">
                <div className="meal-head">
                  <h3>{t(m.label)}</h3>
                  <span>{data.meals[m.id].reduce((s, i) => s + i.calories, 0)} {t("kcal")}</span>
                  <button className="add" onClick={() => setAdding(adding === m.id ? null : m.id)}>{adding === m.id ? t("Close") : t("+ Add food")}</button>
                </div>
                <AnimatePresence initial={false}>
                  {data.meals[m.id].map((i) => (
                    <motion.div key={i.item_id} className="item" layout initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}>
                      <span className="nm">{foodName(i)}<small>{i.grams} {t("g")}</small></span>
                      <span className="kc">{i.calories} {t("kcal")}</span>
                      <button aria-label={t("Remove")} onClick={() => act(api.deleteFood(i.item_id))}>×</button>
                    </motion.div>
                  ))}
                </AnimatePresence>
                <AnimatePresence>
                  {adding === m.id && <AddFood key="add" meal={m.id} day={day} onAdded={() => { load(); setAdding(null); }} />}
                </AnimatePresence>
              </section>
            ))}
          </Card>
          <Card cls="c-week"><h2>{t("Last 7 days")}</h2>
            <Bars title={t("Calories")} unit={t("kcal")} days={data.week.map((w) => w.day)} values={data.week.map((w) => w.calories)} goal={data.goal?.daily_calories} />
            <Bars title={t("Water")} unit={t("ml")} days={data.week.map((w) => w.day)} values={data.week.map((w) => w.water_ml)} goal={data.water_goal_ml} />
            <Bars title={t("Sleep")} unit={t("h")} days={data.week.map((w) => w.day)} values={data.week.map((w) => w.sleep_hours)} goal={data.sleep_goal_hours} />
          </Card>
          <Card cls="c-weight"><WeightCard d={data} day={day} onSaved={load} onOpenProgress={() => navigate("/progress")} /></Card>
        </motion.main>
      )}
    </>
  );
}

function Card({ cls, children }: { cls: string; children: React.ReactNode }) {
  const calm = useReducedMotion();
  // soft 3D tilt that follows the mouse + a glow under the cursor
  const rx = useMotionValue(0), ry = useMotionValue(0);
  const srx = useSpring(rx, { stiffness: 220, damping: 22 }), sry = useSpring(ry, { stiffness: 220, damping: 22 });
  const move = (e: React.PointerEvent<HTMLElement>) => {
    if (calm || e.pointerType !== "mouse") return;
    const r = e.currentTarget.getBoundingClientRect();
    const px = (e.clientX - r.left) / r.width, py = (e.clientY - r.top) / r.height;
    ry.set((px - 0.5) * 6);
    rx.set(-(py - 0.5) * 6);
    e.currentTarget.style.setProperty("--mx", `${e.clientX - r.left}px`);
    e.currentTarget.style.setProperty("--my", `${e.clientY - r.top}px`);
  };
  const leave = () => { rx.set(0); ry.set(0); };
  return (
    <motion.section
      className={`card2 ${cls}`}
      style={{ rotateX: srx, rotateY: sry, transformPerspective: 900 }}
      variants={{ h: { opacity: 0, y: 24, scale: 0.97 }, v: { opacity: 1, y: 0, scale: 1, transition: { duration: 0.5, ease: "easeOut" } } }}
      whileHover={{ y: -4, boxShadow: "0 14px 32px rgba(20,69,31,.17)", transition: { duration: 0.2 } }}
      onPointerMove={move}
      onPointerLeave={leave}
    >
      {children}
    </motion.section>
  );
}

function CaloriesCard({ d }: { d: Dashboard }) {
  const { t } = useT();
  const goal = d.goal?.daily_calories ?? 0;
  const eaten = d.totals.calories;
  const pct = goal ? Math.min(eaten / goal, 1) : 0;
  const over = goal > 0 && eaten > goal;
  const R = 54, C = 2 * Math.PI * R;
  const macros = [[t("Protein"), d.totals.protein, 4], [t("Carbs"), d.totals.carbs, 4], [t("Fats"), d.totals.fats, 9]] as const;
  const total = macros.reduce((s, [, g, k]) => s + g * k, 0) || 1;
  return (
    <>
      <h2>{t("Calories")}</h2>
      <div className="ring-wrap">
        <svg viewBox="0 0 140 140" className="ring" role="img" aria-label={t("{eaten} of {goal} kcal", { eaten, goal })}>
          <circle cx="70" cy="70" r={R} className="ring-bg" />
          <motion.circle cx="70" cy="70" r={R} className={over ? "ring-fg over" : "ring-fg"} strokeDasharray={C}
            initial={{ strokeDashoffset: C }} animate={{ strokeDashoffset: C * (1 - pct) }} transition={{ duration: 0.9, ease: "easeOut" }} />
        </svg>
        <div className="ring-text"><strong><CountUp value={eaten} /></strong><span>{t("of {goal} kcal", { goal: goal || "–" })}</span></div>
      </div>
      <p className="muted center">{!goal ? t("Set a goal to see your target") : over ? t("{n} kcal over target", { n: eaten - goal }) : t("{n} kcal left", { n: goal - eaten })}</p>
      <div className="macros">
        {macros.map(([n, g, k]) => (
          <div key={n}><span>{n}</span><strong>{g} {t("g")}</strong>
            <div className="mbar"><motion.i animate={{ width: `${Math.round((g * k / total) * 100)}%` }} /></div></div>
        ))}
      </div>
    </>
  );
}

function WaterCard({ d, onAdd, onUndo }: { d: Dashboard; onAdd: (ml: number) => void; onUndo: () => void }) {
  const { t } = useT();
  const pct = Math.min(d.water_ml / d.water_goal_ml, 1) * 100;
  return (
    <>
      <h2>{t("Water")}</h2>
      <div className="big"><CountUp value={d.water_ml / 1000} decimals={2} fixed /><small> / {(d.water_goal_ml / 1000).toFixed(1)} {t("L")}</small></div>
      <div className="track"><motion.i className="blue" animate={{ width: `${pct}%` }} transition={{ type: "spring", stiffness: 120, damping: 20 }} /></div>
      <div className="btns">
        {[250, 500].map((ml) => <motion.button key={ml} whileTap={{ scale: 0.95 }} onClick={() => onAdd(ml)}>+{ml} {t("ml")}</motion.button>)}
        <button className="ghost" disabled={!d.water_ml} onClick={onUndo}>{t("Undo")}</button>
      </div>
      <p className="muted">{t("Goal is a rough estimate (~35 ml per kg).")}</p>
    </>
  );
}

function SleepCard({ d, onSave }: { d: Dashboard; onSave: (h: number) => void }) {
  const { t } = useT();
  const [h, setH] = useState(d.sleep_hours?.toString() ?? "");
  useEffect(() => setH(d.sleep_hours?.toString() ?? ""), [d.day, d.sleep_hours]);
  const ok = h !== "" && +h >= 0 && +h <= 24;
  const pct = Math.min((d.sleep_hours ?? 0) / d.sleep_goal_hours, 1) * 100;
  return (
    <>
      <h2>{t("Sleep")}</h2>
      <div className="big">{d.sleep_hours == null ? "–" : <CountUp value={d.sleep_hours} decimals={1} />}<small> / {d.sleep_goal_hours} {t("h")}</small></div>
      <div className="track"><motion.i className="purple" animate={{ width: `${pct}%` }} /></div>
      <div className="btns">
        <input type="number" min={0} max={24} step={0.5} value={h} onChange={(e) => setH(e.target.value)} placeholder={t("Hours slept")} aria-label={t("Hours slept")} />
        <button disabled={!ok} onClick={() => onSave(+h)}>{t("Save")}</button>
      </div>
    </>
  );
}

function AddFood({ meal, day, onAdded }: { meal: MealType; day: string; onAdded: () => void }) {
  const { t } = useT();
  const [q, setQ] = useState("");
  const [foods, setFoods] = useState<Food[]>([]);
  const [sel, setSel] = useState<Food | null>(null);
  const [grams, setGrams] = useState("100");
  const [err, setErr] = useState("");

  useEffect(() => {
    const timer = setTimeout(() => api.foods(q).then(setFoods).catch((e) => setErr(e.message)), 250);
    return () => clearTimeout(timer);
  }, [q]);

  const g = +grams;
  const valid = sel !== null && g > 0 && g <= 3000;
  const submit = () => sel && valid && api.logFood({ food_id: sel.food_id, grams: g, meal_type: meal, day }).then(onAdded).catch((e) => setErr(e.message));

  return (
    <motion.div className="addbox" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}>
      <input autoFocus value={q} onChange={(e) => { setQ(e.target.value); setSel(null); }} placeholder={t("Search food (English or Arabic)")} aria-label={t("Search food")} />
      {!sel && (
        <ul className="results">
          {foods.length === 0 && <li className="muted">{t("No foods found")}</li>}
          {foods.map((f) => <li key={f.food_id}><button onClick={() => setSel(f)}>{foodName(f)}<small>{f.calories_per_100g} {t("kcal / 100 g")}</small></button></li>)}
        </ul>
      )}
      {sel && (
        <div className="pick">
          <strong>{foodName(sel)}</strong>
          <label>{t("Amount (grams)")}<input type="number" min={1} max={3000} value={grams} onChange={(e) => setGrams(e.target.value)} /></label>
          <p className="preview">{valid ? t("{kcal} kcal · P {p} · C {c} · F {f}", { kcal: Math.round((sel.calories_per_100g * g) / 100), p: (sel.protein_per_100g * g / 100).toFixed(1), c: (sel.carbs_per_100g * g / 100).toFixed(1), f: (sel.fats_per_100g * g / 100).toFixed(1) }) : t("Enter an amount")}</p>
          <button className="primary" disabled={!valid} onClick={submit}>{t("Add to {meal}", { meal: t(MEALS.find((m) => m.id === meal)!.label) })}</button>
        </div>
      )}
      {err && <p className="err">{t(err)}</p>}
    </motion.div>
  );
}

function Bars({ title, unit, days, values, goal }: { title: string; unit: string; days: string[]; values: (number | null)[]; goal?: number }) {
  const { t } = useT();
  const max = Math.max(goal ?? 0, ...values.map((v) => v ?? 0)) * 1.1 || 1;
  return (
    <div className="bars">
      <div className="bars-head"><strong>{title}</strong>{goal ? <span>{t("goal {goal} {unit}", { goal, unit })}</span> : null}</div>
      <div className="bars-body">
        {goal ? <i className="goal-line" style={{ bottom: `${(goal / max) * 100}%` }} /> : null}
        {values.map((v, i) => (
          <div key={days[i]} className="bcol" title={v == null ? t("No data") : `${v} ${unit}`}>
            <motion.i className={i === values.length - 1 ? "now" : ""} initial={{ height: 0 }} animate={{ height: `${((v ?? 0) / max) * 100}%` }} transition={{ duration: 0.6, delay: i * 0.04 }} />
            <span>{new Date(days[i] + "T12:00:00").toLocaleDateString(locale.value, { weekday: "narrow" })}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function WeightCard({ d, day, onSaved, onOpenProgress }: { d: Dashboard; day: string; onSaved: () => void; onOpenProgress: () => void }) {
  const { t } = useT();
  const [w, setW] = useState("");
  const [err, setErr] = useState("");
  const ok = w !== "" && +w >= 30 && +w <= 300;
  const save = () => api.logWeight(+w, day).then(() => { setW(""); setErr(""); onSaved(); }).catch((e) => setErr(e instanceof ApiError ? e.message : t("Something went wrong.")));
  return (
    <>
      <h2>{t("Weight")}</h2>
      <div className="big">{d.weight == null ? "–" : <CountUp value={d.weight} decimals={1} />}<small> {t("kg")}</small></div>
      {d.goal && <p className="muted">{t("Target {w} kg ({goal})", { w: d.goal.target_weight, goal: d.goal.goal_type === "lose" ? t("lose weight") : d.goal.goal_type === "gain" ? t("gain weight") : t("maintain") })}</p>}
      <div className="wt-form">
        <input type="number" step="0.1" min={30} max={300} value={w} onChange={(e) => setW(e.target.value)} placeholder={t("Log weight (kg)")} aria-label={t("Weight in kg")} />
        <button disabled={!ok} onClick={save}>{t("Log")}</button>
      </div>
      {err && <p className="err">{t(err)}</p>}
      <button className="wt-link" onClick={onOpenProgress}>{t("See your progress")}</button>
    </>
  );
}