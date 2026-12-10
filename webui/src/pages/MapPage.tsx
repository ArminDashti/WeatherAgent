import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import { IranMap } from "../components/IranMap";
import { api, REFRESH_INTERVAL_MS, type CitySummary } from "../lib/api";

export function MapPage() {
  const [cities, setCities] = useState<CitySummary[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    const load = async (silent = false) => {
      try {
        const data = await api.cities();
        if (alive) setCities(data.cities);
      } catch (e) {
        console.error(e);
        if (alive && !silent) toast.error("Failed to load cities");
      } finally {
        if (alive) setLoading(false);
      }
    };
    void load();
    const id = setInterval(() => void load(true), REFRESH_INTERVAL_MS);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  return (
    <div className="relative h-full min-h-0">
      {loading ? (
        <div className="flex h-full items-center justify-center gap-2 text-[var(--fg-muted)]">
          <Loader2 size={18} className="animate-spin text-[var(--wx-rain)]" aria-hidden />
          Loading map…
        </div>
      ) : (
        <IranMap cities={cities} />
      )}
    </div>
  );
}
