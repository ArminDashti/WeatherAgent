import type { LucideIcon } from "lucide-react";
import {
  Cloud,
  CloudDrizzle,
  CloudFog,
  CloudLightning,
  CloudMoon,
  CloudRain,
  CloudSnow,
  CloudSun,
  Moon,
  Sun,
} from "lucide-react";

export type WeatherGlyph = {
  Icon: LucideIcon;
  /** CSS class that paints the Lucide stroke */
  className: string;
};

export type WeatherKind =
  | "clear-day"
  | "clear-night"
  | "partly-day"
  | "partly-night"
  | "cloudy"
  | "fog"
  | "drizzle"
  | "rain"
  | "snow"
  | "storm";

/** Coarse condition family for the weather-driven header animation (WeatherBackdrop). Mirrors `weatherGlyph`'s code ranges. */
export function weatherKind(code: number | null | undefined, isDay?: boolean | null): WeatherKind {
  const night = isDay === false;
  if (code == null) return "cloudy";
  if (code === 0 || code === 1) return night ? "clear-night" : "clear-day";
  if (code === 2) return night ? "partly-night" : "partly-day";
  if (code === 45 || code === 48) return "fog";
  if (code >= 51 && code <= 57) return "drizzle";
  if ((code >= 61 && code <= 67) || (code >= 80 && code <= 82)) return "rain";
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return "snow";
  if (code >= 95 && code <= 99) return "storm";
  return "cloudy";
}

/**
 * Map Open-Meteo / WMO weather_code to a colored Lucide glyph.
 * At night (`isDay === false`) clear skies get a half-moon and partly
 * cloudy skies a cloud-moon, like other weather apps; every other
 * condition keeps its icon. Omit `isDay` for daytime summaries (daily).
 */
export function weatherGlyph(
  code: number | null | undefined,
  isDay?: boolean | null,
): WeatherGlyph {
  const night = isDay === false;
  if (code == null) return { Icon: Cloud, className: "text-[var(--wx-cloud)]" };
  if (code === 0 || code === 1) {
    return night
      ? { Icon: Moon, className: "text-[var(--wx-moon)]" }
      : { Icon: Sun, className: "text-[var(--wx-sun)]" };
  }
  if (code === 2) {
    return night
      ? { Icon: CloudMoon, className: "text-[var(--wx-moon)]" }
      : { Icon: CloudSun, className: "text-[var(--wx-partly)]" };
  }
  if (code === 3) return { Icon: Cloud, className: "text-[var(--wx-cloud)]" };
  if (code === 45 || code === 48) return { Icon: CloudFog, className: "text-[var(--wx-fog)]" };
  if (code >= 51 && code <= 57) return { Icon: CloudDrizzle, className: "text-[var(--wx-rain)]" };
  if ((code >= 61 && code <= 67) || (code >= 80 && code <= 82)) {
    return { Icon: CloudRain, className: "text-[var(--wx-rain)]" };
  }
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) {
    return { Icon: CloudSnow, className: "text-[var(--wx-snow)]" };
  }
  if (code >= 95 && code <= 99) return { Icon: CloudLightning, className: "text-[var(--wx-storm)]" };
  return { Icon: Cloud, className: "text-[var(--wx-cloud)]" };
}
