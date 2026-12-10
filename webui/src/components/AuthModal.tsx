import { useEffect, useState, type FormEvent, type MouseEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Loader2, UserRound, X } from "lucide-react";
import { toast } from "sonner";
import { api } from "../lib/api";

const inputClass =
  "h-11 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 text-sm text-[var(--fg)] placeholder:text-[var(--fg-muted)]";
const buttonClass =
  "inline-flex h-11 items-center justify-center gap-2 rounded-lg bg-[var(--wx-partly)] px-4 text-sm font-medium text-white hover:opacity-90 disabled:opacity-60";

type AuthMode = "login" | "register";

/**
 * Sign-in / sign-up dialog. Rendered (by App) as a modal route over the
 * background page while the URL is /account; signed-in users are sent on
 * to /my-account. Closing (Esc, backdrop, or the X button) calls onClose.
 */
export function AuthModal({ onClose, initialMode = "login" }: { onClose: () => void; initialMode?: AuthMode }) {
  const navigate = useNavigate();
  const [status, setStatus] = useState<"loading" | "guest">("loading");
  const [mode, setMode] = useState<AuthMode>(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    api
      .me()
      .then((res) => {
        if (!alive) return;
        if (res.account.kind === "user") {
          navigate("/my-account", { replace: true });
        } else {
          setStatus("guest");
        }
      })
      .catch(() => {
        // API unreachable: still show the form; submitting surfaces the error.
        if (alive) setStatus("guest");
      });
    return () => {
      alive = false;
    };
  }, [navigate]);

  // Close on Escape and lock body scroll while the dialog is open.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    document.addEventListener("keydown", onKey);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = previousOverflow;
    };
  }, [onClose]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      if (mode === "register") {
        await api.register({ email, password, display_name: displayName.trim() || undefined });
        toast.success("Account created");
      } else {
        await api.login({ email, password });
        toast.success("Signed in");
      }
      setPassword("");
      navigate("/my-account");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  function onBackdropMouseDown(e: MouseEvent) {
    if (e.target === e.currentTarget) onClose();
  }

  return (
    <div
      // z above Leaflet's panes/controls (up to 1000) so the map can't paint over the dialog.
      className="fixed inset-0 z-[1100] flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm"
      onMouseDown={onBackdropMouseDown}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="auth-modal-title"
        className="relative max-h-[calc(100dvh-2rem)] w-full max-w-md overflow-y-auto rounded-xl border border-[var(--border)] bg-[var(--bg-chrome)] p-5 shadow-2xl"
      >
        <button
          type="button"
          onClick={onClose}
          aria-label="Close sign-in"
          className="absolute right-3 top-3 inline-flex h-9 w-9 items-center justify-center rounded-lg text-[var(--fg-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--fg)]"
        >
          <X size={18} aria-hidden />
        </button>

        <header className="mb-5 pr-10">
          <h2 id="auth-modal-title" className="flex items-center gap-2 text-xl font-semibold tracking-tight">
            <UserRound size={20} aria-hidden className="text-[var(--wx-partly)]" />
            {mode === "register" ? "Create account" : "Sign in"}
          </h2>
          <p className="mt-1 text-sm text-[var(--fg-muted)]">
            Optional — everything works without an account. Sign in or create one to keep your usage and API keys
            across devices.
          </p>
        </header>

        {status === "loading" ? (
          <p className="flex items-center gap-2 text-[var(--fg-muted)]">
            <Loader2 size={16} className="animate-spin" aria-hidden />
            Loading…
          </p>
        ) : (
          <>
            <div className="flex gap-2" role="tablist" aria-label="Account forms">
              {(["login", "register"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  role="tab"
                  aria-selected={mode === m}
                  onClick={() => setMode(m)}
                  className={`inline-flex h-9 items-center rounded-lg px-3 text-sm ${
                    mode === m
                      ? "bg-[var(--bg-selected)] text-[var(--fg)]"
                      : "text-[var(--fg-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--fg)]"
                  }`}
                >
                  {m === "register" ? "Sign up" : "Sign in"}
                </button>
              ))}
            </div>
            <form onSubmit={onSubmit} className="mt-3 flex flex-col gap-2">
              {mode === "register" ? (
                <input
                  className={inputClass}
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  placeholder="Display name (optional)"
                  autoComplete="name"
                  autoFocus
                />
              ) : null}
              <input
                className={inputClass}
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Email"
                autoComplete="email"
                autoFocus={mode === "login"}
              />
              <input
                className={inputClass}
                type="password"
                required
                minLength={mode === "register" ? 8 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === "register" ? "Password (8+ characters)" : "Password"}
                autoComplete={mode === "register" ? "new-password" : "current-password"}
              />
              <button type="submit" disabled={busy} className={buttonClass}>
                {busy ? <Loader2 size={16} className="animate-spin" aria-hidden /> : null}
                {mode === "register" ? "Create account" : "Sign in"}
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
