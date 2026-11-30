import "leaflet/dist/leaflet.css";
import { Stack, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import L from "leaflet";
import { useEffect, useRef } from "react";
import { api } from "../api/client";

export function MapPage() {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const points = useQuery({ queryKey: ["map"], queryFn: api.mapPoints });

  useEffect(() => {
    if (!containerRef.current || !points.data) return;
    const map = L.map(containerRef.current).setView([50.06, 19.94], 4);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);

    const bounds: [number, number][] = [];
    for (const p of points.data) {
      bounds.push([p.lat, p.lon]);
      const label = [p.city, p.country, p.place, p.taken_at?.slice(0, 10)]
        .filter(Boolean)
        .join(" · ");
      L.circleMarker([p.lat, p.lon], { radius: 6, color: "#228be6" })
        .bindPopup(label || `Asset #${p.id}`)
        .addTo(map);
    }
    if (bounds.length > 0) {
      map.fitBounds(bounds, { padding: [30, 30], maxZoom: 12 });
    }
    return () => {
      map.remove();
    };
  }, [points.data]);

  return (
    <Stack>
      <Title order={2}>Map</Title>
      <Text size="sm" c="dimmed">
        {points.data?.length ?? 0} geotagged photo(s) / video(s).
      </Text>
      <div
        ref={containerRef}
        style={{ height: 520, width: "100%", borderRadius: 8, overflow: "hidden" }}
      />
    </Stack>
  );
}
