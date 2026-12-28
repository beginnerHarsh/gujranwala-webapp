import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  ChevronDown,
  CloudRain,
  CloudSun,
  Droplets,
  Flame,
  ListFilter,
  RefreshCw,
  Search,
  Snowflake,
  Thermometer,
  Wind,
} from "lucide-react";
import { fetchLatestStations } from "./api";
import { StationDrawer } from "./components/StationDrawer";
import { WeatherMap } from "./components/WeatherMap";
import type { LatestStationsResponse, MapMetric, StationReading } from "./types";
import { formatAge, getTemperatureColor } from "./utils";

export default function App() {
  const [data, setData] = useState<LatestStationsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [metric, setMetric] = useState<MapMetric>("temperature");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [drawerStationId, setDrawerStationId] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "online" | "offline">("all");
  const [stationsOpen, setStationsOpen] = useState(false);
  const [snapshotOpen, setSnapshotOpen] = useState(false);

  const loadStations = useCallback(async (isBackground = false) => {
    if (isBackground) setRefreshing(true);
    else setLoading(true);
    setError(null);

    try {
      const res = await fetchLatestStations();
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch station data");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadStations(false);
    const timer = window.setInterval(() => loadStations(true), 60_000);
    return () => window.clearInterval(timer);
  }, [loadStations]);

  const stations = data?.stations ?? [];

  const filteredStations = useMemo(() => {
    const q = search.trim().toLowerCase();
    return stations.filter((s) => {
      if (statusFilter === "online" && s.status !== "online") return false;
      if (statusFilter === "offline" && s.status === "online") return false;
      if (q && !s.DeviceId.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [stations, search, statusFilter]);

  const extremes = useMemo(() => {
    const online = stations.filter((s) => s.status !== "offline");
    const byTemp = online.filter((s) => s.Temperature !== undefined);
    const byWind = online.filter((s) => s.WindSpeed !== undefined);
    const byHum = online.filter((s) => s.Humidity !== undefined);

    const warmest = byTemp.length
      ? byTemp.reduce((a, b) => ((b.Temperature ?? -999) > (a.Temperature ?? -999) ? b : a))
      : null;
    const coolest = byTemp.length
      ? byTemp.reduce((a, b) => ((b.Temperature ?? 999) < (a.Temperature ?? 999) ? b : a))
      : null;
    const windiest = byWind.length
      ? byWind.reduce((a, b) => ((b.WindSpeed ?? -1) > (a.WindSpeed ?? -1) ? b : a))
      : null;
    const mostHumid = byHum.length
      ? byHum.reduce((a, b) => ((b.Humidity ?? -1) > (a.Humidity ?? -1) ? b : a))
      : null;

    return { warmest, coolest, windiest, mostHumid };
  }, [stations]);

  const selectedStation = useMemo(
    () => stations.find((s) => s.DeviceId === drawerStationId) ?? null,
    [stations, drawerStationId]
  );

  useEffect(() => {
    if (!selectedId) {
      setDrawerStationId(null);
      return;
    }
    // Wait briefly for the zoom-in animation to land before sliding in the detail drawer
    const delay = drawerStationId ? 0 : 480;
    const timer = window.setTimeout(() => {
      setDrawerStationId(selectedId);
    }, delay);
    return () => window.clearTimeout(timer);
  }, [selectedId]);

  const handleSelectStation = useCallback((station: StationReading) => {
    setSelectedId(station.DeviceId);
    setStationsOpen(false);
    setSnapshotOpen(false);
  }, []);

  const summary = data?.summary;

  return (
    <div className="app-root">
      <div className="map-fullscreen">
        <WeatherMap
          stations={filteredStations}
          selectedId={selectedId}
          metric={metric}
          onSelectStation={handleSelectStation}
        />
      </div>

      <header className="floating-topbar glass-panel">
        <div className="brand-group">
          <div className="brand-logo">
            <CloudSun size={20} />
          </div>
          <div>
            <h1>Haryana Weather Network</h1>
            <p className="brand-sub">
              <span className="live-indicator" />
              {summary ? `${summary.onlineStations}/${summary.totalStations} Online` : "Connecting..."}
              {data?.generatedAtIst ? ` · ${data.generatedAtIst.slice(11, 16)} IST` : ""}
            </p>
          </div>
        </div>

        <div className="kpi-strip">
          <div className="kpi-chip">
            <Thermometer size={14} className="ic-orange" />
            <span>
              Avg <b>{summary?.avgTemperature ?? "--"}°C</b>
              {summary?.minTemperature !== null && summary?.minTemperature !== undefined
                ? ` (${summary.minTemperature}°–${summary.maxTemperature}°)`
                : ""}
            </span>
          </div>
          <div className="kpi-chip">
            <Droplets size={14} className="ic-sky" />
            <span>Humidity <b>{summary?.avgHumidity ?? "--"}%</b></span>
          </div>
          <div className="kpi-chip">
            <CloudRain size={14} className="ic-blue" />
            <span>Rain Active <b>{summary?.activeRainStations ?? 0}</b></span>
          </div>
        </div>

        <div className="controls-group">
          <div className="metric-switcher" role="group" aria-label="Map color metric">
            <button
              className={metric === "temperature" ? "active" : ""}
              onClick={() => setMetric("temperature")}
            >
              Temp
            </button>
            <button
              className={metric === "humidity" ? "active" : ""}
              onClick={() => setMetric("humidity")}
            >
              Humidity
            </button>
            <button
              className={metric === "rain" ? "active" : ""}
              onClick={() => setMetric("rain")}
            >
              Rain
            </button>
          </div>

          <button
            className="refresh-btn"
            onClick={() => loadStations(true)}
            disabled={refreshing}
            title="Refresh latest readings"
          >
            <RefreshCw size={14} className={refreshing ? "spin" : ""} />
            <span className="refresh-label">Refresh</span>
          </button>
        </div>
      </header>

      {error && (
        <div className="floating-error">
          <span>Unable to reach weather API: {error}</span>
          <button onClick={() => loadStations(false)}>Retry</button>
        </div>
      )}

      {/* Left Stations Dropdown */}
      <div className="floating-dropdown-left">
        <button
          className={`dropdown-trigger glass-panel ${stationsOpen ? "is-open" : ""}`}
          onClick={() => {
            setStationsOpen((v) => !v);
            setSnapshotOpen(false);
          }}
          aria-expanded={stationsOpen}
        >
          <span className="dd-trigger-left">
            <ListFilter size={15} className="ic-sky" />
            <span>Stations ({filteredStations.length})</span>
          </span>
          <ChevronDown size={16} className={`dd-chevron ${stationsOpen ? "rotated" : ""}`} />
        </button>

        {stationsOpen && (
          <aside className="dropdown-panel-left glass-panel">
            <div className="sidebar-controls">
              <div className="search-box">
                <Search size={14} />
                <input
                  type="text"
                  placeholder="Search Station ID (e.g. 589)"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>

              <div className="filter-pills">
                <button
                  className={statusFilter === "all" ? "active" : ""}
                  onClick={() => setStatusFilter("all")}
                >
                  All ({stations.length})
                </button>
                <button
                  className={statusFilter === "online" ? "active" : ""}
                  onClick={() => setStatusFilter("online")}
                >
                  Online ({summary?.onlineStations ?? 0})
                </button>
                <button
                  className={statusFilter === "offline" ? "active" : ""}
                  onClick={() => setStatusFilter("offline")}
                >
                  Offline ({(summary?.offlineStations ?? 0) + (summary?.staleStations ?? 0)})
                </button>
              </div>
            </div>

            <div className="station-list">
              {loading && <div className="list-empty">Loading 35 stations...</div>}
              {!loading && filteredStations.length === 0 && (
                <div className="list-empty">No stations match your filter.</div>
              )}
              {filteredStations.map((s) => {
                const tempColor = getTemperatureColor(s.Temperature);
                return (
                  <button
                    key={s.DeviceId}
                    className={`station-row ${s.DeviceId === selectedId ? "is-active" : ""}`}
                    onClick={() => handleSelectStation(s)}
                  >
                    <div className="station-row-left">
                      <span className={`dot dot-${s.status ?? "offline"}`} />
                      <div>
                        <div className="station-row-id">Station {s.DeviceId}</div>
                        <div className="station-row-meta">
                          {formatAge(s.ageMinutes)}
                          {s.CompassDirection ? ` · ${s.CompassDirection}` : ""}
                        </div>
                      </div>
                    </div>
                    <div className="station-row-right">
                      <span
                        className="temp-pill"
                        style={{
                          background: s.status === "offline" ? "rgba(100,116,139,0.22)" : `${tempColor}2a`,
                          color: s.status === "offline" ? "#94a3b8" : "#f8fafc",
                          borderColor: s.status === "offline" ? "transparent" : `${tempColor}66`,
                        }}
                      >
                        {s.Temperature !== undefined ? `${s.Temperature.toFixed(1)}°C` : "--"}
                      </span>
                      <div className="station-row-hum">
                        {s.Humidity !== undefined ? `${Math.round(s.Humidity)}% RH` : "--"}
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </aside>
        )}
      </div>

      {/* Right Network Snapshot Dropdown (when no station drawer is open) */}
      {!selectedStation && !loading && extremes.warmest && (
        <div className="floating-dropdown-right">
          <button
            className={`dropdown-trigger glass-panel ${snapshotOpen ? "is-open" : ""}`}
            onClick={() => {
              setSnapshotOpen((v) => !v);
              setStationsOpen(false);
            }}
            aria-expanded={snapshotOpen}
          >
            <span className="dd-trigger-left">
              <Activity size={15} className="ic-emerald" />
              <span>Network Snapshot</span>
            </span>
            <ChevronDown size={16} className={`dd-chevron ${snapshotOpen ? "rotated" : ""}`} />
          </button>

          {snapshotOpen && (
            <aside className="dropdown-panel-right glass-panel">
              <div className="highlights-sub">Click any card to open station details</div>
              <div className="highlights-grid">
                {extremes.warmest && (
                  <button className="highlight-card" onClick={() => handleSelectStation(extremes.warmest!)}>
                    <div className="hl-label"><Flame size={13} className="ic-orange" /> Warmest</div>
                    <div className="hl-val">{extremes.warmest.Temperature?.toFixed(1)}°C</div>
                    <div className="hl-id">Station {extremes.warmest.DeviceId}</div>
                  </button>
                )}
                {extremes.coolest && (
                  <button className="highlight-card" onClick={() => handleSelectStation(extremes.coolest!)}>
                    <div className="hl-label"><Snowflake size={13} className="ic-sky" /> Coolest</div>
                    <div className="hl-val">{extremes.coolest.Temperature?.toFixed(1)}°C</div>
                    <div className="hl-id">Station {extremes.coolest.DeviceId}</div>
                  </button>
                )}
                {extremes.windiest && (
                  <button className="highlight-card" onClick={() => handleSelectStation(extremes.windiest!)}>
                    <div className="hl-label"><Wind size={13} className="ic-emerald" /> Windiest</div>
                    <div className="hl-val">{extremes.windiest.WindSpeed?.toFixed(2)} m/s</div>
                    <div className="hl-id">Station {extremes.windiest.DeviceId}</div>
                  </button>
                )}
                {extremes.mostHumid && (
                  <button className="highlight-card" onClick={() => handleSelectStation(extremes.mostHumid!)}>
                    <div className="hl-label"><Droplets size={13} className="ic-blue" /> Most Humid</div>
                    <div className="hl-val">{Math.round(extremes.mostHumid.Humidity ?? 0)}%</div>
                    <div className="hl-id">Station {extremes.mostHumid.DeviceId}</div>
                  </button>
                )}
              </div>
            </aside>
          )}
        </div>
      )}

      {selectedStation && (
        <StationDrawer
          station={selectedStation}
          onClose={() => setSelectedId(null)}
        />
      )}
    </div>
  );
}
