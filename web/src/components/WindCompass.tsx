import React from "react";

interface WindCompassProps {
  directionDeg?: number;
  compassDir?: string;
  windSpeed?: number;
  beaufortScale?: number;
  beaufortDesc?: string;
}

export const WindCompass: React.FC<WindCompassProps> = ({
  directionDeg = 0,
  compassDir = "--",
  windSpeed,
  beaufortScale,
  beaufortDesc = "Unknown",
}) => {
  const safeDeg = Number.isFinite(directionDeg) ? directionDeg : 0;

  return (
    <div className="compass-card">
      <div className="compass-dial">
        <svg viewBox="0 0 120 120" className="compass-svg" aria-label={`Wind direction ${safeDeg} degrees ${compassDir}`}>
          <circle cx="60" cy="60" r="54" fill="none" stroke="rgba(148,163,184,0.28)" strokeWidth="2" />
          <circle
            cx="60"
            cy="60"
            r="44"
            fill="none"
            stroke="rgba(148,163,184,0.16)"
            strokeWidth="1"
            strokeDasharray="3 4"
          />
          <text x="60" y="15" textAnchor="middle" className="compass-cardinal">N</text>
          <text x="108" y="64" textAnchor="middle" className="compass-cardinal">E</text>
          <text x="60" y="113" textAnchor="middle" className="compass-cardinal">S</text>
          <text x="12" y="64" textAnchor="middle" className="compass-cardinal">W</text>

          <g
            style={{
              transform: `rotate(${safeDeg}deg)`,
              transformOrigin: "60px 60px",
              transition: "transform 0.7s cubic-bezier(0.22, 1, 0.36, 1)",
            }}
          >
            <polygon points="60,18 66,58 60,52 54,58" fill="#38bdf8" />
            <polygon points="60,102 65,62 60,68 55,62" fill="rgba(148,163,184,0.45)" />
            <circle cx="60" cy="60" r="6" fill="#0f172a" stroke="#38bdf8" strokeWidth="2.5" />
          </g>
        </svg>
      </div>

      <div className="compass-meta">
        <div className="compass-heading">Wind Compass</div>
        <div className="compass-speed">
          {windSpeed !== undefined ? `${windSpeed.toFixed(2)} m/s` : "--"}
        </div>
        <div className="compass-sub">
          <span>{compassDir}</span>
          <span>•</span>
          <span>{Math.round(safeDeg)}°</span>
        </div>
        <div className="compass-badge">
          {beaufortScale !== undefined ? `Bft ${beaufortScale} · ` : ""}
          {beaufortDesc}
        </div>
      </div>
    </div>
  );
};
