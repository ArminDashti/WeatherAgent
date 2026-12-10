export function temp(n: number | null | undefined): string {
  if (n == null || Number.isNaN(n)) return "—";
  return `${Math.round(n)}°`;
}

export function range(max: number | null | undefined, min: number | null | undefined): string {
  if (max == null && min == null) return "—";
  return `${temp(max)} / ${temp(min)}`;
}

/** European AQI bands — mirrors `aqi_category()` in api/app/location.py. */
export function aqiLabel(aqi: number | null | undefined): string {
  if (aqi == null || Number.isNaN(aqi)) return "—";
  if (aqi <= 20) return "Good";
  if (aqi <= 40) return "Fair";
  if (aqi <= 60) return "Moderate";
  if (aqi <= 80) return "Poor";
  if (aqi <= 100) return "Very poor";
  return "Extremely poor";
}