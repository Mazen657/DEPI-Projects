import { FormEvent, useState } from "react";
import { motion } from "motion/react";
import { useNavigate } from "react-router-dom";
import { Spark, SUGGESTIONS, useChat } from "./ChatPanel";
import { useT } from "./i18n";

/** Calm "ask FitBite AI" card at the top of the home page. Asking something opens the full assistant page. */
export default function AskHero() {
  const { t } = useT();
  const navigate = useNavigate();
  const { msgs, busy, send } = useChat();
  const [q, setQ] = useState("");

  const go = (raw = q) => {
    const msg = raw.trim();
    if (!msg || busy) return;
    setQ("");
    send(msg);
    navigate("/assistant");
  };
  const submit = (e: FormEvent) => { e.preventDefault(); go(); };

  return (
    <motion.section className="ai-hero" aria-label="FitBite AI" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }}>
      <span className="ai-hero-orb"><Spark size={28} /></span>
      <div className="ai-hero-main">
        <h2>{t("Ask FitBite AI")}</h2>
        <p>{t("Your nutrition brain: answers from trusted sources, built around your plan.")}</p>
        <form onSubmit={submit}>
          <input value={q} maxLength={2000} dir="auto" onChange={(e) => setQ(e.target.value)} placeholder={t("Ask anything about food, your plan, or your progress…")} aria-label={t("Message")} />
          <button type="submit" disabled={!q.trim() || busy}>{t("Ask")}</button>
        </form>
        <div className="ai-hero-chips">
          {SUGGESTIONS.map((s) => <button key={s} type="button" disabled={busy} onClick={() => go(t(s))}>{t(s)}</button>)}
          {msgs.length > 0 && <button type="button" className="ai-continue" onClick={() => navigate("/assistant")}>{t("Continue the conversation")}</button>}
        </div>
      </div>
    </motion.section>
  );
}
