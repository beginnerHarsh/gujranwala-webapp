import React, { useEffect, useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  BatteryCharging,
  CloudRain,
  Download,
  Droplets,
  Gauge,
  MapPin,
  Radio,
  Sun,
  Thermometer,
  X,
} from "lucide-react";
import { fetchStationReadings } from "../api";
import type { StationReading } from "../types";
import { downloadReadingsCsv, formatAge, formatShortTime, getTemperatureColor } from "../utils";
import { WindCompass } from "./WindCompass";

interface StationDrawerProps {
  station: StationReading | null;
  onClose: () => void;
}

interface SingleChartCardProps {
  title: string;
  unit: string;
  latestValue?: number | null;
  data: Array<Record<string, string | number | null>>;
  dataKey: string;
  color: string;
  kind?: "area" | "bar";
  domain?: [number | "auto", number | "auto"];
}

const SingleChartCard: React.FC<SingleChartCardProps> = ({
  title,
  unit,
  latestValue,
  data,
  dataKey,
  color,
  kind = "area",
  domain = ["auto", "auto"],
}) => {
  const gradId = `grad-${dataKey}`;
  return (
    <div className="single-chart-card">
      <div className="single-chart-head">
        <span className="single-chart-title">{title}</span>
        <span className="single-chart-val" style={{ color }}>
          {latestValue !== undefined && latestValue !== null ? `${latestValue} ${unit}` : `--`}
        </span>
      </div>
      <ResponsiveContainer width="100%" height={135}>
        {kind === "bar" ? (
          <BarChart data={data} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
            <XAxis dataKey="time" tick={{ fontSize: 10, fill: "#94a3b8" }} minTickGap={30} />
            <YAxis tick={{ fontSize: 10, fill: "#94a3b8" }} domain={domain} />
            <Tooltip
              contentStyle={{
                background: "#0f172a",
                border: "1px solid #334155",
                borderRadius: 8,
                fontSize: 12,
              }}
              labelFormatter={(_, payload) => payload?.[0]?.payload?.fullTime || ""}
            />
            <Bar dataKey={dataKey} name={`${title} (${unit})`} fill={color} radius={[3, 3, 0, 0]} />
          </BarChart>
        ) : (
          <AreaChart data={data} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
            <defs>
              <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor={color} stopOpacity={0.38} />
                <stop offset="95%" stopColor={color} stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
            <XAxis dataKey="time" tick={{ fontSize: 10, fill: "#94a3b8" }} minTickGap={30} />
            <YAxis tick={{ fontSize: 10, fill: "#94a3b8" }} domain={domain} />
            <Tooltip
              contentStyle={{
                background: "#0f172a",
                border: "1px solid #334155",
                borderRadius: 8,
                fontSize: 12,
              }}
              labelFormatter={(_, payload) => payload?.[0]?.payload?.fullTime || ""}
            />
            <Area
              type="monotone"
              dataKey={dataKey}
              name={`${title} (${unit})`}
              stroke={color}
              fill={`url(#${gradId})`}
              strokeWidth={2}
              dot={false}
              connectNulls
            />
          </AreaChart>
        )}
      </ResponsiveContainer>
    </div>
  );
};

export const StationDrawer: React.FC<StationDrawerProps> = ({ station, onClose }) => {
  const [range, setRange] = useState<"24h" | "7d">("24h");
  const [readings, setReadings] = useState<StationReading[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!station) return;
    let cancelled = false;
    setLoading(true);
    setError(null);

    fetchStationReadings(station.DeviceId, range)
      .then((res) => {
        if (!cancelled) setReadings(res.readings || []);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load history");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [station?.DeviceId, range]);

  const chartData = useMemo(() => {
    const showDate = range === "7d";
    return readings.map((r) => ({
      time: formatShortTime(r.TimeStamp, showDate),
      fullTime: r.TimeStamp,
      Temperature: r.Temperature ?? null,
      Humidity: r.Humidity ?? null,
      WindSpeed: r.WindSpeed ?? null,
      AtmPressure: r.AtmPressure ?? null,
      RainfallHourly: r.RainfallHourly ?? 0,
      SolarInsolationMJ: r.SolarInsolationMJ ?? 0,
    }));
  }, [readings, range]);

  if (!station) return null;

  const accentColor = getTemperatureColor(station.Temperature);

  return (
    <aside className="station-drawer glass-panel" aria-label={`Station ${station.DeviceId} details`}>
      <div className="drawer-header">
        <div>
          <div className="drawer-title-row">
            <h2>Station {station.DeviceId}</h2>
            <span className={`status-pill status-${station.status ?? "offline"}`}>
              {station.status ?? "offline"}
            </span>
          </div>
          <div className="drawer-subtitle">
            <MapPin size={13} />
            <span>
              {station.Latitude !== undefined && station.Longitude !== undefined
                ? `${Number(station.Latitude).toFixed(4)}°N, ${Number(station.Longitude).toFixed(4)}°E`
                : "No GPS coordinates"}
            </span>
            <span>•</span>
            <span>{station.TimeStamp ? `${formatAge(station.ageMinutes)}` : "No records"}</span>
          </div>
        </div>
        <button className="icon-btn" onClick={onClose} aria-label="Close station drawer">
          <X size={17} />
        </button>
      </div>

      <div className="drawer-body">
        <div
          className="hero-weather-banner"
          style={{
            background: `linear-gradient(135deg, ${accentColor}33 0%, rgba(15, 23, 42, 0.72) 100%)`,
            borderColor: `${accentColor}55`,
          }}
        >
          <div className="hero-temp-block">
            <div className="hero-temp-value">
              {station.Temperature !== undefined ? `${station.Temperature.toFixed(1)}°` : "--"}
              <span>C</span>
            </div>
            <div className="hero-temp-meta">
              <div>Feels like <b>{station.FeelsLike ?? "--"}°C</b></div>
              <div>{station.RainIntensityCategory ?? "No Rain"}</div>
            </div>
          </div>
          <div className="hero-right-meta">
            <div className="hero-hum">{station.Humidity ?? "--"}% RH</div>
            <div className="hero-ts">{station.TimeStamp ?? "--"}</div>
          </div>
        </div>

        <WindCompass
          directionDeg={station.WindDirection}
          compassDir={station.CompassDirection}
          windSpeed={station.WindSpeed}
          beaufortScale={station.WindBeaufortScale}
          beaufortDesc={station.WindBeaufortDescription}
        />

        <div className="metrics-grid">
          <div className="metric-box">
            <div className="metric-label"><Droplets size={14} className="ic-sky" /> Dew Point</div>
            <div className="metric-val">{station.DewPoint ?? "--"} °C</div>
            <div className="metric-sub">Abs Hum {station.AbsoluteHumidity ?? "--"} g/m³</div>
          </div>

          <div className="metric-box">
            <div className="metric-label"><Gauge size={14} className="ic-purple" /> Pressure</div>
            <div className="metric-val">{station.AtmPressure ?? "--"} hPa</div>
            <div className="metric-sub">VPD {station.VaporPressureDeficit ?? "--"} kPa</div>
          </div>

          <div className="metric-box">
            <div className="metric-label"><CloudRain size={14} className="ic-blue" /> Rainfall</div>
            <div className="metric-val">{station.RainfallDaily ?? 0} mm</div>
            <div className="metric-sub">Weekly {station.RainfallWeekly ?? 0} mm</div>
          </div>

          <div className="metric-box">
            <div className="metric-label"><Sun size={14} className="ic-amber" /> Solar / Light</div>
            <div className="metric-val">{station.SolarInsolationMJ ?? 0} MJ</div>
            <div className="metric-sub">{station.LightIntensity ?? 0} lux</div>
          </div>

          <div className="metric-box">
            <div className="metric-label"><Thermometer size={14} className="ic-emerald" /> Delta-T</div>
            <div className="metric-val">{station.DeltaT ?? "--"} °C</div>
            <div className="metric-sub">Wet bulb {station.WetBulbTemperature ?? "--"} °C</div>
          </div>

          <div className="metric-box">
            <div className="metric-label"><Thermometer size={14} className="ic-orange" /> Humidex</div>
            <div className="metric-val">{station.Humidex ?? "--"}</div>
            <div className="metric-sub">Air density {station.AirDensity ?? "--"} kg/m³</div>
          </div>
        </div>

        <div className="charts-section">
          <div className="charts-toolbar">
            <span className="charts-section-title">Trend Graphs ({readings.length} pts)</span>
            <div className="tab-group">
              <button className={range === "24h" ? "active" : ""} onClick={() => setRange("24h")}>
                24H
              </button>
              <button className={range === "7d" ? "active" : ""} onClick={() => setRange("7d")}>
                7D
              </button>
              <button
                className="export-btn"
                onClick={() => downloadReadingsCsv(station.DeviceId, readings)}
                disabled={!readings.length}
                title="Download CSV"
              >
                <Download size={14} />
              </button>
            </div>
          </div>

          {loading && <div className="chart-state">Loading {range} trend data...</div>}
          {!loading && error && <div className="chart-state error">{error}</div>}
          {!loading && !error && chartData.length === 0 && (
            <div className="chart-state">No readings available for this time window.</div>
          )}

          {!loading && !error && chartData.length > 0 && (
            <div className="separate-charts-stack">
              <SingleChartCard
                title="Temperature"
                unit="°C"
                latestValue={station.Temperature}
                data={chartData}
                dataKey="Temperature"
                color="#f97316"
              />
              <SingleChartCard
                title="Humidity"
                unit="%"
                latestValue={station.Humidity}
                data={chartData}
                dataKey="Humidity"
                color="#38bdf8"
                domain={[0, 100]}
              />
              <SingleChartCard
                title="Wind Speed"
                unit="m/s"
                latestValue={station.WindSpeed}
                data={chartData}
                dataKey="WindSpeed"
                color="#2dd4bf"
              />
              <SingleChartCard
                title="Atmospheric Pressure"
                unit="hPa"
                latestValue={station.AtmPressure}
                data={chartData}
                dataKey="AtmPressure"
                color="#a78bfa"
              />
              <SingleChartCard
                title="Hourly Rainfall"
                unit="mm"
                latestValue={station.RainfallHourly ?? 0}
                data={chartData}
                dataKey="RainfallHourly"
                color="#60a5fa"
                kind="bar"
              />
              <SingleChartCard
                title="Solar Insolation"
                unit="MJ"
                latestValue={station.SolarInsolationMJ ?? 0}
                data={chartData}
                dataKey="SolarInsolationMJ"
                color="#facc15"
                kind="bar"
              />
            </div>
          )}
        </div>

        <div className="telemetry-footer">
          <span><BatteryCharging size={14} /> {station.BatteryVoltage ?? "--"} V</span>
          <span><Radio size={14} /> {station.SignalStrength ?? "--"} dBm</span>
          <span>SD: {station.SDcardStatus ?? "--"}</span>
          <span>{station.FirmwareVersion ?? "--"}</span>
        </div>
      </div>
    </aside>
  );
};
