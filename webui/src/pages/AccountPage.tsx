import { useEffect, useState, type FormEvent } from "react";
import { Loader2, LogOut, UserRound } from "lucide-react";
import { toast } from "sonner";
import { api, type AccountResponse } from "../lib/api";

const inputClass =
  "h-11 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 text-sm text-[var(--fg)] placeholder:text-[var(--fg-muted)]";
const buttonClass =
  "inline-flex h-11 items-center justify-center gap-2 rounded-lg bg-[var(--wx-partly)] px-4 text-sm font-medium text-white hover:opacity-90 disabled:opacity-60";

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-chrome)] p-4">
      <div className="text-2xl font-semibold tabular-nums">{value.toLocaleString()}</div>
      <div className="mt-1 text-xs text-[var(--fg-muted)]">{label}</div>
    </div>
  );
}

export function AccountPage() {
  const [data, setData] = useState<AccountResponse | null>(null);
  const [mode, setMode] = useState<"register" | "login">("register");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    try {
      setData(await api.usage());
    } catch (e) {
      toast.error("Failed to load your account");
      console.error(e);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const res =
        mode === "register"
          ? await api.register({
              email,
              password,
              display_name: displayName.trim() || undefined,
            })
          : await api.login({ email, password });
      setData(res);
      setPassword("");
      toast.success(mode === "register" ? "Account created" : "Signed in");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  async function onLogout() {
    await api.logout();
    setPassword("");
    toast.success("Signed out — you're browsing as a guest again");
    void load();
  }

  if (!data) {
    return (
      <div className="w-full p-4 sm:p-6">
        <p className="flex items-center gap-2 text-[var(--fg-muted)]">
          <Loader2 size={16} className="animate-spin" aria-hidden />
          Loading your account…
        </p>
      </div>
    );
  }

  const { account, usage } = data;
  const isGuest = account.kind === "guest";

  return (
    <div className="w-full max-w-3xl p-4 sm:p-6">
      <header className="mb-6">
        <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight">
          <UserRound size={22} aria-hidden className="text-[var(--wx-partly)]" />
          Account &amp; usage
        </h1>
        <p className="mt-1 text-sm text-[var(--fg-muted)]">
          {isGuest
            ? "You're using WeatherAgent without signing in. A guest account was created automatically in this browser so your usage is accounted for."
            : "Your usage history follows this account across devices."}
        </p>
      </header>

      <section className="mb-6 rounded-lg border border-[var(--border)] bg-[var(--bg-chrome)] p-4 sm:p-5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-base font-semibold">
            {account.display_name || (isGuest ? "Guest" : account.email)}
          </span>
          <span className="rounded-full border border-[var(--border)] px-2 py-0.5 text-xs text-[var(--fg-muted)]">
            {isGuest ? "Guest — no sign-in needed" : account.is_admin ? "Admin" : "Registered"}
          </span>
        </div>
        <p className="mt-2 text-sm text-[var(--fg-muted)]">
          {isGuest
            ? "Everything keeps working as-is. Create an account only if you want to keep this history and sign in anywhere."
            : account.email}
          {" · "}
          Member since {new Date(account.created_at).toLocaleDateString()}
        </p>

        {isGuest ? (
          <>
            <div className="mt-4 flex gap-2" role="tablist" aria-label="Account forms">
              {(["register", "login"] as const).map((m) => (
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
                  {m === "register" ? "Create account" : "Sign in"}
                </button>
              ))}
            </div>
            <form onSubmit={onSubmit} className="mt-3 flex max-w-md flex-col gap-2">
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
                {mode === "register"
                  ? "Create account — keep my usage history"
                  : "Sign in"}
              </button>
            </form>
          </>
        ) : (
          <button
            type="button"
            onClick={() => void onLogout()}
            className="mt-4 inline-flex h-10 items-center gap-2 rounded-lg border border-[var(--border)] px-3 text-sm hover:bg-[var(--bg-hover)]"
          >
            <LogOut size={16} aria-hidden />
            Sign out
          </button>
        )}
      </section>

      <section aria-label="Your usage" className="mb-6">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <Stat label="Total requests" value={usage.total_requests} />
          <Stat label="Total units" value={usage.total_units} />
          <Stat label="Today" value={usage.today_requests} />
          <Stat label="Last 7 days" value={usage.last_7d_requests} />
        </div>
        <p className="mt-2 text-xs text-[var(--fg-muted)]">
          Units weight live provider calls (location lookups and syncs) above cached reads.
        </p>
      </section>

      {usage.by_endpoint.length > 0 ? (
        <section className="mb-6 overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--bg-chrome)]">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-[var(--border)] text-left text-[var(--fg-muted)]">
                <th className="px-4 py-3 font-medium">Endpoint</th>
                <th className="px-4 py-3 text-right font-medium">Requests</th>
                <th className="px-4 py-3 text-right font-medium">Units</th>
              </tr>
            </thead>
            <tbody>
              {usage.by_endpoint.map((row) => (
                <tr key={row.endpoint} className="border-b border-[var(--border)] last:border-0 hover:bg-[var(--bg-hover)]">
                  <td className="px-4 py-2.5 font-mono text-xs">{row.endpoint}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums">{row.requests.toLocaleString()}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums">{row.units.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}

      {usage.recent.length > 0 ? (
        <section className="rounded-lg border border-[var(--border)] bg-[var(--bg-chrome)] p-4 sm:p-5">
          <h2 className="mb-3 text-sm font-semibold">Recent activity</h2>
          <ul className="flex flex-col gap-1.5 text-sm">
            {usage.recent.map((event, i) => (
              <li key={`${event.created_at}-${i}`} className="flex flex-wrap items-baseline gap-x-2">
                <span className="font-mono text-xs text-[var(--fg-muted)]">
                  {new Date(event.created_at).toLocaleString()}
                </span>
                <span className="font-mono text-xs">
                  {event.method} {event.endpoint}
                </span>
                <span className="text-xs text-[var(--fg-muted)]">
                  {event.status_code} · {event.cost_units}u
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
