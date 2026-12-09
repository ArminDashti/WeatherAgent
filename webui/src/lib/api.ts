const API_BASE = import.meta.env.VITE_API_URL ?? "";

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export type CitySummary = {
  id: number;
  slug: string;
  name_en: string;
  lat: number;
  lon: number;
  temp_c: number | null;
  feels_like_c: number | null;
  weather_code: number | null;
  humidity: number | null;
  wind_kmh: number | null;
  label_en: string;
  weather_updated_at: string | null;
};

export type DayCell = {
  date: string;
  weather_code: number | null;
  label_en: string;
  temp_max_c: number | null;
  temp_min_c: number | null;
  precip_mm: number | null;
} | null;

export type ForecastResponse = {
  columns: { key: string; label: string; date: string }[];
  rows: {
    slug: string;
    name_en: string;
    name_fa?: string | null;
    days: Record<string, DayCell>;
  }[];
};

export type ProviderCurrent = {
  temp_c?: number | null;
  feels_like_c?: number | null;
  humidity?: number | null;
  wind_kmh?: number | null;
  pressure_hpa?: number | null;
  visibility_km?: number | null;
  uv_index?: number | null;
  group?: string | null;
};

export type ProviderMember = {
  service?: string | null;
  error?: string | null;
  observed_at?: string | null;
  current?: ProviderCurrent | null;
};

export type ProvidersPayload = {
  members?: Record<string, ProviderMember>;
  services?: Record<string, Record<string, unknown>>;
  agreement?: Record<string, { spread?: number | null; sources?: number }>;
  sources_ok?: string[];
  sources_failed?: { member: string; error: string }[];
  generated_at?: string;
};

export type CityDetail = {
  city: {
    id: number;
    slug: string;
    name_en: string;
    name_fa?: string | null;
    lat: number;
    lon: number;
  };
  current: {
    temp_c: number | null;
    feels_like_c: number | null;
    weather_code: number | null;
    humidity: number | null;
    wind_kmh: number | null;
    wind_dir: number | null;
    label_en: string;
    label_fa?: string | null;
    updated_at: string;
  } | null;
  hourly: {
    time: string;
    temp_c: number | null;
    weather_code: number | null;
    precip_mm: number | null;
    wind_kmh: number | null;
    label_en: string;
    label_fa?: string | null;
  }[];
  daily: {
    date: string;
    weather_code: number | null;
    temp_max_c: number | null;
    temp_min_c: number | null;
    precip_mm: number | null;
    label_en: string;
    label_fa?: string | null;
  }[];
  extras: {
    aqi: number | null;
    pm25: number | null;
    sunrise: string | null;
    sunset: string | null;
    uv_index: number | null;
    visibility_km: number | null;
    pressure_hpa: number | null;
    providers: ProvidersPayload | null;
  };
};

export const api = {
  health: () => get<{ ok: boolean; cities: number; last_sync: string | null }>("/api/health"),
  cities: () => get<{ cities: CitySummary[] }>("/api/cities"),
  forecast: () => get<ForecastResponse>("/api/forecast"),
  city: (slug: string) => get<CityDetail>(`/api/cities/${slug}`),
};
