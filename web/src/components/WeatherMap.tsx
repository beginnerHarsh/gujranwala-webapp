import React, { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { ChevronDown, Layers, Maximize2 } from "lucide-react";
import type { MapMetric, StationReading } from "../types";
import { formatAge, getPinColor, getPinLabel } from "../utils";

export type MapStyle = "street" | "satellite" | "dark";

interface WeatherMapProps {
  stations: StationReading[];
  selectedId: string | null;
  metric: MapMetric;
  onSelectStation: (station: StationReading) => void;
}

const TILE_CONFIGS: Record<
  MapStyle,
  { url: string; overlayUrl?: string; attribution: string; label: string }
> = {
  street: {
    url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    attribution: "&copy; OpenStreetMap contributors",
    label: "Map",
  },
  satellite: {
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    overlayUrl:
      "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
    attribution: "Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics",
    label: "Satellite",
  },
  dark: {
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    overlayUrl:
      "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
    attribution: "Tiles &copy; Esri &mdash; Esri, HERE, Garmin",
    label: "Dark",
  },
};

export const WeatherMap: React.FC<WeatherMapProps> = ({
  stations,
  selectedId,
  metric,
  onSelectStation,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const baseLayerRef = useRef<L.LayerGroup | null>(null);
  const markersLayerRef = useRef<L.LayerGroup | null>(null);
  const hasFittedBounds = useRef(false);
  const prevSelectedRef = useRef<string | null>(null);
  const [mapStyle, setMapStyle] = useState<MapStyle>("street");
  const [legendOpen, setLegendOpen] = useState(false);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [30.02, 76.78],
      zoom: 10,
      zoomControl: false,
    });

    L.control.zoom({ position: "bottomright" }).addTo(map);

    baseLayerRef.current = L.layerGroup().addTo(map);
    markersLayerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      baseLayerRef.current = null;
      markersLayerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const baseGroup = baseLayerRef.current;
    if (!baseGroup) return;

    baseGroup.clearLayers();
    const cfg = TILE_CONFIGS[mapStyle];
    L.tileLayer(cfg.url, {
      attribution: cfg.attribution,
      maxZoom: 18,
    }).addTo(baseGroup);

    if (cfg.overlayUrl) {
      L.tileLayer(cfg.overlayUrl, { maxZoom: 18 }).addTo(baseGroup);
    }
  }, [mapStyle]);

  useEffect(() => {
    const map = mapRef.current;
    const group = markersLayerRef.current;
    if (!map || !group) return;

    group.clearLayers();
    const coords: [number, number][] = [];

    for (const station of stations) {
      if (station.Latitude === undefined || station.Longitude === undefined) continue;
      const lat = Number(station.Latitude);
      const lon = Number(station.Longitude);
      if (!Number.isFinite(lat) || !Number.isFinite(lon) || (lat === 0 && lon === 0)) continue;

      coords.push([lat, lon]);
      const color = getPinColor(station, metric);
      const label = getPinLabel(station, metric);
      const isSelected = station.DeviceId === selectedId;
      const isOnline = station.status === "online";

      const icon = L.divIcon({
        className: "weather-pin-wrapper",
        html: `
          <div class="station-marker ${isSelected ? "is-selected" : ""} ${isOnline ? "is-online" : "is-offline"}"
               style="--pin-color: ${color};">
            <div class="marker-pill">
              <span class="marker-dot"></span>
              <span class="marker-val">${label}</span>
            </div>
            <div class="marker-id">${station.DeviceId}</div>
          </div>
        `,
        iconSize: [58, 42],
        iconAnchor: [29, 20],
      });

      const marker = L.marker([lat, lon], { icon });
      marker.bindTooltip(
        `<div class="map-tooltip">
          <div class="tt-head">
            <strong>Station ${station.DeviceId}</strong>
            <span class="tt-status tt-${station.status ?? "offline"}">${station.status ?? "offline"}</span>
          </div>
          <div class="tt-grid">
            <span>Temp: <b>${station.Temperature ?? "--"}°C</b></span>
            <span>Hum: <b>${station.Humidity ?? "--"}%</b></span>
            <span>Wind: <b>${station.WindSpeed ?? "--"} m/s ${station.CompassDirection ?? ""}</b></span>
            <span>Rain: <b>${station.RainIntensityCategory ?? "No Rain"}</b></span>
          </div>
          <div class="tt-foot">Updated ${formatAge(station.ageMinutes)}</div>
        </div>`,
        { direction: "top", offset: [0, -18], className: "glass-tooltip" }
      );
      marker.on("click", () => onSelectStation(station));
      marker.addTo(group);
    }

    if (coords.length > 0 && !hasFittedBounds.current) {
      map.fitBounds(L.latLngBounds(coords), { padding: [70, 70], maxZoom: 11 });
      hasFittedBounds.current = true;
    }
  }, [stations, selectedId, metric, onSelectStation]);

  const fitAllStations = () => {
    const map = mapRef.current;
    if (!map) return;
    const coords: [number, number][] = [];
    for (const s of stations) {
      if (s.Latitude !== undefined && s.Longitude !== undefined) {
        const lat = Number(s.Latitude);
        const lon = Number(s.Longitude);
        if (Number.isFinite(lat) && Number.isFinite(lon) && !(lat === 0 && lon === 0)) {
          coords.push([lat, lon]);
        }
      }
    }
    if (coords.length > 0) {
      map.flyToBounds(L.latLngBounds(coords), {
        padding: [70, 70],
        maxZoom: 11,
        duration: 0.85,
      });
    }
  };

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    if (!selectedId) {
      if (prevSelectedRef.current !== null) {
        fitAllStations();
      }
      prevSelectedRef.current = null;
      return;
    }

    if (prevSelectedRef.current === selectedId) return;
    prevSelectedRef.current = selectedId;
    const found = stations.find((s) => s.DeviceId === selectedId);
    if (found?.Latitude !== undefined && found?.Longitude !== undefined) {
      const targetZoom = 13;
      const latLng = L.latLng(Number(found.Latitude), Number(found.Longitude));
      let flyCenter = latLng;

      if (window.innerWidth > 960) {
        const projected = map.project(latLng, targetZoom);
        const offsetPoint = projected.add([210, 0]);
        flyCenter = map.unproject(offsetPoint, targetZoom);
      } else if (window.innerWidth <= 768) {
        const projected = map.project(latLng, targetZoom);
        const offsetPoint = projected.add([0, 150]);
        flyCenter = map.unproject(offsetPoint, targetZoom);
      }

      map.flyTo(flyCenter, targetZoom, {
        animate: true,
        duration: 0.95,
        easeLinearity: 0.22,
      });
    }
  }, [selectedId, stations]);

  return (
    <div className={`map-shell map-style-${mapStyle}`}>
      <div ref={containerRef} className="leaflet-canvas" />

      <div className="map-bottom-bar">
        <div className="legend-dropdown">
          {legendOpen && (
            <div className="map-legend glass-panel">
              {metric === "temperature" && (
                <>
                  <span className="legend-title">Temperature (°C)</span>
                  <div className="legend-items">
                    <span><i style={{ background: "#2563eb" }} />&le;8°</span>
                    <span><i style={{ background: "#0891b2" }} />9–14°</span>
                    <span><i style={{ background: "#10b981" }} />15–22°</span>
                    <span><i style={{ background: "#f59e0b" }} />23–30°</span>
                    <span><i style={{ background: "#dc2626" }} />&gt;30°</span>
                    <span><i style={{ background: "#64748b" }} />Offline</span>
                  </div>
                </>
              )}
              {metric === "humidity" && (
                <>
                  <span className="legend-title">Humidity (%)</span>
                  <div className="legend-items">
                    <span><i style={{ background: "#d97706" }} />&lt;35%</span>
                    <span><i style={{ background: "#10b981" }} />35–59%</span>
                    <span><i style={{ background: "#0284c7" }} />60–79%</span>
                    <span><i style={{ background: "#4f46e5" }} />&ge;80%</span>
                    <span><i style={{ background: "#64748b" }} />Offline</span>
                  </div>
                </>
              )}
              {metric === "rain" && (
                <>
                  <span className="legend-title">Rain Status (mm/day)</span>
                  <div className="legend-items">
                    <span><i style={{ background: "#10b981" }} />No Rain</span>
                    <span><i style={{ background: "#38bdf8" }} />Light</span>
                    <span><i style={{ background: "#2563eb" }} />Moderate</span>
                    <span><i style={{ background: "#7c3aed" }} />Heavy</span>
                    <span><i style={{ background: "#64748b" }} />Offline</span>
                  </div>
                </>
              )}
            </div>
          )}
          <button
            className="dropdown-trigger glass-panel legend-btn"
            onClick={() => setLegendOpen((v) => !v)}
            aria-expanded={legendOpen}
          >
            <span>Legend</span>
            <ChevronDown size={14} className={`dd-chevron ${legendOpen ? "rotated" : ""}`} />
          </button>
        </div>

        <div className="map-right-controls">
          <button
            className="icon-btn glass-panel"
            onClick={fitAllStations}
            title="Zoom out to all stations"
            aria-label="Fit all stations on map"
          >
            <Maximize2 size={15} />
          </button>
          <div className="layer-switcher glass-panel" role="group" aria-label="Map layer style">
            <Layers size={14} className="layer-icon" />
            {(Object.keys(TILE_CONFIGS) as MapStyle[]).map((styleKey) => (
              <button
                key={styleKey}
                className={mapStyle === styleKey ? "active" : ""}
                onClick={() => setMapStyle(styleKey)}
              >
                {TILE_CONFIGS[styleKey].label}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
