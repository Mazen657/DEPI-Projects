import { useEffect, useState } from "react";
import { ALLERGEN_IDS, AllergenId, api, ApiError } from "./api";
import { useT } from "./i18n";

const LABELS: Record<AllergenId, string> = {
  peanuts: "Peanuts", tree_nuts: "Tree nuts", milk: "Milk / dairy", eggs: "Eggs", gluten: "Gluten / wheat",
  fish: "Fish", shellfish: "Shellfish", soy: "Soy", sesame: "Sesame",
};

/** Controlled chips + "other" box, shared by the profile card and the sign-up (onboarding) step. */
export function AllergyPicker({ picked, other, onChange, disabled = false }: {
  picked: AllergenId[]; other: string; disabled?: boolean;
  onChange: (v: { allergens: AllergenId[]; other: string }) => void;
}) {
  const { t } = useT();
  const toggle = (id: AllergenId) =>
    onChange({ allergens: picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id], other });
  return (
    <>
      <div className="pf-chips" role="group" aria-label={t("Food allergies")}>
        {ALLERGEN_IDS.map((id) => (
          <button type="button" key={id} aria-pressed={picked.includes(id)} disabled={disabled} onClick={() => toggle(id)}>{t(LABELS[id])}</button>
        ))}
      </div>
      <label>{t("Other allergies or foods to avoid (separate with commas)")}
        <input value={other} maxLength={300} disabled={disabled} onChange={(e) => onChange({ allergens: picked, other: e.target.value })} />
      </label>
    </>
  );
}

/** Food allergies: saved on their own, read by the diet planner and the chat assistant. */
export default function AllergyCard() {
  const { t } = useT();
  const [picked, setPicked] = useState<AllergenId[]>([]);
  const [other, setOther] = useState("");
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    api.allergies()
      .then((a) => { setPicked(a.allergens); setOther(a.other); setLoaded(true); })
      .catch((e) => setMsg({ ok: false, text: e instanceof ApiError ? e.message : "Something went wrong." }));
  }, []);

  const save = async () => {
    setBusy(true); setMsg(null);
    try {
      await api.saveAllergies({ allergens: picked, other: other.trim() });
      setMsg({ ok: true, text: "Allergies saved. Generate a new diet plan to apply them." });
    } catch (e) {
      setMsg({ ok: false, text: e instanceof ApiError ? e.message : "Something went wrong." });
    }
    setBusy(false);
  };

  return (
    <section className="pf-card">
      <h2>{t("Food allergies")}</h2>
      <p className="muted">{t("Pick anything you can’t eat. Your diet plan and the assistant will avoid it.")}</p>
      <AllergyPicker picked={picked} other={other} disabled={!loaded} onChange={(v) => { setPicked(v.allergens); setOther(v.other); setMsg(null); }} />
      {msg && <div className={msg.ok ? "pf-ok" : "banner"} role={msg.ok ? "status" : "alert"}>{t(msg.text)}</div>}
      <button className="pf-primary" disabled={busy || !loaded} onClick={save}>{busy ? t("Saving…") : t("Save allergies")}</button>
      <span className="muted">{t("We match foods by name, so always check labels yourself. This is not medical advice.")}</span>
    </section>
  );
}
