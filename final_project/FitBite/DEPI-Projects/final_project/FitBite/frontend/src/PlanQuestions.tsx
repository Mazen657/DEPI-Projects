import { useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import { AllergenId, api, ApiError, Food, FoodChip, PlanAnswers } from "./api";
import { AllergyPicker } from "./Allergies";
import { locale, useT } from "./i18n";

const label = (f: FoodChip) => (locale.value.startsWith("ar") ? f.name_ar ?? f.food_name : f.name_ar ? `${f.food_name} · ${f.name_ar}` : f.food_name);

/** Search the foods table and collect foods as removable chips. */
function FoodPicker({ picked, blocked, onChange, placeholder }: {
  picked: FoodChip[]; blocked: number[]; placeholder: string; onChange: (v: FoodChip[]) => void;
}) {
  const { t } = useT();
  const [q, setQ] = useState("");
  const [results, setResults] = useState<Food[]>([]);
  const seq = useRef(0);

  useEffect(() => {
    const text = q.trim();
    if (!text) { setResults([]); return; }
    const mine = ++seq.current;
    const timer = setTimeout(() => {
      api.foods(text).then((r) => { if (mine === seq.current) setResults(r); }).catch(() => undefined);
    }, 250);
    return () => clearTimeout(timer);
  }, [q]);

  const taken = new Set([...picked.map((f) => f.food_id), ...blocked]);
  const shown = results.filter((f) => !taken.has(f.food_id));
  const add = (f: Food) => { onChange([...picked, { food_id: f.food_id, food_name: f.food_name, name_ar: f.name_ar }]); setQ(""); setResults([]); };

  return (
    <div className="pq-picker">
      <input value={q} placeholder={placeholder} onChange={(e) => setQ(e.target.value)} aria-label={placeholder} />
      {shown.length > 0 && (
        <ul className="pq-results" role="listbox">
          {shown.map((f) => <li key={f.food_id}><button type="button" onClick={() => add(f)}>{label(f)}</button></li>)}
        </ul>
      )}
      {q.trim() && results.length === 0 && <small className="muted">{t("No matching food. You can type it in the box below instead.")}</small>}
      {picked.length > 0 && (
        <div className="pf-chips">
          {picked.map((f) => (
            <button type="button" key={f.food_id} aria-pressed="true" title={t("Remove")} onClick={() => onChange(picked.filter((x) => x.food_id !== f.food_id))}>
              {label(f)} ✕
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** Shown before a diet plan is built: allergies (only if never answered), foods to remove, foods to include. */
export default function PlanQuestions({ busy, onSubmit, onCancel }: {
  busy: boolean; onSubmit: (a: PlanAnswers) => void; onCancel: () => void;
}) {
  const { t } = useT();
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  const [askAllergies, setAskAllergies] = useState(false);
  const [allergens, setAllergens] = useState<AllergenId[]>([]);
  const [allergyOther, setAllergyOther] = useState("");
  const [disliked, setDisliked] = useState<FoodChip[]>([]);
  const [dislikedOther, setDislikedOther] = useState("");
  const [liked, setLiked] = useState<FoodChip[]>([]);
  const [likedOther, setLikedOther] = useState("");

  useEffect(() => {
    api.planQuestions().then((q) => {
      setAskAllergies(!q.allergies_answered);
      setAllergens(q.allergies.allergens); setAllergyOther(q.allergies.other);
      setDisliked(q.disliked_foods); setDislikedOther(q.disliked_other);
      setLiked(q.liked_foods); setLikedOther(q.liked_other);
      setLoaded(true);
    }).catch((e) => { setError(e instanceof ApiError ? e.message : "Something went wrong."); setLoaded(true); });
  }, []);

  const submit = () => onSubmit({
    ...(askAllergies ? { allergens, allergies_other: allergyOther.trim() } : {}),
    disliked_food_ids: disliked.map((f) => f.food_id), disliked_other: dislikedOther.trim(),
    liked_food_ids: liked.map((f) => f.food_id), liked_other: likedOther.trim(),
  });
  let step = 0;

  return (
    <motion.section className="pq" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} aria-label={t("Before we build your plan")}>
      <h2>{t("Before we build your plan")}</h2>
      <p className="muted">{t("Answer a few quick questions so the plan fits you. You can leave anything empty.")}</p>
      {error && <div className="banner" role="alert">{t(error)}</div>}
      {!loaded ? <p className="loading">{t("Loading…")}</p> : (
        <>
          {askAllergies && (
            <div className="pq-step">
              <h3><span>{++step}</span>{t("Do you have any food allergies?")}</h3>
              <p className="muted">{t("Leave it empty if you have none. We will remember your answer.")}</p>
              <AllergyPicker picked={allergens} other={allergyOther} disabled={busy}
                onChange={(v) => { setAllergens(v.allergens); setAllergyOther(v.other); }} />
            </div>
          )}

          <div className="pq-step">
            <h3><span>{++step}</span>{t("Any food you don’t like? We will remove it from your plan.")}</h3>
            <FoodPicker picked={disliked} blocked={liked.map((f) => f.food_id)} onChange={setDisliked} placeholder={t("Search a food you dislike…")} />
            <label>{t("Other foods you dislike (separate with commas)")}
              <input value={dislikedOther} maxLength={300} disabled={busy} onChange={(e) => setDislikedOther(e.target.value)} />
            </label>
          </div>

          <div className="pq-step">
            <h3><span>{++step}</span>{t("Any food you’d love to see in your plan?")}</h3>
            <FoodPicker picked={liked} blocked={disliked.map((f) => f.food_id)} onChange={setLiked} placeholder={t("Search a food you want…")} />
            <label>{t("Other foods you want (separate with commas)")}
              <input value={likedOther} maxLength={300} disabled={busy} onChange={(e) => setLikedOther(e.target.value)} />
            </label>
          </div>

          <div className="dp-actions">
            <button className="dp-btn" disabled={busy} onClick={submit}>{busy ? t("Generating…") : t("Build my plan")}</button>
            <button className="dp-btn ghost" disabled={busy} onClick={onCancel}>{t("Cancel")}</button>
          </div>
        </>
      )}
    </motion.section>
  );
}
