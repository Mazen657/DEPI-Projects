import { useCallback, useEffect, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { api, ApiError, Dashboard, Food, MealType, Profile } from "./api";
import ProfilePage, { Avatar } from "./Profile";
import DietPlanPage from "./DietPlan";
import ChatPanel from "./ChatPanel";
import "./home.css";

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
const label = (day: string) => new Date(day + "T12:00:00").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
const foodName = (f: { food_name: string; name_ar: string | null }) => (f.name_ar ? `${f.food_name} · ${f.name_ar}` : f.food_name);

export default function Home({ user, onLogout, onUserChange }: { user: Profile; onLogout: () => void; onUserChange: () => void }) {
  const today = iso(new Date());
  const [day, setDay] = useState(today);
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState<MealType | null>(null);
  const [view, setView] = useState<"home" | "profile" | "diet">("home");
  const [avatarV, setAvatarV] = useState(0);

  const load = useCallback(() => {
    api.dashboard(day).then((d) => { setData(d); setError(""); }).catch((e) => setError(e instanceof ApiError ? e.message : "Something went wrong."));
  }, [day]);
  useEffect(load, [load]);

  const act = (p: Promise<unknown>) => p.then(load).catch((e) => setError(e instanceof ApiError ? e.message : "Something went wrong."));

  if (view === "diet")
    return (
      <div className="home">
        <DietPlanPage onBack={() => { setView("home"); load(); }} />
        <ChatPanel />
      </div>
    );

  if (view === "profile")
    return (
      <div className="home">
        <ProfilePage avatarVersion={avatarV} onAvatarChange={() => setAvatarV((v) => v + 1)} onUserChange={onUserChange} onBack={() => { setView("home"); load(); }} />
      </div>
    );

  return (
    <div className="home">
      <header className="top">
        <img src="/logo.jpeg" alt="FitBite" className="mini-logo" />
        <button className="avatar-btn" aria-label="Edit profile" onClick={() => setView("profile")}><Avatar version={avatarV} name={user.name} size={46} /></button>
        <div className="hello"><strong>Hi, {user.name.split(" ")[0]}</strong><span>Here’s your day</span></div>
        <div className="daynav">
          <button aria-label="Previous day" onClick={() => setDay(shift(day, -1))}>‹</button>
          <span>{day === today ? "Today" : label(day)}</span>
          <button aria-label="Next day" disabled={day >= today} onClick={() => setDay(shift(day, 1))}>›</button>
        </div>
        <button className="navbtn" onClick={() => setView("diet")}>Diet plan</button>
        <button className="logout" onClick={onLogout}>Log out</button>
      </header>

      {error && <div className="banner" role="alert">{error}</div>}
      {!data ? <p className="loading">Loading…</p> : (
        <motion.main className="grid" initial="h" animate="v" variants={{ v: { transition: { staggerChildren: 0.07 } } }}>
          <Card cls="c-cal"><CaloriesCard d={data} /></Card>
          <Card cls="c-water"><WaterCard d={data} onAdd={(ml) => act(api.addWater(ml, day))} onUndo={() => act(api.undoWater(day))} /></Card>
          <Card cls="c-sleep"><SleepCard d={data} onSave={(h) => act(api.saveSleep(h, day))} /></Card>
          <Card cls="c-meals">
            <h2>Meals</h2>
            {MEALS.map((m) => (
              <section key={m.id} className="meal">
                <div className="meal-head">
                  <h3>{m.label}</h3>
                  <span>{data.meals[m.id].reduce((s, i) => s + i.calories, 0)} kcal</span>
                  <button className="add" onClick={() => setAdding(adding === m.id ? null : m.id)}>{adding === m.id ? "Close" : "+ Add food"}</button>
                </div>
                <AnimatePresence initial={false}>
                  {data.meals[m.id].map((i) => (
                    <motion.div key={i.item_id} className="item" layout initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}>
                      <span className="nm">{foodName(i)}<small>{i.grams} g</small></span>
                      <span className="kc">{i.calories} kcal</span>
                      <button aria-label="Remove" onClick={() => act(api.deleteFood(i.item_id))}>×</button>
                    </motion.div>
                  ))}
                </AnimatePresence>
                <AnimatePresence>
                  {adding === m.id && <AddFood key="add" meal={m.id} day={day} onAdded={() => { load(); setAdding(null); }} />}
                </AnimatePresence>
              </section>
            ))}
          </Card>
          <Card cls="c-week"><h2>Last 7 days</h2>
            <Bars title="Calories" unit="kcal" days={data.week.map((w) => w.day)} values={data.week.map((w) => w.calories)} goal={data.goal?.daily_calories} />
            <Bars title="Water" unit="ml" days={data.week.map((w) => w.day)} values={data.week.map((w) => w.water_ml)} goal={data.water_goal_ml} />
            <Bars title="Sleep" unit="h" days={data.week.map((w) => w.day)} values={data.week.map((w) => w.sleep_hours)} goal={data.sleep_goal_hours} />
          </Card>
          <Card cls="c-weight"><h2>Weight</h2>
            <div className="big">{data.weight ?? "–"}<small> kg</small></div>
            {data.goal && <p className="muted">Target {data.goal.target_weight} kg ({data.goal.goal_type === "lose" ? "lose weight" : data.goal.goal_type === "gain" ? "gain weight" : "maintain"})</p>}
          </Card>
        </motion.main>
      )}
      <ChatPanel />
    </div>
  );
}

function Card({ cls, children }: { cls: string; children: React.ReactNode }) {
  return <motion.section className={`card2 ${cls}`} variants={{ h: { opacity: 0, y: 18 }, v: { opacity: 1, y: 0 } }}>{children}</motion.section>;
}

function CaloriesCard({ d }: { d: Dashboard }) {
  const goal = d.goal?.daily_calories ?? 0;
  const eaten = d.totals.calories;
  const pct = goal ? Math.min(eaten / goal, 1) : 0;
  const over = goal > 0 && eaten > goal;
  const R = 54, C = 2 * Math.PI * R;
  const macros = [["Protein", d.totals.protein, 4], ["Carbs", d.totals.carbs, 4], ["Fats", d.totals.fats, 9]] as const;
  const total = macros.reduce((s, [, g, k]) => s + g * k, 0) || 1;
  return (
    <>
      <h2>Calories</h2>
      <div className="ring-wrap">
        <svg viewBox="0 0 140 140" className="ring" role="img" aria-label={`${eaten} of ${goal} kcal`}>
          <circle cx="70" cy="70" r={R} className="ring-bg" />
          <motion.circle cx="70" cy="70" r={R} className={over ? "ring-fg over" : "ring-fg"} strokeDasharray={C}
            initial={{ strokeDashoffset: C }} animate={{ strokeDashoffset: C * (1 - pct) }} transition={{ duration: 0.9, ease: "easeOut" }} />
        </svg>
        <div className="ring-text"><strong>{eaten}</strong><span>of {goal || "–"} kcal</span></div>
      </div>
      <p className="muted center">{!goal ? "Set a goal to see your target" : over ? `${eaten - goal} kcal over target` : `${goal - eaten} kcal left`}</p>
      <div className="macros">
        {macros.map(([n, g, k]) => (
          <div key={n}><span>{n}</span><strong>{g} g</strong>
            <div className="mbar"><motion.i animate={{ width: `${Math.round((g * k / total) * 100)}%` }} /></div></div>
        ))}
      </div>
    </>
  );
}

function WaterCard({ d, onAdd, onUndo }: { d: Dashboard; onAdd: (ml: number) => void; onUndo: () => void }) {
  const pct = Math.min(d.water_ml / d.water_goal_ml, 1) * 100;
  return (
    <>
      <h2>Water</h2>
      <div className="big">{(d.water_ml / 1000).toFixed(2)}<small> / {(d.water_goal_ml / 1000).toFixed(1)} L</small></div>
      <div className="track"><motion.i className="blue" animate={{ width: `${pct}%` }} transition={{ type: "spring", stiffness: 120, damping: 20 }} /></div>
      <div className="btns">
        {[250, 500].map((ml) => <motion.button key={ml} whileTap={{ scale: 0.95 }} onClick={() => onAdd(ml)}>+{ml} ml</motion.button>)}
        <button className="ghost" disabled={!d.water_ml} onClick={onUndo}>Undo</button>
      </div>
      <p className="muted">Goal is a rough estimate (~35 ml per kg).</p>
    </>
  );
}

function SleepCard({ d, onSave }: { d: Dashboard; onSave: (h: number) => void }) {
  const [h, setH] = useState(d.sleep_hours?.toString() ?? "");
  useEffect(() => setH(d.sleep_hours?.toString() ?? ""), [d.day, d.sleep_hours]);
  const ok = h !== "" && +h >= 0 && +h <= 24;
  const pct = Math.min((d.sleep_hours ?? 0) / d.sleep_goal_hours, 1) * 100;
  return (
    <>
      <h2>Sleep</h2>
      <div className="big">{d.sleep_hours ?? "–"}<small> / {d.sleep_goal_hours} h</small></div>
      <div className="track"><motion.i className="purple" animate={{ width: `${pct}%` }} /></div>
      <div className="btns">
        <input type="number" min={0} max={24} step={0.5} value={h} onChange={(e) => setH(e.target.value)} placeholder="Hours slept" aria-label="Hours slept" />
        <button disabled={!ok} onClick={() => onSave(+h)}>Save</button>
      </div>
    </>
  );
}

function AddFood({ meal, day, onAdded }: { meal: MealType; day: string; onAdded: () => void }) {
  const [q, setQ] = useState("");
  const [foods, setFoods] = useState<Food[]>([]);
  const [sel, setSel] = useState<Food | null>(null);
  const [grams, setGrams] = useState("100");
  const [err, setErr] = useState("");

  useEffect(() => {
    const t = setTimeout(() => api.foods(q).then(setFoods).catch((e) => setErr(e.message)), 250);
    return () => clearTimeout(t);
  }, [q]);

  const g = +grams;
  const valid = sel !== null && g > 0 && g <= 3000;
  const submit = () => sel && valid && api.logFood({ food_id: sel.food_id, grams: g, meal_type: meal, day }).then(onAdded).catch((e) => setErr(e.message));

  return (
    <motion.div className="addbox" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}>
      <input autoFocus value={q} onChange={(e) => { setQ(e.target.value); setSel(null); }} placeholder="Search food (English or Arabic)" aria-label="Search food" />
      {!sel && (
        <ul className="results">
          {foods.length === 0 && <li className="muted">No foods found</li>}
          {foods.map((f) => <li key={f.food_id}><button onClick={() => setSel(f)}>{foodName(f)}<small>{f.calories_per_100g} kcal / 100 g</small></button></li>)}
        </ul>
      )}
      {sel && (
        <div className="pick">
          <strong>{foodName(sel)}</strong>
          <label>Amount (grams)<input type="number" min={1} max={3000} value={grams} onChange={(e) => setGrams(e.target.value)} /></label>
          <p className="preview">{valid ? `${Math.round((sel.calories_per_100g * g) / 100)} kcal · P ${(sel.protein_per_100g * g / 100).toFixed(1)} · C ${(sel.carbs_per_100g * g / 100).toFixed(1)} · F ${(sel.fats_per_100g * g / 100).toFixed(1)}` : "Enter an amount"}</p>
          <button className="primary" disabled={!valid} onClick={submit}>Add to {meal}</button>
        </div>
      )}
      {err && <p className="err">{err}</p>}
    </motion.div>
  );
}

function Bars({ title, unit, days, values, goal }: { title: string; unit: string; days: string[]; values: (number | null)[]; goal?: number }) {
  const max = Math.max(goal ?? 0, ...values.map((v) => v ?? 0)) * 1.1 || 1;
  return (
    <div className="bars">
      <div className="bars-head"><strong>{title}</strong>{goal ? <span>goal {goal} {unit}</span> : null}</div>
      <div className="bars-body">
        {goal ? <i className="goal-line" style={{ bottom: `${(goal / max) * 100}%` }} /> : null}
        {values.map((v, i) => (
          <div key={days[i]} className="bcol" title={v == null ? "No data" : `${v} ${unit}`}>
            <motion.i className={i === values.length - 1 ? "now" : ""} initial={{ height: 0 }} animate={{ height: `${((v ?? 0) / max) * 100}%` }} transition={{ duration: 0.6, delay: i * 0.04 }} />
            <span>{new Date(days[i] + "T12:00:00").toLocaleDateString("en-GB", { weekday: "narrow" })}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
