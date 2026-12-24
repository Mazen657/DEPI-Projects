import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import { useNavigate } from "react-router-dom";
import { useChat, Spark, SUGGESTIONS } from "./ChatPanel";
import { useT, LangSwitch } from "./i18n";
import FoodPhoto from "./FoodPhoto";
import Markdown from "./Markdown";

/** FitBite AI as a full page: calm, light, one accent colour. */
export default function AssistantPage() {
  const { t } = useT();
  const navigate = useNavigate();
  const { msgs, busy, send, clear } = useChat();
  const [text, setText] = useState("");
  const taRef = useRef<HTMLTextAreaElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const empty = msgs.length === 0;

  useEffect(() => { taRef.current?.focus(); }, []);
  useEffect(() => { if (!empty) endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [msgs, busy, empty]);
  // the box grows with what you type (up to ~6 lines)
  useEffect(() => {
    const el = taRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 150)}px`;
  }, [text]);

  const submit = (raw = text) => {
    const m = raw.trim();
    if (!m || busy) return;
    setText("");
    send(m);
  };
  const onSubmit = (e: FormEvent) => { e.preventDefault(); submit(); };
  const onKey = (e: KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(); }
  };

  return (
    <div className="ai-page">
      <header className="ai-nav">
        <img src="/logo.jpeg" alt="FitBite" className="mini-logo" />
        <nav aria-label="FitBite">
          <button onClick={() => navigate("/")}>{t("Home")}</button>
          <button className="on" aria-current="page"><Spark size={14} /> FitBite AI</button>
          <button onClick={() => navigate("/diet")}>{t("Diet plan")}</button>
          <button onClick={() => navigate("/progress")}>{t("Progress")}</button>
        </nav>
        <LangSwitch />
      </header>

      <main className={`ai-main${empty ? " empty" : ""}`}>
        {empty ? (
          <motion.div className="ai-hello" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35 }}>
            <span className="ai-mark"><Spark size={28} /></span>
            <h1>{t("How can I help today?")}</h1>
            <p>{t("Ask me about your meals, your plan, or nutrition in general.")}</p>
          </motion.div>
        ) : (
          <div className="ai-thread" aria-live="polite">
            {msgs.map((m, i) => m.role === "user" ? (
              <div key={i} className="ai-u" dir="auto">{m.text}</div>
            ) : (
              <div key={i} className="ai-a">
                <span className="ai-av"><Spark size={15} /></span>
                <div className={`ai-a-body${m.error ? " err" : ""}`} dir="auto">
                  {m.error ? m.text : <Markdown text={m.text} />}
                  {m.refs && m.refs.length > 0 && (
                    <div className="ai-src">
                      <b>{t("Sources")}</b>
                      <div>
                        {m.refs.map((r, j) => {
                          const inner = <><em>{j + 1}</em><span>{r.title}</span></>;
                          return /^https?:\/\//.test(r.url ?? "")
                            ? <a key={j} href={r.url!} target="_blank" rel="noopener noreferrer">{inner}</a>
                            : <span key={j} className="ai-chip">{inner}</span>;
                        })}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            ))}
            {busy && (
              <div className="ai-a">
                <span className="ai-av"><Spark size={15} /></span>
                <div className="ai-typing" aria-label={t("Typing")}><i /><i /><i /></div>
              </div>
            )}
            <div ref={endRef} />
          </div>
        )}

        <div className="ai-composer">
          <FoodPhoto />
          <form className="ai-box" onSubmit={onSubmit}>
            <textarea ref={taRef} rows={1} value={text} maxLength={2000} dir="auto" onChange={(e) => setText(e.target.value)} onKeyDown={onKey} placeholder={t("Type your question…")} aria-label={t("Message")} />
            <button type="submit" className="ai-send" disabled={busy || !text.trim()} aria-label={t("Send")}>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M4 12h15M13 6l6 6-6 6" /></svg>
            </button>
          </form>
          {empty ? (
            <>
              <div className="ai-chips">
                {SUGGESTIONS.map((s) => <button key={s} type="button" onClick={() => submit(t(s))}>{t(s)}</button>)}
              </div>
              <p className="ai-note">{t("I can also log your water, sleep or weight. Just tell me.")}</p>
            </>
          ) : (
            <div className="ai-foot">
              <span>{t("AI can make mistakes. For medical decisions, talk to a professional.")}</span>
              <button type="button" disabled={busy} onClick={clear}>{t("Clear chat")}</button>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
