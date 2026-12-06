"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Layers, Mail, Lock, User, CheckCircle2, ShieldCheck, ArrowLeft } from "lucide-react";
import { api } from "@/lib/api";

type Mode = "login" | "register" | "verify" | "forgot" | "reset";

function OtpInput({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const refs = useRef<(HTMLInputElement | null)[]>([]);
  const digits = Array.from({ length: 6 }, (_, i) => value[i] || "");
  function setAt(i: number, d: string) {
    const arr = digits.slice();
    arr[i] = d;
    onChange(arr.join("").slice(0, 6));
  }
  return (
    <div style={{ display: "flex", gap: 8, justifyContent: "space-between" }}>
      {digits.map((d, i) => (
        <input
          key={i}
          ref={(el) => { refs.current[i] = el; }}
          value={d}
          inputMode="numeric"
          autoComplete={i === 0 ? "one-time-code" : "off"}
          maxLength={1}
          aria-label={`Digit ${i + 1}`}
          onChange={(e) => {
            const v = e.target.value.replace(/\D/g, "");
            if (!v) { setAt(i, ""); return; }
            if (v.length > 1) {
              onChange(v.slice(0, 6));
              refs.current[Math.min(v.length, 6) - 1]?.focus();
              return;
            }
            setAt(i, v);
            refs.current[i + 1]?.focus();
          }}
          onKeyDown={(e) => {
            if (e.key === "Backspace" && !digits[i] && i > 0) refs.current[i - 1]?.focus();
          }}
          onPaste={(e) => {
            const v = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, 6);
            if (v) { e.preventDefault(); onChange(v); refs.current[Math.min(v.length, 6) - 1]?.focus(); }
          }}
          style={{
            width: 46, height: 52, textAlign: "center", fontSize: 22, fontWeight: 700,
            border: "1px solid var(--border-card, #E2E8F0)", borderRadius: 10, outline: "none",
          }}
        />
      ))}
    </div>
  );
}

export default function Login() {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("demo@leadpilot.dev");
  const [password, setPassword] = useState("LeadPilot123!");
  const [confirm, setConfirm] = useState("");
  const [code, setCode] = useState("");
  const [rememberMe, setRememberMe] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);
  const [cooldown, setCooldown] = useState(0);

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [cooldown]);

  function go(next: Mode) {
    setMode(next);
    setError("");
    setNotice("");
    setCode("");
    if (next === "register") { setPassword(""); setConfirm(""); if (email === "demo@leadpilot.dev") setEmail(""); }
    if (next === "forgot" && email === "demo@leadpilot.dev") setEmail("");
  }

  function signedIn(token: string) {
    localStorage.setItem("leadpilot_token", token);
    router.push("/dashboard");
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setNotice("");
    if ((mode === "register" || mode === "reset") && password !== confirm) {
      setError("Passwords don't match.");
      return;
    }
    if ((mode === "verify" || mode === "reset") && code.length !== 6) {
      setError("Enter the 6-digit code from your email.");
      return;
    }
    setLoading(true);
    try {
      if (mode === "login") {
        const res = await api<{ access_token: string }>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
        signedIn(res.access_token);
      } else if (mode === "register") {
        const res = await api<{ message: string }>("/auth/register/start", { method: "POST", body: JSON.stringify({ name, email, password }) });
        setMode("verify");
        setCode("");
        setNotice(res.message);
        setCooldown(60);
      } else if (mode === "verify") {
        const res = await api<{ access_token: string }>("/auth/register/verify", { method: "POST", body: JSON.stringify({ email, code }) });
        signedIn(res.access_token);
      } else if (mode === "forgot") {
        const res = await api<{ message: string }>("/auth/password/forgot", { method: "POST", body: JSON.stringify({ email }) });
        setMode("reset");
        setCode("");
        setPassword("");
        setConfirm("");
        setNotice(res.message);
        setCooldown(60);
      } else if (mode === "reset") {
        const res = await api<{ access_token: string }>("/auth/password/reset", { method: "POST", body: JSON.stringify({ email, code, new_password: password }) });
        signedIn(res.access_token);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  }

  async function resend() {
    if (cooldown > 0) return;
    setError("");
    setNotice("");
    try {
      const path = mode === "verify" ? "/auth/register/resend" : "/auth/password/forgot";
      const res = await api<{ message: string }>(path, { method: "POST", body: JSON.stringify({ email }) });
      setNotice(res.message);
      setCooldown(60);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't resend the code");
    }
  }

  const fillDemo = () => {
    go("login");
    setEmail("demo@leadpilot.dev");
    setPassword("LeadPilot123!");
  };

  const titles: Record<Mode, [string, string]> = {
    login: ["Sign in to your account", "Access your leads, AI insights, and outreach tools."],
    register: ["Create your SDR account", "Enter your details — we'll email you a code to verify your address."],
    verify: ["Verify your email", `Enter the 6-digit code we sent to ${email}.`],
    forgot: ["Reset your password", "Enter your account email and we'll send you a reset code."],
    reset: ["Choose a new password", `Enter the code sent to ${email} and your new password.`],
  };
  const buttonText: Record<Mode, [string, string]> = {
    login: ["Sign in", "Signing in…"],
    register: ["Send verification code", "Sending code…"],
    verify: ["Verify & create account", "Verifying…"],
    forgot: ["Send reset code", "Sending code…"],
    reset: ["Reset password & sign in", "Saving…"],
  };

  const linkStyle: React.CSSProperties = { background: "none", border: "none", color: "var(--primary)", fontSize: "12.5px", fontWeight: 600, cursor: "pointer", padding: 0 };

  return (
    <main className="login-container">
      {/* Left Form Section */}
      <section className="login-pane-left">
        <div>
          <div className="login-brand-tag">
            <div className="login-brand-icon">
              <Layers size={18} strokeWidth={2.5} />
            </div>
            <span className="login-brand-title">LeadPilot</span>
            <span className="login-brand-badge">AI SDR Platform</span>
          </div>

          {(mode === "verify" || mode === "forgot" || mode === "reset") && (
            <button type="button" style={{ ...linkStyle, display: "inline-flex", alignItems: "center", gap: 4, marginBottom: 10 }}
              onClick={() => go(mode === "verify" ? "register" : "login")}>
              <ArrowLeft size={14} /> Back
            </button>
          )}

          <h1 className="login-title">{titles[mode][0]}</h1>
          <p className="login-subtitle">{titles[mode][1]}</p>

          <form onSubmit={submit}>
            {error && <div className="error">{error}</div>}
            {notice && (
              <div style={{ padding: "10px 14px", borderRadius: 10, background: "#ECFDF5", border: "1px solid #A7F3D0", color: "#047857", fontSize: 13, marginBottom: 14, display: "flex", gap: 8, alignItems: "center" }}>
                <ShieldCheck size={16} /> {notice}
              </div>
            )}

            {mode === "register" && (
              <div className="login-form-group">
                <label>Full Name</label>
                <div className="login-input-wrap">
                  <User size={16} className="login-input-icon" />
                  <input required type="text" value={name} onChange={(e) => setName(e.target.value)} placeholder="Alex Morgan" className="login-input" />
                </div>
              </div>
            )}

            {(mode === "login" || mode === "register" || mode === "forgot") && (
              <div className="login-form-group">
                <label>Work Email</label>
                <div className="login-input-wrap">
                  <Mail size={16} className="login-input-icon" />
                  <input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" className="login-input" />
                </div>
              </div>
            )}

            {(mode === "verify" || mode === "reset") && (
              <div className="login-form-group">
                <label>Verification code</label>
                <OtpInput value={code} onChange={setCode} />
                <div style={{ marginTop: 8, fontSize: 12.5, color: "#64748B" }}>
                  Didn&apos;t get it? Check spam, or{" "}
                  <button type="button" style={{ ...linkStyle, opacity: cooldown > 0 ? 0.5 : 1 }} disabled={cooldown > 0} onClick={resend}>
                    {cooldown > 0 ? `resend in ${cooldown}s` : "resend code"}
                  </button>
                </div>
              </div>
            )}

            {(mode === "login" || mode === "register" || mode === "reset") && (
              <div className="login-form-group">
                <label>{mode === "reset" ? "New Password" : "Password"}</label>
                <div className="login-input-wrap">
                  <Lock size={16} className="login-input-icon" />
                  <input required minLength={8} type="password" value={password} onChange={(e) => setPassword(e.target.value)}
                    placeholder={mode === "login" ? "Enter your password" : "Minimum 8 characters"} className="login-input"
                    autoComplete={mode === "login" ? "current-password" : "new-password"} />
                </div>
              </div>
            )}

            {(mode === "register" || mode === "reset") && (
              <div className="login-form-group">
                <label>Confirm Password</label>
                <div className="login-input-wrap">
                  <Lock size={16} className="login-input-icon" />
                  <input required minLength={8} type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} placeholder="Re-enter password" className="login-input" autoComplete="new-password" />
                </div>
              </div>
            )}

            {mode === "login" && (
              <div className="login-options-row">
                <label className="login-remember">
                  <input type="checkbox" checked={rememberMe} onChange={(e) => setRememberMe(e.target.checked)} />
                  Remember me
                </label>
                <div style={{ display: "flex", gap: 14 }}>
                  <button type="button" onClick={() => go("forgot")} style={linkStyle}>Forgot password?</button>
                  <button type="button" onClick={fillDemo} style={linkStyle}>Demo login</button>
                </div>
              </div>
            )}

            <button className="btn" style={{ width: "100%", height: "42px", fontSize: "14px", marginTop: mode === "login" ? 0 : 16 }} disabled={loading} type="submit">
              {loading ? buttonText[mode][1] : buttonText[mode][0]}
            </button>

            {(mode === "login" || mode === "register") && (
              <>
                <div className="divider-row">
                  <span>OR</span>
                </div>

                <button
                  type="button"
                  className="google-btn"
                  onClick={() => alert("Google SSO is available in enterprise editions.")}
                >
              <svg width="18" height="18" viewBox="0 0 24 24">
                <path
                  fill="#4285F4"
                  d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17z"
                />
                <path
                  fill="#34A853"
                  d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.1-6.72-4.93H1.26v3.15C3.25 21.36 7.33 24 12 24z"
                />
                <path
                  fill="#FBBC05"
                  d="M5.28 14.27c-.25-.72-.38-1.49-.38-2.27s.13-1.55.38-2.27V6.58H1.26C.46 8.16 0 9.94 0 12s.46 3.84 1.26 5.42l4.02-3.15z"
                />
                <path
                  fill="#EA4335"
                  d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.33 0 3.25 2.64 1.26 6.58l4.02 3.15c.95-2.83 3.6-4.98 6.72-4.98z"
                />
              </svg>
              Continue with Google
            </button>
              </>
            )}
          </form>

          <div className="login-footer-hint">
            {mode === "login" ? (
              <>
                Don&apos;t have an account?{" "}
                <a href="#" onClick={(e) => { e.preventDefault(); go("register"); }} style={{ fontWeight: 600, color: "var(--primary)" }}>
                  Create one
                </a>
              </>
            ) : (
              <>
                Already have an account?{" "}
                <a href="#" onClick={(e) => { e.preventDefault(); go("login"); }} style={{ fontWeight: 600, color: "var(--primary)" }}>
                  Sign in
                </a>
              </>
            )}
          </div>
        </div>
      </section>

      {/* Right Hero Section with Building Background */}
      <section className="login-pane-right">
        <div />

        <div className="login-hero-content">
          <h2 className="login-hero-title">Turn leads into opportunities</h2>
          <p className="login-hero-desc">
            Use OpenAI to qualify ICP fit and Google Gemini to generate high-converting personalized outreach at scale.
          </p>

          <div
            style={{
              width: "36px",
              height: "2px",
              background: "rgba(255, 255, 255, 0.25)",
              margin: "24px 0",
              borderRadius: "2px",
            }}
          />

          <div className="login-features-list">
            <div className="login-feature-item">
              <div className="login-feature-check">
                <CheckCircle2 size={16} />
              </div>
              <span>OpenAI-powered Lead Scoring</span>
            </div>
            <div className="login-feature-item">
              <div className="login-feature-check">
                <CheckCircle2 size={16} />
              </div>
              <span>Gemini Personalized Email Drafts</span>
            </div>
            <div className="login-feature-item">
              <div className="login-feature-check">
                <CheckCircle2 size={16} />
              </div>
              <span>PostgreSQL Enterprise Data Storage</span>
            </div>
          </div>
        </div>

        <div className="login-quote-text">
          “Good conversations create great businesses.”
        </div>
      </section>
    </main>
  );
}
