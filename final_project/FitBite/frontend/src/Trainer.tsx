import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useT, LangSwitch } from "./i18n";
import "./trainer.css";

// Dev goes through the Vite proxy; a production build talks to the ML service on port 8001.
const ML_WS: string = (import.meta as any).env.VITE_ML_WS ?? ((import.meta as any).env.DEV
  ? `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ml`
  : `${location.protocol === "https:" ? "wss" : "ws"}://${location.hostname}:8001`);
const FRAME_MS = 100;

// server texts are English; these are their Arabic versions
const SERVER_AR: Record<string, string> = {
  "Keep your elbows closer to your body.": "قرّب كوعك من جسمك.",
  "Keep your body stable and avoid swinging.": "ثبّت جسمك ومتتمرجحش.",
  "Use a fuller range of motion.": "انزل واطلع بالمدى الكامل.",
  "Slow down and control the movement.": "هدّي السرعة واتحكم في الحركة.",
  "Good rep. Keep it up.": "عدة مظبوطة، كمّل.",
  "Pose not detected clearly. Please move into the camera frame.": "مش شايفك كويس، ادخل في كادر الكاميرا.",
  "Good": "ممتاز", "Fair": "مقبول", "Needs improvement": "محتاج تحسين", "Ready": "جاهز",
  "Calibrating": "بظبط القياس", "Pose unclear": "الوضعية مش واضحة",
  elbow_drift: "الكوع بيتحرك", body_swing: "الجسم بيتمرجح", incomplete_rom: "المدى ناقص", excessive_speed: "السرعة عالية",
};

type State = "idle" | "connecting" | "live" | "ending";
interface Result { rep_count: number; status: string; score: number | null; feedback: string | null; elbow_angle: number | null; pose_ok: boolean }
interface Summary { total_reps: number; average_score: number | null; good_reps: number; incorrect_reps: number; most_common_error: string | null }

export default function TrainerPage() {
  const { lang } = useT();
  const navigate = useNavigate();
  const L = (ar: string, en: string) => (lang === "ar" ? ar : en);
  const tr = (s: string) => (lang === "ar" ? SERVER_AR[s] ?? s : s.split("_").join(" "));

  const [state, setState] = useState<State>("idle");
  const [res, setRes] = useState<Result | null>(null);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState<"" | "camera" | "server">("");
  const video = useRef<HTMLVideoElement>(null);
  const ws = useRef<WebSocket | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const timer = useRef(0);
  const run = useRef(0); // bumps on every start/release so stale async work is ignored

  const release = useCallback(() => {
    run.current++;
    clearTimeout(timer.current);
    timer.current = 0;
    ws.current?.close();
    ws.current = null;
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
  }, []);

  const start = useCallback(async () => {
    release();
    const me = run.current;
    setError(""); setRes(null); setSummary(null); setState("connecting");
    const fail = (why: "camera" | "server") => { release(); setState("idle"); setError(why); };

    let media: MediaStream;
    try {
      media = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 960 }, facingMode: "user" }, audio: false });
    } catch {
      if (me === run.current) fail("camera");
      return;
    }
    if (me !== run.current) return media.getTracks().forEach((t) => t.stop());
    stream.current = media;
    const el = video.current!;
    el.srcObject = media;
    await el.play().catch(() => undefined);
    if (me !== run.current) return;

    const id = Math.random().toString(36).slice(2, 14);
    const sock = new WebSocket(`${ML_WS}/api/v1/analyze/${id}`);
    ws.current = sock;
    const canvas = document.createElement("canvas");
    let frame = 0, sentAt = 0;

    // one frame in flight at a time, so a slow server never builds up lag
    const send = () => {
      if (me !== run.current || sock.readyState !== WebSocket.OPEN) return;
      if (!el.videoWidth) { timer.current = window.setTimeout(send, FRAME_MS); return; }
      const k = Math.min(1, 640 / el.videoWidth);
      canvas.width = el.videoWidth * k; canvas.height = el.videoHeight * k;
      canvas.getContext("2d")!.drawImage(el, 0, 0, canvas.width, canvas.height);
      sentAt = performance.now();
      sock.send(JSON.stringify({ type: "frame", frame_id: ++frame, timestamp: sentAt, image: canvas.toDataURL("image/jpeg", 0.7).split(",")[1] }));
    };
    const next = () => { clearTimeout(timer.current); timer.current = window.setTimeout(send, Math.max(0, FRAME_MS - (performance.now() - sentAt))); };

    sock.onopen = () => {
      sock.send(JSON.stringify({ type: "start", protocol_version: "1.0", exercise: "biceps_curl", camera: { source: "webcam", view: "side" } }));
      setState("live");
      send();
    };
    sock.onmessage = (e) => {
      if (me !== run.current) return;
      const m = JSON.parse(e.data);
      if (m.type === "result") { setRes(m); if (timer.current !== -1) next(); }
      else if (m.type === "error" && timer.current !== -1) next();
      else if (m.type === "summary") { setSummary(m); release(); setState("idle"); }
    };
    sock.onclose = () => { if (me === run.current) fail("server"); };
  }, [release]);

  const stop = () => {
    clearTimeout(timer.current);
    timer.current = -1;
    if (ws.current?.readyState === WebSocket.OPEN) { setState("ending"); ws.current.send(JSON.stringify({ type: "end" }));
      const me = run.current;
      window.setTimeout(() => { if (me === run.current) { release(); setState("idle"); } }, 5000);
    }
    else { release(); setState("idle"); }
  };

  // opens live as soon as the page is visited; camera is released on leaving
  useEffect(() => { start(); return release; }, [start, release]);

  const hint = error === "camera" ? L("مقدرتش أفتح الكاميرا. اسمح للمتصفح باستخدامها وافتح الموقع من localhost أو HTTPS.", "Couldn’t open the camera. Allow access and use localhost or HTTPS.")
    : error === "server" ? L("خدمة التحليل مش متاحة. شغّلها بالأمر npm run ml وجرّب تاني.", "The analysis service is unreachable. Run npm run ml and try again.")
    : res?.feedback ? tr(res.feedback)
    : state === "connecting" ? L("بفتح الكاميرا…", "Opening the camera…")
    : state === "live" ? L("قف بجنبك للكاميرا وخلي دراعك وجسمك ظاهرين.", "Stand side-on with your arm and torso visible.")
    : L("دوس ابدأ لما تكون جاهز.", "Press start when you’re ready.");

  return (
    <main className="tr-page">
      <header className="tr-head">
        <button className="navbtn" onClick={() => navigate("/")}>{L("الرئيسية", "Home")}</button>
        <h1>{L("مدرب البايسبس", "Biceps trainer")}</h1>
        <LangSwitch />
      </header>

      <div className="tr-stage">
        <video ref={video} playsInline muted className={state === "idle" ? "off" : ""} />
        <div className="tr-reps" aria-live="polite"><b>{res?.rep_count ?? summary?.total_reps ?? 0}</b><span>{L("عدة", "reps")}</span></div>
        <p className={`tr-hint ${error || res?.pose_ok === false ? "warn" : ""}`} role="status">{hint}</p>
      </div>

      <div className="tr-bar">
        <dl>
          <div><dt>{L("الأداء", "Form")}</dt><dd>{res ? tr(res.status) : "—"}</dd></div>
          <div><dt>{L("تقييم آخر عدة", "Last rep score")}</dt><dd>{res?.score ?? "—"}</dd></div>
          <div><dt>{L("زاوية الكوع", "Elbow angle")}</dt><dd>{res?.elbow_angle != null ? `${Math.round(res.elbow_angle)}°` : "—"}</dd></div>
        </dl>
        {state === "idle"
          ? <button className="tr-go" onClick={start}>{L("ابدأ", "Start")}</button>
          : <button className="tr-go stop" onClick={stop} disabled={state === "ending"}>{L("إنهاء التمرين", "Finish workout")}</button>}
      </div>

      {summary && (
        <section className="tr-summary">
          <h2>{L("ملخص التمرين", "Workout summary")}</h2>
          <p>{L("العدات", "Reps")}: {summary.total_reps} ({L("صح", "good")} {summary.good_reps}، {L("محتاجة تحسين", "to improve")} {summary.incorrect_reps})</p>
          <p>{L("متوسط التقييم", "Average score")}: {summary.average_score != null ? Math.round(summary.average_score) : "—"}</p>
          {summary.most_common_error && <p>{L("أكتر خطأ", "Most common error")}: {tr(summary.most_common_error)}</p>}
        </section>
      )}
    </main>
  );
}
