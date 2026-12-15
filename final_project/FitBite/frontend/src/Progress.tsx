import { useEffect, useState } from "react";
import { DATA_CHANGED } from "./ChatPanel";
import { motion } from "motion/react";
import { useNavigate } from "react-router-dom";
import { api, ApiError, Progress } from "./api";
import { INBODY_FIELDS, MEASURE_FIELDS, Field } from "./BodyForms";
import "./progress.css";
import { useT, locale } from "./i18n";

interface Pt { day: string; value: number }
const short = (d: string) => new Date(d + "T12:00:00").toLocaleDateString(locale.value, { day: "numeric", month: "short" });
const sign = (n: number) => (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(+n.toFixed(1));

function LineChart({ points, unit, target, label }: { points: Pt[]; unit: string; target?: number | null; label: string }) {
  const { t } = useT();
  const W = 640, H = 240, P = { l: 48, r: 16, t: 16, b: 30 };
  if (points.length === 0) return <p className="muted">{t("No entries yet.")}</p>;
  const ts = points.map((p) => new Date(p.day + "T12:00:00").getTime());
  const t0 = Math.min(...ts), t1 = Math.max(...ts);
  const vals = points.map((p) => p.value).concat(target != null ? [target] : []);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  const pad = (hi - lo) * 0.15 || 1;
  lo -= pad; hi += pad;
  const x = (t: number) => P.l + (t1 === t0 ? (W - P.l - P.r) / 2 : ((t - t0) / (t1 - t0)) * (W - P.l - P.r));
  const y = (v: number) => P.t + (1 - (v - lo) / (hi - lo)) * (H - P.t - P.b);
  const d = points.map((p, i) => `${i ? "L" : "M"}${x(ts[i]).toFixed(1)} ${y(p.value).toFixed(1)}`).join(" ");
  const ticks = [lo, (lo + hi) / 2, hi];
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="lc" role="img" aria-label={t("{label}: {n} entries from {from} to {to}", { label, n: points.length, from: short(points[0].day), to: short(points[points.length - 1].day) })}>
      {ticks.map((v) => (
        <g key={v}>
          <line x1={P.l} x2={W - P.r} y1={y(v)} y2={y(v)} className="lc-grid" />
          <text x={P.l - 8} y={y(v) + 4} textAnchor="end" className="lc-t">{+v.toFixed(1)}</text>
        </g>
      ))}
      {target != null && <><line x1={P.l} x2={W - P.r} y1={y(target)} y2={y(target)} className="lc-target" /><text x={W - P.r} y={y(target) - 6} textAnchor="end" className="lc-t">{t("target {n}", { n: target })}</text></>}
      <motion.path d={d} className="lc-line" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 0.9, ease: "easeOut" }} />
      {points.map((p, i) => (
        <circle key={p.day} cx={x(ts[i])} cy={y(p.value)} r={4} className="lc-dot"><title>{short(p.day)}: {p.value} {unit}</title></circle>
      ))}
      <text x={P.l} y={H - 8} className="lc-t">{short(points[0].day)}</text>
      {points.length > 1 && <text x={W - P.r} y={H - 8} textAnchor="end" className="lc-t">{short(points[points.length - 1].day)}</text>}
    </svg>
  );
}

function Summary({ points, unit }: { points: Pt[]; unit: string }) {
  const { t } = useT();
  if (!points.length) return null;
  const first = points[0], last = points[points.length - 1];
  return (
    <p className="pg-sum"><strong>{last.value} {unit}</strong>
      {points.length > 1 && <span> · {t("{change} {unit} since {date}", { change: sign(last.value - first.value), unit, date: short(first.day) })}</span>}</p>
  );
}

function MetricChart({ title, fields, rows }: { title: string; fields: Field[]; rows: Record<string, any>[] }) {
  const { t } = useT(); // eslint-disable-line @typescript-eslint/no-explicit-any
  const [key, setKey] = useState(fields[0].key);
  const f = fields.find((x) => x.key === key)!;
  const pts: Pt[] = rows.filter((r) => r[key] != null).map((r) => ({ day: r.measured_on, value: r[key] }));
  return (
    <section className="pf-card">
      <h2>{title}</h2>
      <div className="pg-tabs" role="tablist">
        {fields.map((x) => <button key={x.key} role="tab" aria-selected={x.key === key} onClick={() => setKey(x.key)}>{t(x.short)}</button>)}
      </div>
      <Summary points={pts} unit={t(f.unit)} />
      <LineChart key={key} points={pts} unit={t(f.unit)} label={t(f.label)} />
      {pts.length === 0 && <p className="muted">{t("Add values from your profile (Body data) to see the trend.")}</p>}
      {pts.length === 1 && <p className="muted">{t("Add one more entry on another day to see a trend line.")}</p>}
    </section>
  );
}

export default function ProgressPage() {
  const { t } = useT();
  const navigate = useNavigate();
  const onBack = () => navigate("/");
  const [d, setD] = useState<Progress | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const load = () => api.progress().then(setD).catch((e) => setError(e instanceof ApiError ? e.message : t("Something went wrong.")));
    load();
    window.addEventListener(DATA_CHANGED, load); // the chat assistant logged a weight
    return () => window.removeEventListener(DATA_CHANGED, load);
  }, []);

  const wp: Pt[] = d ? d.weights.map((w) => ({ day: w.day, value: w.weight })) : [];
  return (
    <div className="pf">
      <button className="pf-back" onClick={onBack}>{t("‹ Back to dashboard")}</button>
      <h1 className="pf-title">{t("Progress")}</h1>
      {error && <div className="banner" role="alert">{t(error)}</div>}
      {!d && !error && <p className="loading">{t("Loading…")}</p>}
      {d && (
        <>
          <section className="pf-card">
            <h2>{t("Weight")}</h2>
            <Summary points={wp} unit={t("kg")} />
            <LineChart points={wp} unit={t("kg")} target={d.target_weight} label={t("Weight")} />
            {wp.length < 2 && <p className="muted">{t("Log your weight on a few different days to see the trend.")}</p>}
          </section>
          <MetricChart title={t("Body measurements")} fields={MEASURE_FIELDS} rows={d.measurements} />
          <MetricChart title={t("InBody")} fields={INBODY_FIELDS} rows={d.inbody} />
        </>
      )}
    </div>
  );
}