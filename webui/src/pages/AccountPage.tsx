import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Loader2, LogOut, UserRound } from "lucide-react";
import { toast } from "sonner";
import { api, type Account } from "../lib/api";

const inputClass =
  "h-11 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 text-sm text-[var(--fg)] placeholder:text-[var(--fg-muted)]";
const buttonClass =
  "inline-flex h-11 items-center justify-center gap-2 rounded-lg bg-[var(--wx-partly)] px-4 text-sm font-medium text-white hover:opacity-90 disabled:opacity-60";

/** Sign-in / sign-up only. Profile, usage and API keys live on /my-account. */
export function AccountPage() {
  const navigate = useNavigate();
  const [account, setAccount] = useState<Account | null>(null);
  const [mode, setMode] = useState<"register" | "login">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .me()
      .then((res) => setAccount(res.account))
      .catch((e) => {
        toast.error("Failed to load your account");
        console.error(e);
      });
  }, []);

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

  async function onLogout() {
    await api.logout();
    setPassword("");
    setAccount((a) => (a ? { ...a, kind: "guest" } : a));
    toast.success("Signed out — you're browsing as a guest again");
    // Reload so the server mints a fresh guest account for the auth forms.
    const res = await api.me().catch(() => null);
    if (res) setAccount(res.account);
  }

  if (!account) {
    return (
      <div className="w-full p-4 sm:p-6">
        <p className="flex items-center gap-2 text-[var(--fg-muted)]">
          <Loader2 size={16} className="animate-spin" aria-hidden />
          Loading…
        </p>
      </div>
    );
  }

  const isGuest = account.kind === "guest";

  return (
    <div className="w-full max-w-md p-4 sm:p-6">
      <header className="mb-6">
        <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight">
          <UserRound size={22} aria-hidden className="text-[var(--wx-partly)]" />
          {isGuest ? "Sign in" : "Your account"}
        </h1>
        <p className="mt-1 text-sm text-[var(--fg-muted)]">
          {isGuest
            ? "Optional — everything works without an account. Sign in or create one to keep your usage and API keys across devices."
            : "You're signed in."}
        </p>
      </header>

      {isGuest ? (
        <section className="rounded-lg border border-[var(--border)] bg-[var(--bg-chrome)] p-4 sm:p-5">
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
        </section>
      ) : (
        <section className="rounded-lg border border-[var(--border)] bg-[var(--bg-chrome)] p-4 sm:p-5">
          <p className="text-base font-semibold">{account.display_name || account.email}</p>
          <p className="mt-1 text-sm text-[var(--fg-muted)]">{account.email}</p>
          <div className="mt-4 flex flex-wrap gap-2">
            <Link
              to="/my-account"
              className={buttonClass + " h-10"}
            >
              My account
              <ArrowRight size={16} aria-hidden />
            </Link>
            <button
              type="button"
              onClick={() => void onLogout()}
              className="inline-flex h-10 items-center gap-2 rounded-lg border border-[var(--border)] px-3 text-sm hover:bg-[var(--bg-hover)]"
            >
              <LogOut size={16} aria-hidden />
              Sign out
            </button>
          </div>
        </section>
      )}
    </div>
  );
}
