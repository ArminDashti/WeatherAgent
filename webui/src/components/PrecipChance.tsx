import { Droplets, Snowflake } from "lucide-react";
import { weatherKind } from "../lib/weatherIcon";

/**
 * Chance of precipitation as a percentage. Snow codes get a snowflake,
 * everything else a droplet — the probability itself is for any
 * precipitation (rain, snow, drizzle, storm).
 */
export function PrecipChance({
  pct,
  code,
  className = "",
}: {
  pct: number | null | undefined;
  code?: number | null;
  className?: string;
}) {
  if (pct == null || Number.isNaN(pct)) return null;
  const snow = weatherKind(code) === "snow";
  const Icon = snow ? Snowflake : Droplets;
  return (
    <span
      className={`inline-flex items-center gap-1 tabular-nums ${className}`}
      title={`${Math.round(pct)}% chance of ${snow ? "snow" : "rain"}`}
    >
      <Icon
        size={12}
        aria-hidden
        className={snow ? "text-[var(--wx-snow)]" : "text-[var(--wx-rain)]"}
      />
      {Math.round(pct)}%
    </span>
  );
}
