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
 * Animated weather scene for the city header: sky effects keyed by the
 * current condition (see `weatherKind`) plus day/night variants of
 * pollution, rain, snow, fog, wind, rain+snow mix, and freeze — with
 * trees and drifting leaves along a frosty ground edge. Pure CSS in index.css
 * (`.wx-*`), driven by data-* attributes on the root; decorative only.
 */
export function WeatherBackdrop({
  code,
  isDay,
  tempC,
  windKmh,
  aqi,
  visibilityKm,
}: {
  code?: number | null;
  isDay?: boolean | null;
  /** Current temperature °C — drives freeze / rain+snow-mix detection. */
  tempC?: number | null;
  /** Current wind km/h — >= 25 counts as windy. */
  windKmh?: number | null;
  /** European AQI — > 80 (Very poor+) counts as polluted. */
  aqi?: number | null;
  visibilityKm?: number | null;
}) {
  const kind = weatherKind(code, isDay);
  // Sky is day or night for every condition (rain at night is still night);
  // stars/moon only belong to clear-ish kinds. Missing isDay defaults to day.
  const night = isDay === false;
  const starry = kind === "clear-night" || kind === "partly-night";
  const rainyBase = kind === "rain" || kind === "drizzle" || kind === "storm";
  const snowBase = kind === "snow";
  // Freezing drizzle/rain codes (56/57/66/67) or any sub-zero temperature.
  const freeze =
    code === 56 || code === 57 || code === 66 || code === 67 || (tempC != null && tempC <= 0);
  // Rain falling at near-zero temperatures mixes with snow.
  const mix = (rainyBase || snowBase) && tempC != null && tempC >= -1.5 && tempC <= 2;
  const precip = mix ? "mix" : rainyBase ? "rain" : snowBase ? "snow" : "none";
  const windy = windKmh != null && windKmh >= 25;
  const pollution = aqi != null && aqi > 80;
  const foggy = kind === "fog" || (visibilityKm != null && visibilityKm <= 3);

  const rainCount =
    precip === "mix" ? 22 : kind === "storm" ? 46 : kind === "rain" ? 40 : kind === "drizzle" ? 24 : 0;
  const [rainMin, rainMax] =
    kind === "drizzle" && precip === "rain" ? [0.9, 1.4] : kind === "storm" ? [0.35, 0.55] : [0.45, 0.7];
  const flakeCount = precip === "mix" ? 20 : precip === "snow" ? 36 : 0;
  const leafCount = freeze ? 0 : windy ? 14 : precip === "rain" ? 6 : precip === "snow" ? 4 : precip === "mix" ? 5 : 8;
  const [leafMin, leafMax] = windy ? [1.6, 2.6] : [7, 12];

  return (
    <div
      className="wx-backdrop"
      data-kind={kind}
      data-night={night}
      data-precip={precip}
      data-wind={windy}
      data-pollution={pollution}
      data-freeze={freeze}
      data-foggy={foggy}
      aria-hidden="true"
    >
      {kind === "clear-day" || kind === "partly-day" || starry ? <span className="wx-glow" /> : null}
      {kind === "clear-day" || kind === "partly-day" ? <span className="wx-rays" /> : null}
      {(kind === "clear-day" || kind === "partly-day") && !pollution ? <span className="wx-sun-orb" /> : null}
      {pollution && !night ? <span className="wx-sun-disc" /> : null}
      {starry ? <span className="wx-moon-disc" /> : null}

      {kind === "partly-day" ||
      starry ||
      kind === "cloudy" ||
      kind === "storm" ||
      kind === "rain" ||
      kind === "drizzle" ? (
        <>
          <span className="wx-cloud wx-cloud-a" />
          <span className="wx-cloud wx-cloud-b" />
          {kind !== "storm" ? <span className="wx-cloud wx-cloud-c" /> : null}
        </>
      ) : null}

      {pollution ? <span className="wx-smog" /> : null}

      {foggy ? (
        <>
          <span className="wx-fog-band wx-fog-a" />
          <span className="wx-fog-band wx-fog-b" />
          <span className="wx-fog-band wx-fog-c" />
        </>
      ) : null}

      {starry ? (
        <>
          <span className="wx-shooting-star" />
          {Array.from({ length: 40 }, (_, i) => (
            <span key={i} className="wx-star" style={particleStyle(i, 41, 1.6, 3.4)} />
          ))}
        </>
      ) : null}

      {rainCount > 0
        ? Array.from({ length: rainCount }, (_, i) => (
            <span key={i} className="wx-drop" style={particleStyle(i, 7, rainMin, rainMax)} />
          ))
        : null}

      {windy || kind === "rain" || kind === "storm"
        ? Array.from({ length: windy ? 8 : 6 }, (_, i) => (
            <span key={i} className="wx-gust" style={particleStyle(i, 53, 2.2, 3.6)} />
          ))
        : null}

      {flakeCount > 0
        ? Array.from({ length: flakeCount }, (_, i) => (
            <span key={i} className="wx-flake" style={particleStyle(i, 23, 4.5, 8)} />
          ))
        : null}

      {leafCount > 0
        ? Array.from({ length: leafCount }, (_, i) => (
            <span
              key={i}
              className={`wx-leaf wx-leaf-${"abc"[i % 3]}`}
              style={particleStyle(i, 67, leafMin, leafMax)}
            />
          ))
        : null}

      <span className="wx-tree wx-tree-a">
        <PineTree />
      </span>
      <span className="wx-tree wx-tree-b">
        <RoundTree />
      </span>
      <span className="wx-tree wx-tree-c">
        <PineTree />
      </span>

      <span className="wx-ground">
        <span className="wx-ice-shine" />
      </span>

      {freeze ? (
        <>
          <span className="wx-frost" />
          {Array.from({ length: 16 }, (_, i) => (
            <span key={i} className="wx-sparkle" style={particleStyle(i, 71, 1.8, 3.6)} />
          ))}
        </>
      ) : null}

      {kind === "storm" ? <span className="wx-flash" /> : null}
    </div>
  );
}

function PineTree() {
  return (
    <svg viewBox="0 0 60 92" aria-hidden="true">
      <rect className="wx-trunk" x="26" y="66" width="8" height="26" rx="3" />
      <path
        className="wx-canopy"
        d="M30 2 L47 30 L13 30 Z M30 20 L51 52 L9 52 Z M30 40 L53 74 L7 74 Z"
      />
      <path className="wx-tree-snow" d="M30 2 L40 15 L20 15 Z M23 27 L37 27 L30 20 Z M14 49 L46 49 L30 40 Z" />
    </svg>
  );
}

function RoundTree() {
  return (
    <svg viewBox="0 0 70 92" aria-hidden="true">
      <path className="wx-trunk" d="M31 92 L34 52 L38 52 L41 92 Z" />
      <g className="wx-canopy">
        <circle cx="35" cy="26" r="19" />
        <circle cx="19" cy="40" r="13" />
        <circle cx="51" cy="40" r="13" />
        <circle cx="35" cy="44" r="16" />
      </g>
      <ellipse className="wx-tree-snow" cx="35" cy="10" rx="11" ry="4.5" />
      <ellipse className="wx-tree-snow" cx="19" cy="29" rx="7" ry="3" />
      <ellipse className="wx-tree-snow" cx="51" cy="29" rx="7" ry="3" />
    </svg>
  );
}