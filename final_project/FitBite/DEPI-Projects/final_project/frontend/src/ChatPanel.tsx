import { createContext, ReactNode, useCallback, useContext, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { api, ApiError } from "./api";
import { useT } from "./i18n";
import "./assistant.css";

// local date as YYYY-MM-DD (same idea as Home.tsx: toISOString would shift the day near midnight)
const localDay = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
/** Other pages listen to this to reload after the assistant changed water / sleep / weight. */
export const DATA_CHANGED = "fitbite:data-changed";

export const SUGGESTIONS = ["What should I eat before a workout?", "Why is my calorie target what it is?", "Give me a high-protein snack idea"];

export interface Msg { role: "user" | "assistant"; text: string; refs?: { title: string; url?: string | null }[]; error?: boolean }
interface Chat { msgs: Msg[]; busy: boolean; send: (text: string) => void; clear: () => void }

const ChatCtx = createContext<Chat | null>(null);

/** Keeps the conversation alive while you move between pages (wrap the logged-in routes with it). */
export function ChatProvider({ children }: { children: ReactNode }) {
  const { t } = useT();
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [busy, setBusy] = useState(false);

  const send = useCallback(async (raw: string) => {
    const msg = raw.trim();
    if (!msg || busy) return;
    setMsgs((m) => [...m, { role: "user", text: msg }]);
    setBusy(true);
    try {
      const r = await api.chat(msg, localDay());
      if (r.changed?.length) window.dispatchEvent(new CustomEvent(DATA_CHANGED));
      setMsgs((m) => [...m, { role: "assistant", text: r.reply, refs: r.references }]);
    } catch (e) {
      setMsgs((m) => [...m, { role: "assistant", text: e instanceof ApiError ? t(e.message) : t("Something went wrong."), error: true }]);
    }
    setBusy(false);
  }, [busy, t]);

  const clear = useCallback(() => setMsgs([]), []);
  return <ChatCtx.Provider value={{ msgs, busy, send, clear }}>{children}</ChatCtx.Provider>;
}

export function useChat(): Chat {
  const c = useContext(ChatCtx);
  if (!c) throw new Error("useChat must be used inside <ChatProvider>");
  return c;
}

/** The assistant's sparkle mark. */
export function Spark({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M12 2l1.9 5.6L19.5 9.5l-5.6 1.9L12 17l-1.9-5.6L4.5 9.5l5.6-1.9L12 2z" />
      <path d="M19 15l.9 2.6 2.6.9-2.6.9L19 22l-.9-2.6-2.6-.9 2.6-.9L19 15z" opacity=".75" />
    </svg>
  );
}

/** Small button that takes you to the assistant from Diet plan / Progress / Profile (Home has the big card, the assistant page is the assistant). */
export function ChatFab() {
  const { t } = useT();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  if (pathname === "/" || pathname === "/assistant") return null;
  return (
    <button className="ai-fab" aria-label={t("Open the nutrition assistant")} onClick={() => navigate("/assistant")}>
      <Spark size={18} /><span>{t("Ask FitBite AI")}</span>
    </button>
  );
}
