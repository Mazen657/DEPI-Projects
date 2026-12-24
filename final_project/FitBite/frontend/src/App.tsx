import { FormEvent, useEffect, useState } from "react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { api, ApiError, Profile, tokenStore } from "./api";
import Onboarding from "./Onboarding";
import { Navigate, Outlet, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import Home from "./Home";
import ProfilePage from "./Profile";
import DietPlanPage from "./DietPlan";
import ProgressPage from "./Progress";
import { ChatProvider, ChatFab } from "./ChatPanel";
import AssistantPage from "./AssistantPage";
import TrainerPage from "./Trainer";
import { useT, LangSwitch } from "./i18n";
import BackgroundLogo from "./BackgroundLogo";
import { Ripples, ScrollProgress } from "./Interactive";

type Mode = "login" | "signup";

export default function App() {
  const [user, setUser] = useState<Profile | null>(null);
  const [booting, setBooting] = useState(true);
  const [avatarV, setAvatarV] = useState(0);

  // Auto-login if a valid token is stored
  useEffect(() => {
    if (!tokenStore.get()) {
      setBooting(false);
      return;
    }
    api.me().then(setUser).catch(() => tokenStore.clear()).finally(() => setBooting(false));
  }, []);

  const logout = () => {
    tokenStore.clear();
    setUser(null);
  };
  const refreshUser = () => api.me().then(setUser);

  if (booting) return null;

  return (
    <MotionConfig reducedMotion="user">
      <Ripples />
      {!user ? (
        <Routes>
          <Route path="/login" element={<SplitLayout><AuthForm mode="login" onAuth={setUser} /></SplitLayout>} />
          <Route path="/signup" element={<SplitLayout><AuthForm mode="signup" onAuth={setUser} /></SplitLayout>} />
          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      ) : !user.onboarding_done ? (
        <Routes>
          <Route path="/onboarding" element={<SplitLayout><Onboarding onDone={refreshUser} /></SplitLayout>} />
          <Route path="*" element={<Navigate to="/onboarding" replace />} />
        </Routes>
      ) : (
        <Routes>
          <Route element={<Shell />}>
            <Route path="/" element={<Home user={user} onLogout={logout} avatarV={avatarV} />} />
            <Route path="/profile" element={<ProfilePage avatarVersion={avatarV} onAvatarChange={() => setAvatarV((v) => v + 1)} onUserChange={refreshUser} />} />
            <Route path="/diet" element={<DietPlanPage />} />
            <Route path="/progress" element={<ProgressPage />} />
            <Route path="/assistant" element={<AssistantPage />} />
            <Route path="/trainer" element={<TrainerPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      )}
    </MotionConfig>
  );
}

// logged-in pages share this frame (and the conversation with FitBite AI)
function Shell() {
  const { pathname } = useLocation();
  return (
    <div className="home">
      <ScrollProgress />
      <BackgroundLogo />
      <ChatProvider>
        {/* keyed by route: every page change fades + slides in */}
        <motion.div key={pathname} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35, ease: "easeOut" }}>
          <Outlet />
        </motion.div>
        <ChatFab />
      </ChatProvider>
    </div>
  );
}

function SplitLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="layout">
      <Brand />
      <main className="panel">
        <BackgroundLogo variant="dark" />
        <LangSwitch className="lang-corner" />
        <div className="card">{children}</div>
      </main>
    </div>
  );
}

function Brand() {
  const { t } = useT();
  return (
    <section className="brand">
      <svg viewBox="0 0 600 260" preserveAspectRatio="none" aria-hidden="true">
        <motion.path
          d="M0 260 V150 C120 60 300 40 600 120 V260Z"
          fill="#14451f"
          fillOpacity=".1"
          initial={{ y: 80, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          transition={{ duration: 0.9, ease: "easeOut" }}
        />
        <motion.path
          d="M0 260 V200 C160 120 360 110 600 190 V260Z"
          fill="#1f6b2c"
          fillOpacity=".18"
          initial={{ y: 80, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          transition={{ duration: 0.9, delay: 0.15, ease: "easeOut" }}
        />
      </svg>
      <motion.div
        className="brand-float"
        animate={{ y: [0, -10, 0] }}
        transition={{ duration: 6, delay: 1.2, repeat: Infinity, ease: "easeInOut" }}
      >
        <motion.img
          src="/logo.jpeg"
          alt="FitBite"
          initial={{ y: -40, opacity: 0, scale: 0.92 }}
          animate={{ y: 0, opacity: 1, scale: 1 }}
          transition={{ type: "spring", stiffness: 140, damping: 14 }}
        />
      </motion.div>
      <p>{t("Track every meal, hit your goal weight, and eat smarter.")}</p>
    </section>
  );
}

function AuthForm({ mode, onAuth }: { mode: Mode; onAuth: (u: Profile) => void }) {
  const { t } = useT();
  const navigate = useNavigate();
  const [v, setV] = useState({ name: "", email: "", password: "" });
  const [showPw, setShowPw] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const signup = mode === "signup";

  const set = (k: keyof typeof v) => (e: { target: { value: string } }) =>
    setV((s) => ({ ...s, [k]: e.target.value }));

  const validate = (): string => {
    if (signup && v.name.trim().length < 2) return t("Enter your full name.");
    if (!/^\S+@\S+\.\S+$/.test(v.email.trim())) return t("Enter a valid email address.");
    if (!v.password) return t("Enter your password.");
    if (signup && v.password.length < 8) return t("Password must be at least 8 characters.");
    return "";
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const bad = validate();
    if (bad) return setError(bad);
    setError("");
    setBusy(true);
    try {
      const email = v.email.trim();
      const res = signup
        ? await api.signup({
            name: v.name.trim(),
            email,
            password: v.password,
          })
        : await api.login({ email, password: v.password });
      tokenStore.set(res.token);
      onAuth(await api.me());
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("Something went wrong. Try again."));
      setBusy(false);
    }
  };

  const switchTo = (m: Mode) => {
    navigate(m === "signup" ? "/signup" : "/login", { replace: true });
    setError("");
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -16 }}
      transition={{ duration: 0.25 }}
    >
      <div className="tabs" role="tablist">
        {(["login", "signup"] as Mode[]).map((m) => (
          <button key={m} role="tab" aria-selected={mode === m} onClick={() => switchTo(m)}>
            {mode === m && <motion.span layoutId="pill" className="pill" transition={{ type: "spring", stiffness: 400, damping: 32 }} />}
            <span className="tab-label">{m === "login" ? t("Log in") : t("Sign up")}</span>
          </button>
        ))}
      </div>

      <h1>{signup ? t("Create your account") : t("Welcome back")}</h1>
      <p className="sub">
        {signup ? t("Takes a minute. Next, we’ll set up your goals.") : t("Log in to see today’s meals.")}
      </p>

      <form onSubmit={submit} noValidate>
        <Collapse show={signup}>
          <label>
            {t("Full name")}<input value={v.name} onChange={set("name")} autoComplete="name" placeholder={t("Abdelrahman Ahmed")} />
          </label>
        </Collapse>

        <label>
          {t("Email")}<input type="email" value={v.email} onChange={set("email")} autoComplete="email" placeholder="you@example.com" />
        </label>

        <label>
          {t("Password")}<span className="pw">
            <input
              type={showPw ? "text" : "password"}
              value={v.password}
              onChange={set("password")}
              autoComplete={signup ? "new-password" : "current-password"}
              placeholder={t("At least 8 characters")}
            />
            <button type="button" onClick={() => setShowPw((s) => !s)}>
              {showPw ? t("Hide") : t("Show")}
            </button>
          </span>
        </label>
        <AnimatePresence>
          {error && (
            <motion.div
              className="msg error"
              role="alert"
              initial={{ opacity: 0, x: -8 }}
              animate={{ opacity: 1, x: [0, -6, 6, -4, 4, 0] }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.4 }}
            >
              {t(error)}
            </motion.div>
          )}
        </AnimatePresence>

        <motion.button className="go" type="submit" disabled={busy} whileHover={{ y: -2 }} whileTap={{ scale: 0.97 }}>
          {busy ? t("Please wait…") : signup ? t("Create account") : t("Log in")}
        </motion.button>
      </form>
    </motion.div>
  );
}

// Smoothly expands/collapses signup-only fields
function Collapse({ show, children }: { show: boolean; children: React.ReactNode }) {
  return (
    <AnimatePresence initial={false}>
      {show && (
        <motion.div
          className="collapse"
          initial={{ height: 0, opacity: 0 }}
          animate={{ height: "auto", opacity: 1 }}
          exit={{ height: 0, opacity: 0 }}
          transition={{ duration: 0.3 }}
        >
          {children}
        </motion.div>
      )}
    </AnimatePresence>
  );
}
