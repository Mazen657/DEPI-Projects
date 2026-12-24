import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "./api";
import "./body.css";
import { useT, locale, T } from "./i18n";

export interface Field { key: string; label: string; short: string; unit: string; lo: number; hi: number }
type Vals = Record<string, string>;

export const MEASURE_FIELDS: Field[] = [
  { key: "waist_cm", label: "Waist (belly)", short: "Waist", unit: "cm", lo: 40, hi: 250 },
  { key: "hips_cm", label: "Hips", short: "Hips", unit: "cm", lo: 40, hi: 250 },
  { key: "chest_cm", label: "Chest", short: "Chest", unit: "cm", lo: 40, hi: 250 },
  { key: "arm_cm", label: "Arm", short: "Arm", unit: "cm", lo: 10, hi: 80 },
  { key: "thigh_cm", label: "Thigh (leg)", short: "Thigh", unit: "cm", lo: 20, hi: 120 },
  { key: "calf_cm", label: "Calf", short: "Calf", unit: "cm", lo: 15, hi: 80 },
];
export const INBODY_FIELDS: Field[] = [
  { key: "body_fat_pct", label: "Body fat (%)", short: "Fat", unit: "%", lo: 2, hi: 70 },
  { key: "body_water_pct", label: "Body water (%)", short: "Water", unit: "%", lo: 30, hi: 80 },
  { key: "protein_pct", label: "Protein (%)", short: "Protein", unit: "%", lo: 5, hi: 30 },
  { key: "bone_mass_kg", label: "Bone mineral content (kg)", short: "Bone", unit: "kg", lo: 0.5, hi: 10 },
];

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const fmt = (d: string) => new Date(d + "T12:00:00").toLocaleDateString(locale.value, { day: "numeric", month: "short", year: "numeric" });

export const empty = (f: Field[]): Vals => Object.fromEntries(f.map((x) => [x.key, ""]));
/** only the fields the user filled in, as numbers */
export const payload = (f: Field[], v: Vals): Record<string, number> =>
  Object.fromEntries(f.filter((x) => v[x.key].trim() !== "").map((x) => [x.key, +v[x.key]]));
/** "" when fine (empty is fine: everything is optional) */
export function check(f: Field[], v: Vals, t: T = (s) => s): string {
  for (const x of f) {
    const s = v[x.key].trim();
    if (s !== "" && !(+s >= x.lo && +s <= x.hi)) return t("{name} should be between {lo} and {hi} {unit}.", { name: t(x.short), lo: x.lo, hi: x.hi, unit: t(x.unit) });
  }
  return "";
}

export function FieldGrid({ fields, v, onChange }: { fields: Field[]; v: Vals; onChange: (key: string, val: string) => void }) {
  const { t } = useT();
  return (
    <div className="bf-grid">
      {fields.map((f) => (
        <label key={f.key}>{t(f.label)}
          <input type="number" inputMode="decimal" step="0.1" min={f.lo} max={f.hi} value={v[f.key]} placeholder={t(f.unit)} onChange={(e) => onChange(f.key, e.target.value)} />
        </label>
      ))}
    </div>
  );
}

/* eslint-disable @typescript-eslint/no-explicit-any */
type Entry = { id: number; measured_on: string } & Record<string, any>;

function LogCard({ title, hint, fields, list, add, remove }: {
  title: string; hint: string; fields: Field[];
  list: () => Promise<Entry[]>; add: (b: any) => Promise<unknown>; remove: (id: number) => Promise<unknown>;
}) {
  const { t } = useT();
  const today = iso(new Date());
  const [v, setV] = useState(empty(fields));
  const [date, setDate] = useState(today);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [err, setErr] = useState("");
  const [ok, setOk] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => { list().then(setEntries).catch(() => undefined); }, [list]);
  useEffect(load, [load]);
  const fail = (e: unknown) => setErr(e instanceof ApiError ? e.message : t("Something went wrong."));

  const save = async () => {
    setOk("");
    const bad = check(fields, v, t);
    const p = payload(fields, v);
    if (bad) return setErr(bad);
    if (!Object.keys(p).length) return setErr(t("Enter at least one value."));
    setErr(""); setBusy(true);
    try { await add({ ...p, measured_on: date }); setV(empty(fields)); setOk(t("Saved.")); load(); } catch (e) { fail(e); }
    setBusy(false);
  };

  return (
    <section className="pf-card">
      <h2>{title}</h2>
      <p className="muted">{hint}</p>
      <label>{t("Date")}<input type="date" value={date} max={today} onChange={(e) => setDate(e.target.value || today)} /></label>
      <FieldGrid fields={fields} v={v} onChange={(k, val) => { setV((s) => ({ ...s, [k]: val })); setOk(""); }} />
      {err && <div className="banner" role="alert">{t(err)}</div>}
      {ok && <div className="pf-ok" role="status">{ok}</div>}
      <button className="pf-primary" disabled={busy} onClick={save}>{busy ? t("Saving…") : t("Save")}</button>
      {entries.length > 0 && (
        <ul className="bf-hist" aria-label={t("{title} history", { title })}>
          {entries.map((e) => (
            <li key={e.id}>
              <span><b>{fmt(e.measured_on)}</b> {fields.filter((f) => e[f.key] != null).map((f) => `${t(f.short)} ${e[f.key]} ${t(f.unit)}`).join(" · ")}</span>
              <button aria-label={t("Delete entry")} onClick={() => remove(e.id).then(load).catch(fail)}>×</button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function BodyCards() {
  const { t } = useT();
  return (
    <>
      <LogCard title={t("Body measurements")} hint={t("In centimetres. Fill in only what you measured; you can add more any time.")} fields={MEASURE_FIELDS}
        list={api.measurements} add={api.addMeasurements} remove={api.deleteMeasurement} />
      <LogCard title={t("InBody values (manual)")} hint={t("Copy the numbers from your InBody result sheet. Everything is optional.")} fields={INBODY_FIELDS}
        list={api.inbodyEntries} add={api.addInbodyEntry} remove={api.deleteInbodyEntry} />
    </>
  );
}
