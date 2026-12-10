import type { CSSProperties } from "react";
import { weatherKind } from "../lib/weatherIcon";

/** Deterministic 0..1 scatter so particles don't reshuffle on the 15-min polls. */
function scatter(seed: number): number {
  const x = Math.sin(seed * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
}

function particleStyle(i: number, salt: number, minDur: number, maxDur: number): CSSProperties {
  return {
    left: `${(scatter(i * 3 + salt) * 100).toFixed(2)}%`,
    animationDelay: `${(-scatter(i * 7 + salt) * maxDur).toFixed(2)}s`,
    animationDuration: `${(minDur + scatter(i * 11 + salt) * (maxDur - minDur)).toFixed(2)}s`,
    "--wx-sway": `${(scatter(i * 13 + salt) * 64 - 32).toFixed(1)}px`,
    "--wx-size": `${(2 + scatter(i * 17 + salt) * 2.5).toFixed(1)}px`,
    "--wx-top": `${(scatter(i * 19 + salt) * 65).toFixed(1)}%`,
  } as CSSProperties;
}

/**
 * Ambient weather animation for the city header, keyed by the current
 * condition (see `weatherKind`). Pure CSS in index.css (`.wx-*`); purely
 * decorative, so it's hidden from assistive tech and ignores pointer input.
 */
export function WeatherBackdrop({
  code,
  isDay,
}: {
  code?: number | null;
  isDay?: boolean | null;
}) {
  const kind = weatherKind(code, isDay);
  const night = kind === "clear-night" || kind === "partly-night";
  const rainy = kind === "rain" || kind === "drizzle" || kind === "storm";
  const rainCount = kind === "storm" ? 46 : kind === "rain" ? 40 : 24;
  const [rainMin, rainMax] = kind === "drizzle" ? [0.9, 1.4] : kind === "storm" ? [0.35, 0.55] : [0.45, 0.7];

  return (
    <div className="wx-backdrop" data-kind={kind} aria-hidden="true">
      {kind === "clear-day" || kind === "partly-day" || night ? <span className="wx-glow" /> : null}
      {kind === "clear-day" || kind === "partly-day" ? <span className="wx-rays" /> : null}

      {kind === "partly-day" || night || kind === "cloudy" || kind === "storm" ? (
        <>
          <span className="wx-cloud wx-cloud-a" />
          <span className="wx-cloud wx-cloud-b" />
          {kind !== "storm" ? <span className="wx-cloud wx-cloud-c" /> : null}
        </>
      ) : null}

      {kind === "fog" ? (
        <>
          <span className="wx-fog-band wx-fog-a" />
          <span className="wx-fog-band wx-fog-b" />
          <span className="wx-fog-band wx-fog-c" />
        </>
      ) : null}

      {night ? (
        <>
          <span className="wx-shooting-star" />
          {Array.from({ length: 40 }, (_, i) => (
            <span key={i} className="wx-star" style={particleStyle(i, 41, 1.6, 3.4)} />
          ))}
        </>
      ) : null}

      {rainy
        ? Array.from({ length: rainCount }, (_, i) => (
            <span key={i} className="wx-drop" style={particleStyle(i, 7, rainMin, rainMax)} />
          ))
        : null}

      {kind === "rain" || kind === "storm"
        ? Array.from({ length: 6 }, (_, i) => (
            <span key={i} className="wx-gust" style={particleStyle(i, 53, 2.2, 3.6)} />
          ))
        : null}

      {kind === "snow"
        ? Array.from({ length: 36 }, (_, i) => (
            <span key={i} className="wx-flake" style={particleStyle(i, 23, 4.5, 8)} />
          ))
        : null}

      {kind === "storm" ? <span className="wx-flash" /> : null}
    </div>
  );
}
