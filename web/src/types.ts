export type StationStatus = "online" | "stale" | "offline" | "unknown";

export type MapMetric = "temperature" | "humidity" | "rain";

export interface StationReading {
  DeviceId: string;
  TimeStamp: string;
  RecordDate?: string;
  Latitude?: number;
  Longitude?: number;
  Temperature?: number;
  FeelsLike?: number;
  Humidity?: number;
  AtmPressure?: number;
  DewPoint?: number;
  HeatIndex?: number;
  WetBulbTemperature?: number;
  DeltaT?: number;
  Humidex?: number;
  VaporPressureDeficit?: number;
  AbsoluteHumidity?: number;
  AirDensity?: number;
  CloudBaseAltitude?: number;
  WindSpeed?: number;
  WindDirection?: number;
  CompassDirection?: string;
  WindBeaufortScale?: number;
  WindBeaufortDescription?: string;
  RainfallDaily?: number;
  RainfallHourly?: number;
  RainfallHourlyTotal?: number;
  RainfallWeekly?: number;
  RainIntensityCategory?: string;
  LightIntensity?: number;
  SolarInsolationMJ?: number;
  BatteryVoltage?: number;
  SignalStrength?: number;
  SDcardStatus?: string;
  FirmwareVersion?: string;
  PcbVersion?: string;
  Topic?: string;
  status?: StationStatus;
  ageMinutes?: number | null;
}

export interface LatestStationsResponse {
  generatedAtIst: string;
  summary: {
    totalStations: number;
    onlineStations: number;
    staleStations: number;
    offlineStations: number;
    activeRainStations: number;
    avgTemperature: number | null;
    minTemperature: number | null;
    maxTemperature: number | null;
    avgHumidity: number | null;
  };
  stations: StationReading[];
}

export interface StationReadingsResponse {
  deviceId: string;
  start: string;
  end: string;
  count: number;
  readings: StationReading[];
}
