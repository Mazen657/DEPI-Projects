import { useEffect, useState } from "react";
import { AnimatePresence, animate, motion } from "motion/react";
import { AllergenId, api, ApiError, OnboardingInput } from "./api";
import { AllergyPicker } from "./Allergies";
import { check, empty, FieldGrid, INBODY_FIELDS, MEASURE_FIELDS, payload } from "./BodyForms";
import { useT, locale } from "./i18n";

type Goal = OnboardingInput["goal_type"];
type Activity = OnboardingInput["activity_level"];

export const GOALS: { id: Goal; label: string; hint: string }[] = [
  { id: "lose", label: "Lose weight", hint: "Gentle calorie deficit" },
  { id: "maintain", label: "Maintain", hint: "Stay where you are" },
  { id: "gain", label: "Gain weight", hint: "Small calorie surplus" },
];
export const ACTIVITY: { id: Activity; label: string }[] = [
  { id: "sedentary", label: "Sedentary: little or no exercise" },
  { id: "light", label: "Light: 1–3 days a week" },
  { id: "moderate", label: "Moderate: 3–5 days a week" },
  { id: "active", label: "Active: 6–7 days a week" },
];
const TITLES = ["About you", "Your goal", "Food allergies", "Body measurements", "InBody"];
const TOTAL = TITLES.length;
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const MAX_MB = 5;

export default function Onboarding({ onDone }: { onDone: () => void }) {
  const { t } = useT();
  const [step, setStep] = useState(0);
  const [dir, setDir] = useState(1);
  const [f, setF] = useState({ gender: "", age: "", height: "", weight: "", goal: "maintain" as Goal, target: "", activity: "light" as Activity });
  const [file, setFile] = useState<File | null>(null);
  const [al, setAl] = useState<{ allergens: AllergenId[]; other: string }>({ allergens: [], other: "" });
  const [mv, setMv] = useState(empty(MEASURE_FIELDS));
  const [iv, setIv] = useState(empty(INBODY_FIELDS));
  const hasData = Object.keys(payload(MEASURE_FIELDS, mv)).length + Object.keys(payload(INBODY_FIELDS, iv)).length > 0;
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ kcal: number; warn: string } | null>(null);

  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((s) => ({ ...s, [k]: e.target.value }));
  const inRange = (v: string, lo: number, hi: number) => v !== "" && +v >= lo && +v <= hi;

  const validate = (): string => {
    if (step === 3) return check(MEASURE_FIELDS, mv, t);
    if (step === 0) {
      if (!f.gender) return t("Choose your gender.");
      if (!inRange(f.age, 10, 100)) return t("Enter a valid age (10–100).");
      if (!inRange(f.height, 100, 250)) return t("Enter your height in cm (100–250).");
      if (!inRange(f.weight, 30, 300)) return t("Enter your weight in kg (30–300).");
    }
    if (step === 1 && f.goal !== "maintain") {
      if (!inRange(f.target, 30, 300)) return t("Enter your target weight in kg.");
      if (f.goal === "lose" && +f.target >= +f.weight) return t("Target weight should be below your current weight.");
      if (f.goal === "gain" && +f.target <= +f.weight) return t("Target weight should be above your current weight.");
    }
    return "";
  };

  const go = (d: number) => {
    if (d > 0) {
      const bad = validate();
      if (bad) return setError(bad);
    }
    setError("");
    setDir(d);
    setStep((s) => s + d);
  };

  const pickFile = (picked: File | undefined) => {
    if (!picked) return;
    if (picked.size > MAX_MB * 1024 * 1024) return setError(t("File is larger than {n} MB.", { n: MAX_MB }));
    setError("");
    setFile(picked);
  };

  const finish = async () => {
    const bad = check(INBODY_FIELDS, iv, t);
    if (bad) return setError(bad);
    setBusy(true);
    setError("");
    try {
      const res = await api.onboarding({
        gender: f.gender as OnboardingInput["gender"],
        age: +f.age,
        height: +f.height,
        weight: +f.weight,
        activity_level: f.activity,
        goal_type: f.goal,
        ...(f.goal !== "maintain" && { target_weight: +f.target }),
      });
      let warn = "";
      if (al.allergens.length || al.other.trim()) {
        await api.saveAllergies({ allergens: al.allergens, other: al.other.trim() }).catch(() => { warn += " " + t("Your allergies weren’t saved: add them from your profile."); });
      }
      if (file) {
        try {
          await api.uploadInbody(file);
        } catch (e) {
          warn = t("Your profile is saved, but the InBody upload failed: {reason}", { reason: e instanceof ApiError ? t(e.message) : t("try again later.") });
        }
      }
      const today = iso(new Date());
      const m = payload(MEASURE_FIELDS, mv);
      const n = payload(INBODY_FIELDS, iv);
      if (Object.keys(m).length) await api.addMeasurements({ ...m, measured_on: today }).catch(() => { warn += " " + t("Your measurements weren’t saved: add them from your profile."); });
      if (Object.keys(n).length) await api.addInbodyEntry({ ...n, measured_on: today }).catch(() => { warn += " " + t("Your InBody values weren’t saved: add them from your profile."); });
      setResult({ kcal: res.daily_calories, warn: warn.trim() });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("Something went wrong. Try again."));
    }
    setBusy(false);
  };

  if (result) return <Result {...result} onDone={onDone} />;

  return (
    <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -16 }} transition={{ duration: 0.25 }}>
      <div className="progress"><motion.div className="bar" animate={{ width: `${((step + 1) / TOTAL) * 100}%` }} transition={{ type: "spring", stiffness: 200, damping: 26 }} /></div>
      <p className="step-label">{t("Step {n} of {total}", { n: step + 1, total: TOTAL })}</p>
      <h1>{t(TITLES[step])}</h1>

      <AnimatePresence mode="wait" custom={dir}>
        <motion.div
          key={step}
          custom={dir}
          variants={{ in: (d: number) => ({ opacity: 0, x: 40 * d }), mid: { opacity: 1, x: 0 }, out: (d: number) => ({ opacity: 0, x: -40 * d }) }}
          initial="in" animate="mid" exit="out" transition={{ duration: 0.2 }}
          className="fields"
        >
          {step === 0 && (
            <>
              <p className="sub">{t("This helps us calculate your daily calories.")}</p>
              <div className="seg" role="group" aria-label={t("Gender")}>
                {["Male", "Female"].map((g) => (
                  <button type="button" key={g} aria-pressed={f.gender === g} onClick={() => setF((s) => ({ ...s, gender: g }))}>{t(g)}</button>
                ))}
              </div>
              <div className="row2">
                <label>{t("Age")}<input type="number" value={f.age} onChange={set("age")} placeholder="22" /></label>
                <label>{t("Height (cm)")}<input type="number" step="0.1" value={f.height} onChange={set("height")} placeholder="175" /></label>
              </div>
              <label>{t("Current weight (kg)")}<input type="number" step="0.1" value={f.weight} onChange={set("weight")} placeholder="75" /></label>
            </>
          )}

          {step === 1 && (
            <>
              <div className="choices">
                {GOALS.map((g) => (
                  <button type="button" key={g.id} aria-pressed={f.goal === g.id} onClick={() => setF((s) => ({ ...s, goal: g.id }))}>
                    <strong>{t(g.label)}</strong><span>{t(g.hint)}</span>
                  </button>
                ))}
              </div>
              {f.goal !== "maintain" && (
                <label>{t("Target weight (kg)")}<input type="number" step="0.1" value={f.target} onChange={set("target")} placeholder={f.goal === "lose" ? "70" : "80"} /></label>
              )}
              <label>{t("Activity level")}<select value={f.activity} onChange={set("activity")}>
                  {ACTIVITY.map((a) => <option key={a.id} value={a.id}>{t(a.label)}</option>)}
                </select>
              </label>
            </>
          )}

          {step === 2 && (
            <>
              <p className="sub">{t("Pick anything you can’t eat. Your diet plan and the assistant will avoid it. Skip if you have none.")}</p>
              <AllergyPicker picked={al.allergens} other={al.other} onChange={setAl} />
            </>
          )}

          {step === 3 && (
            <>
              <p className="sub">{t("Optional. Add your measurements in cm now, or any time later from your profile.")}</p>
              <FieldGrid fields={MEASURE_FIELDS} v={mv} onChange={(k, val) => setMv((s) => ({ ...s, [k]: val }))} />
            </>
          )}

          {step === 4 && (
            <>
              <p className="sub">{t("Optional. Enter the values from your latest InBody result and upload the sheet if you like. You can add them later from your profile.")}</p>
              <FieldGrid fields={INBODY_FIELDS} v={iv} onChange={(k, val) => setIv((s) => ({ ...s, [k]: val }))} />
              <label className="drop">
                <input type="file" accept="image/jpeg,image/png,application/pdf" onChange={(e) => pickFile(e.target.files?.[0])} />
                <strong>{file ? file.name : t("Choose a file")}</strong>
                <span>{file ? t("Tap to change") : t("JPG, PNG or PDF, up to {n} MB", { n: MAX_MB })}</span>
              </label>
              {file && <button type="button" className="link" onClick={() => setFile(null)}>{t("Remove file")}</button>}
            </>
          )}
        </motion.div>
      </AnimatePresence>

      <AnimatePresence>
        {error && (
          <motion.div className="msg error" role="alert" initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: [0, -6, 6, -4, 4, 0] }} exit={{ opacity: 0 }} transition={{ duration: 0.4 }}>
            {t(error)}
          </motion.div>
        )}
      </AnimatePresence>

      <div className="btnrow">
        {step > 0 && <button type="button" className="out" onClick={() => go(-1)}>{t("Back")}</button>}
        {step < TOTAL - 1 ? (
          <motion.button className="go" type="button" onClick={() => go(1)} whileTap={{ scale: 0.97 }}>{t("Next")}</motion.button>
        ) : (
          <motion.button className="go" type="button" disabled={busy} onClick={finish} whileTap={{ scale: 0.97 }}>
            {busy ? t("Saving…") : file || hasData ? t("Finish") : t("Skip and finish")}
          </motion.button>
        )}
      </div>
    </motion.div>
  );
}

function Result({ kcal, warn, onDone }: { kcal: number; warn: string; onDone: () => void }) {
  const { t } = useT();
  const [n, setN] = useState(0);
  useEffect(() => {
    const c = animate(0, kcal, { duration: 1.4, ease: "easeOut", onUpdate: (v) => setN(Math.round(v)) });
    return () => c.stop();
  }, [kcal]);
  return (
    <motion.div className="welcome" initial={{ opacity: 0, scale: 0.94 }} animate={{ opacity: 1, scale: 1 }} transition={{ type: "spring", stiffness: 200, damping: 20 }}>
      <p className="sub">{t("Your daily calorie target")}</p>
      <div className="kcal">{n.toLocaleString(locale.value)}<small> {t("kcal")}</small></div>
      <p className="sub">{t("This is an estimate to get you started, not medical advice.")}</p>
      {warn && <div className="msg error" role="alert">{warn}</div>}
      <motion.button className="go" onClick={onDone} whileTap={{ scale: 0.97 }}>{t("Continue")}</motion.button>
    </motion.div>
  );
}
