import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { AR } from "./ar";

export type Lang = "ar" | "en";
export type T = (s: string, vars?: Record<string, string | number>) => string;

/** date locale for helpers that run outside React hooks; LangProvider keeps it in sync */
export const locale = { value: "ar-EG-u-nu-latn" };

interface Ctx { lang: Lang; setLang: (l: Lang) => void; t: T }
const LangCtx = createContext<Ctx>({ lang: "ar", setLang: () => undefined, t: (s) => s });
const KEY = "fitbite_lang";

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Lang>(() => {
    try { return localStorage.getItem(KEY) === "en" ? "en" : "ar"; } catch { return "ar"; }
  });
  locale.value = lang === "ar" ? "ar-EG-u-nu-latn" : "en-GB"; // Arabic month names, Western digits

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    try { localStorage.setItem(KEY, lang); } catch { /* storage unavailable */ }
  }, [lang]);

  const t = useCallback<T>((s, vars) => {
    let out = lang === "ar" ? AR[s] ?? s : s;
    if (vars) for (const k of Object.keys(vars)) out = out.split(`{${k}}`).join(String(vars[k]));
    return out;
  }, [lang]);

  const value = useMemo(() => ({ lang, setLang, t }), [lang, t]);
  return <LangCtx.Provider value={value}>{children}</LangCtx.Provider>;
}

export const useT = () => useContext(LangCtx);

export function LangSwitch({ className = "" }: { className?: string }) {
  const { lang, setLang } = useT();
  return (
    <button className={`lang-switch ${className}`} onClick={() => setLang(lang === "ar" ? "en" : "ar")} aria-label={lang === "ar" ? "Switch to English" : "التبديل إلى العربية"}>
      {lang === "ar" ? "EN" : "ع"}
    </button>
  );
}
