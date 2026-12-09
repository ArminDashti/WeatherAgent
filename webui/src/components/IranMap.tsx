import { useEffect, useMemo } from "react";
import { MapContainer, Marker, ScaleControl, TileLayer, ZoomControl, useMap } from "react-leaflet";
import L from "leaflet";
import { useNavigate } from "react-router-dom";
import type { CitySummary } from "../lib/api";
import { temp } from "../lib/format";
import { tempColor } from "../lib/tempColor";

const IRAN_CENTER: [number, number] = [32.4, 53.7];
const IRAN_BOUNDS = L.latLngBounds([24.5, 43.5], [40.0, 64.0]);

/** Weather-condition dot colour (same Nord-on-Cursor-Dark hues as weatherIcon.ts). */
function wxVar(code: number | null | undefined): string {
  if (code == null) return "var(--wx-cloud)";
  if (code === 0 || code === 1) return "var(--wx-sun)";
  if (code === 2) return "var(--wx-partly)";
  if (code === 45 || code === 48) return "var(--wx-fog)";
  if ((code >= 51 && code <= 67) || (code >= 80 && code <= 82)) return "var(--wx-rain)";
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return "var(--wx-snow)";
  if (code >= 95 && code <= 99) return "var(--wx-storm)";
  return "var(--wx-cloud)";
}

function esc(s: string): string {
  return s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

function FitIran({ resetNonce }: { resetNonce: number }) {
  const map = useMap();
  useEffect(() => {
    map.flyToBounds(IRAN_BOUNDS, { padding: [24, 24], duration: 0.9 });
  }, [map, resetNonce]);
  return null;
}

function FlyToCity({
  focus,
  cities,
}: {
  focus: { slug: string; nonce: number } | null;
  cities: CitySummary[];
}) {
  const map = useMap();
  useEffect(() => {
    if (!focus) return;
    const city = cities.find((c) => c.slug === focus.slug);
    if (!city) return;
    map.flyTo([city.lat, city.lon], Math.max(map.getZoom(), 7), { duration: 0.9 });
  }, [focus, cities, map]);
  return null;
}

function markerIcon(city: CitySummary, mods: { dim: boolean; active: boolean }) {
  const cls = ["wa-pin", mods.dim ? "wa-pin--dim" : "", mods.active ? "wa-pin--active" : ""]
    .filter(Boolean)
    .join(" ");
  const html = `<div class="${cls}" style="--temp:${tempColor(city.temp_c)};--wx:${wxVar(city.weather_code)}">
    <div class="wa-pin-card">
      <span class="wa-pin-name">${esc(city.name_en)}</span>
      <span class="wa-pin-cond">${esc(city.label_en)}</span>
    </div>
    <button type="button" class="wa-marker" aria-label="${esc(city.name_en)} ${temp(city.temp_c)} ${esc(city.label_en)}">
      <span class="wa-marker-dot" aria-hidden="true"></span>
      <span class="wa-marker-temp">${temp(city.temp_c)}</span>
    </button>
    <span class="wa-pin-stem" aria-hidden="true"></span>
  </div>`;
  return L.divIcon({
    className: "wa-pin-icon",
    html,
    iconSize: [160, 76],
    iconAnchor: [80, 74],
  });
}

export function IranMap({
  cities,
  focus,
  resetNonce,
  activeSlug,
  dimmedSlugs,
  onHover,
}: {
  cities: CitySummary[];
  focus: { slug: string; nonce: number } | null;
  resetNonce: number;
  activeSlug: string | null;
  dimmedSlugs: Set<string> | null;
  onHover: (city: CitySummary | null) => void;
}) {
  const navigate = useNavigate();
  const icons = useMemo(
    () =>
      cities.map((c) => ({
        city: c,
        icon: markerIcon(c, {
          dim: dimmedSlugs != null && !dimmedSlugs.has(c.slug),
          active: c.slug === activeSlug,
        }),
      })),
    [cities, dimmedSlugs, activeSlug],
  );

  return (
    <MapContainer
      center={IRAN_CENTER}
      zoom={5}
      className="wa-map h-full w-full"
      scrollWheelZoom
      zoomControl={false}
      maxBounds={IRAN_BOUNDS.pad(0.2)}
      minZoom={4}
      maxZoom={12}
    >
      {/* Esri Dark Gray canvas + places labels — free raster tiles, no API key. */}
      <TileLayer
        attribution="Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics"
        url="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}"
        maxZoom={18}
      />
      <TileLayer
        url="https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}"
        maxZoom={18}
      />
      <ZoomControl position="bottomright" />
      <ScaleControl position="bottomleft" imperial={false} />
      <FitIran resetNonce={resetNonce} />
      <FlyToCity focus={focus} cities={cities} />
      {icons.map(({ city, icon }) => (
        <Marker
          key={city.slug}
          position={[city.lat, city.lon]}
          icon={icon}
          eventHandlers={{
            click: () => navigate(`/cities/${city.slug}`),
            mouseover: () => onHover(city),
            mouseout: () => onHover(null),
          }}
        />
      ))}
    </MapContainer>
  );
}
