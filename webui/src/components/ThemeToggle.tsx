import { Monitor, Moon, Sun, type LucideIcon } from "lucide-react";
import clsx from "clsx";
import { useTheme, type ThemePreference } from "../lib/theme";

const OPTIONS: { value: ThemePreference; label: string; icon: LucideIcon }[] = [
  { value: "system", label: "System", icon: Monitor },
  { value: "dark", label: "Dark+", icon: Moon },
  { value: "light", label: "Light", icon: Sun },
];

export function ThemeToggle({ collapsed }: { collapsed: boolean }) {
  const { preference, setTheme } = useTheme();

  return (
    <div className="border-t border-[var(--border)] p-2">
      <div
        className={clsx(
          "text-[11px] font-medium tracking-wide text-[var(--fg-muted)] uppercase",
          collapsed ? "sr-only" : "px-1 pb-1.5",
        )}
      >
        Theme
      </div>
      <div
        role="group"
        aria-label="Theme"
        className={clsx(
          "gap-1 rounded-lg border border-[var(--border)] bg-[var(--bg)] p-1",
          collapsed ? "flex flex-col" : "flex",
        )}
      >
        {OPTIONS.map(({ value, label, icon: Icon }) => {
          const active = preference === value;
          return (
            <button
              key={value}
              type="button"
              aria-pressed={active}
              aria-label={`${label} theme`}
              title={collapsed ? `${label} theme` : undefined}
              onClick={() => setTheme(value)}
              className={clsx(
                "inline-flex h-9 items-center justify-center gap-1.5 rounded-md text-xs font-medium whitespace-nowrap transition-colors duration-150",
                collapsed ? "w-full px-2" : "flex-1 px-1.5",
                active
                  ? "bg-[var(--bg-selected)] text-[var(--fg)]"
                  : "text-[var(--fg-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--fg)]",
              )}
            >
              <Icon size={14} aria-hidden className="shrink-0" />
              {!collapsed && <span>{label}</span>}
            </button>
          );
        })}
      </div>
    </div>
  );
}
