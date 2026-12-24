import { ChangeEvent, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { useNavigate } from "react-router-dom";
import { api, ApiError, fetchAvatar, OnboardingInput, ProfileData } from "./api";
import { ACTIVITY, GOALS } from "./Onboarding";
import { BodyCards } from "./BodyForms";
import AllergyCard from "./Allergies";
import "./profile.css";
import { useT } from "./i18n";

type Goal = OnboardingInput["goal_type"];
type Activity = OnboardingInput["activity_level"];
const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_PHOTO_MB = 3;

export function Avatar({ version, name, size = 48 }: { version: number; name: string; size?: number }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let url: string | null = null;
    let stale = false;
    fetchAvatar().then((u) => {
      if (stale) return u && URL.revokeObjectURL(u);
      url = u;
      setSrc(u);
    });
    return () => {
      stale = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [version]);
  const box = { width: size, height: size, fontSize: size * 0.42 };
  return src ? <img className="avatar" style={box} src={src} alt="" /> : <span className="avatar" style={box} aria-hidden="true">{name.trim().charAt(0).toUpperCase() || "?"}</span>;
}

interface Props {
  avatarVersion: number;
  onAvatarChange: () => void;
  onUserChange: () => void;
}

export default function ProfilePage({ avatarVersion, onAvatarChange, onUserChange }: Props) {
  const { t } = useT();
  const navigate = useNavigate();
  const onBack = () => navigate("/");
  const [p, setP] = useState<ProfileData | null>(null);
  const [f, setF] = useState({ name: "", gender: "", age: "", height: "", weight: "", activity: "light" as Activity, goal: "maintain" as Goal, target: "" });
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [photoBusy, setPhotoBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const fill = (d: ProfileData) => {
    setP(d);
    setF({
      name: d.name, gender: d.gender ?? "", age: d.age?.toString() ?? "", height: d.height?.toString() ?? "", weight: d.weight?.toString() ?? "",
      activity: (d.activity_level as Activity) ?? "light", goal: (d.goal?.goal_type as Goal) ?? "maintain", target: d.goal && d.goal.goal_type !== "maintain" ? d.goal.target_weight.toString() : "",
    });
  };
  const fail = (e: unknown) => setError(e instanceof ApiError ? e.message : t("Something went wrong."));
  useEffect(() => { api.profile().then(fill).catch(fail); }, []);

  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => { setF((s) => ({ ...s, [k]: e.target.value })); setNotice(""); };
  const inRange = (v: string, lo: number, hi: number) => v !== "" && +v >= lo && +v <= hi;

  const validate = () => {
    if (f.name.trim().length < 2) return t("Enter your name.");
    if (!f.gender) return t("Choose your gender.");
    if (!inRange(f.age, 10, 100)) return t("Enter a valid age (10–100).");
    if (!inRange(f.height, 100, 250)) return t("Enter your height in cm (100–250).");
    if (!inRange(f.weight, 30, 300)) return t("Enter your weight in kg (30–300).");
    if (f.goal !== "maintain") {
      if (!inRange(f.target, 30, 300)) return t("Enter your target weight in kg.");
      if (f.goal === "lose" && +f.target >= +f.weight) return t("Target weight should be below your current weight.");
      if (f.goal === "gain" && +f.target <= +f.weight) return t("Target weight should be above your current weight.");
    }
    return "";
  };

  const save = async () => {
    const bad = validate();
    if (bad) return setError(bad);
    setError(""); setNotice(""); setBusy(true);
    try {
      const r = await api.updateProfile({
        name: f.name.trim(), gender: f.gender as OnboardingInput["gender"], age: +f.age, height: +f.height, weight: +f.weight,
        activity_level: f.activity, goal_type: f.goal, ...(f.goal !== "maintain" && { target_weight: +f.target }),
      });
      setNotice(t("Saved. Your daily target is now {kcal} kcal.", { kcal: r.daily_calories }) + (r.weeks_to_goal ? " " + t("About {n} weeks to your goal.", { n: r.weeks_to_goal }) : ""));
      api.profile().then(fill);
      onUserChange();
    } catch (e) { fail(e); }
    setBusy(false);
  };

  const pickPhoto = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (!PHOTO_TYPES.includes(file.type)) return setError(t("Choose a JPG, PNG, or WEBP photo."));
    if (file.size > MAX_PHOTO_MB * 1024 * 1024) return setError(t("Photo is larger than {n} MB.", { n: MAX_PHOTO_MB }));
    setError(""); setPhotoBusy(true);
    try { await api.uploadAvatar(file); onAvatarChange(); setP((d) => d && { ...d, has_avatar: true }); } catch (err) { fail(err); }
    setPhotoBusy(false);
  };
  const removePhoto = async () => {
    setPhotoBusy(true);
    try { await api.deleteAvatar(); onAvatarChange(); setP((d) => d && { ...d, has_avatar: false }); } catch (err) { fail(err); }
    setPhotoBusy(false);
  };

  if (!p) return <div className="pf"><button className="pf-back" onClick={onBack}>{t("‹ Back")}</button>{error ? <div className="banner">{t(error)}</div> : <p className="loading">{t("Loading…")}</p>}</div>;

  return (
    <motion.div className="pf" initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25 }}>
      <button className="pf-back" onClick={onBack}>{t("‹ Back to dashboard")}</button>
      <h1 className="pf-title">{t("Your profile")}</h1>

      <section className="pf-card pf-photo">
        <Avatar version={avatarVersion} name={f.name || p.name} size={96} />
        <div>
          <strong>{p.name}</strong>
          <span className="muted">{p.email}</span>
          <div className="pf-btns">
            <button className="pf-primary" disabled={photoBusy} onClick={() => fileRef.current?.click()}>{photoBusy ? t("Working…") : p.has_avatar ? t("Change photo") : t("Add photo")}</button>
            {p.has_avatar && <button className="pf-ghost" disabled={photoBusy} onClick={removePhoto}>{t("Remove")}</button>}
          </div>
          <input ref={fileRef} type="file" accept={PHOTO_TYPES.join(",")} hidden onChange={pickPhoto} />
          <span className="muted">{t("JPG, PNG or WEBP, up to {n} MB. We crop it to a square.", { n: MAX_PHOTO_MB })}</span>
        </div>
      </section>

      <section className="pf-card">
        <h2>{t("About you")}</h2>
        <label>{t("Name")}<input value={f.name} onChange={set("name")} autoComplete="name" /></label>
        <div className="pf-seg" role="group" aria-label={t("Gender")}>
          {["Male", "Female"].map((g) => <button type="button" key={g} aria-pressed={f.gender === g} onClick={() => { setF((s) => ({ ...s, gender: g })); setNotice(""); }}>{t(g)}</button>)}
        </div>
        <div className="pf-row">
          <label>{t("Age")}<input type="number" value={f.age} onChange={set("age")} /></label>
          <label>{t("Height (cm)")}<input type="number" step="0.1" value={f.height} onChange={set("height")} /></label>
          <label>{t("Weight (kg)")}<input type="number" step="0.1" value={f.weight} onChange={set("weight")} /></label>
        </div>
        <label>{t("Activity level")}<select value={f.activity} onChange={set("activity")}>{ACTIVITY.map((a) => <option key={a.id} value={a.id}>{t(a.label)}</option>)}</select>
        </label>
      </section>

      <section className="pf-card">
        <h2>{t("Your goal")}</h2>
        <div className="pf-choices">
          {GOALS.map((g) => <button type="button" key={g.id} aria-pressed={f.goal === g.id} onClick={() => { setF((s) => ({ ...s, goal: g.id })); setNotice(""); }}><strong>{t(g.label)}</strong><span>{t(g.hint)}</span></button>)}
        </div>
        {f.goal !== "maintain" && <label>{t("Target weight (kg)")}<input type="number" step="0.1" value={f.target} onChange={set("target")} /></label>}
        {p.goal && (
          <p className="pf-summary">{t("Current target: {kcal} kcal a day", { kcal: p.goal.daily_calories })}{p.weeks_to_goal ? " · " + t("about {n} weeks to reach {w} kg", { n: p.weeks_to_goal, w: p.goal.target_weight }) : ""}. {t("It’s an estimate, not medical advice, and it updates when you save.")}</p>
        )}
      </section>

      <AnimatePresence>
        {error && <motion.div className="banner" role="alert" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>{t(error)}</motion.div>}
        {notice && <motion.div className="pf-ok" role="status" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>{notice}</motion.div>}
      </AnimatePresence>
      <motion.button className="pf-save" disabled={busy} onClick={save} whileTap={{ scale: 0.98 }}>{busy ? t("Saving…") : t("Save changes")}</motion.button>

      <AllergyCard />

      <h2 className="pf-sub">{t("Body data")}{" "}<span>{t("(optional, saved separately)")}</span></h2>
      <BodyCards />
    </motion.div>
  );
}
