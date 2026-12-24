import { useState } from "react";
import { api, ApiError, Food, MealType, PhotoResult } from "./api";
import { DATA_CHANGED } from "./ChatPanel";

const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const MEALS: [MealType, string, string][] = [["breakfast", "فطار", "Breakfast"], ["lunch", "غدا", "Lunch"], ["dinner", "عشا", "Dinner"], ["snack", "سناك", "Snack"]];

/** Upload a meal photo, answer the assistant's questions, then save to the meal history. */
export default function FoodPhoto() {
  const ar = document.documentElement.dir === "rtl";
  const L = (a: string, e: string) => (ar ? a : e);
  const [res, setRes] = useState<PhotoResult | null>(null);
  const [pick, setPick] = useState(0);
  const [food, setFood] = useState<Food | null>(null);
  const [found, setFound] = useState<Food[]>([]);
  const [grams, setGrams] = useState("");
  const [meal, setMeal] = useState<MealType | "">("");
  const [extras, setExtras] = useState<Record<number, string>>({});
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");

  const run = async (job: () => Promise<void>) => {
    setBusy(true); setNote("");
    try { await job(); } catch (e) { setNote(e instanceof ApiError ? e.message : L("حصلت مشكلة", "Something went wrong")); }
    setBusy(false);
  };
  const choose = (r: PhotoResult, i: number) => { setPick(i); setFood(r.candidates[i].foods[0] ?? null); setFound([]); setExtras({}); };
  const upload = (file?: File) => file && run(async () => {
    setRes(null); setGrams(""); setMeal(""); setAnswer("");
    const r = await api.foodPhoto(file, ar ? "ar" : "en");
    setRes(r); choose(r, 0);
  });
  const reply = () => run(async () => {
    const a = await api.photoAnswer(answer);
    if (a.grams) setGrams(String(a.grams));
    if (a.meal_type) setMeal(a.meal_type);
    setNote(L("راجع البيانات تحت وأكد. الإضافات اختارها من الأزرار.", "Check the details below and confirm. Pick add-ons with the buttons."));
  });
  const save = () => run(async () => {
    const items = [{ id: food!.food_id, g: Number(grams) }, ...Object.entries(extras).map(([id, g]) => ({ id: Number(id), g: Number(g) }))];
    if (items.some((x) => !(x.g > 0 && x.g <= 3000))) { setNote(L("اكتب الجرامات لكل صنف", "Enter grams for every item")); return; }
    for (const x of items) await api.logFood({ food_id: x.id, grams: x.g, meal_type: meal as MealType, day: today() });
    window.dispatchEvent(new CustomEvent(DATA_CHANGED));
    setRes(null);
    setNote(L("اتضافت في سجل وجبات النهارده ✅", "Added to today’s meal history ✅"));
  });

  const name = (f: Food) => (ar && f.name_ar) || f.food_name;
  const chip = (on: boolean) => ({ border: "1px solid #1f6b2c", borderRadius: 99, padding: "5px 12px", cursor: "pointer", background: on ? "#1f6b2c" : "#fff", color: on ? "#fff" : "#14451f" });
  const row = { display: "flex", flexWrap: "wrap" as const, gap: 6, marginTop: 8, alignItems: "center" };
  const field = { border: "1px solid #d6e6d9", borderRadius: 12, padding: "7px 10px", minWidth: 0 };
  const c = res?.candidates[pick];

  return (
    <div style={{ marginBottom: 10 }}>
      <label style={{ ...chip(false), display: "inline-block" }}>
        📷 {busy ? L("لحظة…", "Working…") : L("صوّر أكلك", "Add a meal photo")}
        <input type="file" hidden disabled={busy} accept="image/jpeg,image/png,image/webp" onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} />
      </label>
      {res && c && (
        <div style={{ ...field, marginTop: 8, padding: 12, background: "#fff", maxHeight: "45vh", overflowY: "auto" }}>
          <p dir="auto" style={{ margin: 0 }}>{res.question}</p>
          <div style={row}>
            {res.candidates.map((x, i) => <button key={x.label} type="button" style={chip(i === pick)} onClick={() => choose(res, i)}>{ar ? x.name_ar : x.name_en} {x.confidence}%</button>)}
          </div>
          <div style={row}>
            <input style={{ ...field, flex: 1 }} dir="auto" value={answer} onChange={(e) => setAnswer(e.target.value)} placeholder={L("مثلاً: حوالي ٣٠٠ جرام على الغدا", "e.g. about 300 g for lunch")} />
            <button type="button" style={chip(false)} disabled={busy || !answer.trim()} onClick={reply}>{L("رد", "Reply")}</button>
          </div>
          <div style={row}>
            <span>{L("هتتسجل كـ:", "Save as:")} <b>{food ? name(food) : L("مش موجودة، دوّر عليها", "not found, search for it")}</b></span>
            <input style={field} dir="auto" placeholder={L("أكلة تانية؟ دوّر", "Different food? Search")} onChange={async (e) => { const q = e.target.value.trim(); setFound(q ? await api.foods(q).catch(() => []) : []); }} />
          </div>
          <div style={row}>{found.slice(0, 6).map((f) => <button key={f.food_id} type="button" style={chip(f.food_id === food?.food_id)} onClick={() => setFood(f)}>{name(f)}</button>)}</div>
          <div style={row}>
            <input style={{ ...field, width: 110 }} type="number" min={1} max={3000} value={grams} onChange={(e) => setGrams(e.target.value)} placeholder={L("جرام", "grams")} />
            {MEALS.map(([m, a, e]) => <button key={m} type="button" style={chip(meal === m)} onClick={() => setMeal(m)}>{L(a, e)}</button>)}
          </div>
          <div style={row}>
            {c.extras.map((f) => (
              <span key={f.food_id}>
                <button type="button" style={chip(f.food_id in extras)} onClick={() => setExtras((x) => { const n = { ...x }; if (f.food_id in n) delete n[f.food_id]; else n[f.food_id] = ""; return n; })}>+ {name(f)}</button>
                {f.food_id in extras && <input style={{ ...field, width: 80 }} type="number" placeholder={L("جرام", "g")} value={extras[f.food_id]} onChange={(e) => setExtras({ ...extras, [f.food_id]: e.target.value })} />}
              </span>
            ))}
          </div>
          <div style={row}>
            <button type="button" style={chip(true)} disabled={busy || !food || !grams || !meal} onClick={save}>{L("تمام، ضيفها", "Looks good, add it")}</button>
            <button type="button" style={chip(false)} onClick={() => setRes(null)}>{L("إلغاء", "Cancel")}</button>
          </div>
        </div>
      )}
      {note && <p dir="auto" role="status" style={{ margin: "6px 0 0" }}>{note}</p>}
    </div>
  );
}
