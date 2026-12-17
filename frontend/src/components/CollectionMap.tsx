import type { BinDetail, RouteCurrentResponse } from "../types/api";
import { statusColor } from "../utils/format";

interface CollectionMapProps {
  bins: BinDetail[];
  currentRoute: RouteCurrentResponse | null;
  selectedBinId: string | null;
  onSelectBin: (binId: string) => void;
}

export function CollectionMap({
  bins,
  currentRoute,
  selectedBinId,
  onSelectBin,
}: CollectionMapProps) {
  const width = 620;
  const height = 315;
  const pad = 48;

  const allPoints = [
    { id: "DEPOT", x: 0, y: 0 },
    ...bins.map((b) => ({ id: b.bin_id, x: b.location_x, y: b.location_y })),
  ];

  const xs = allPoints.map((p) => p.x);
  const ys = allPoints.map((p) => p.y);
  const minX = Math.min(...xs, -0.5);
  const maxX = Math.max(...xs, 4.0);
  const minY = Math.min(...ys, -2.5);
  const maxY = Math.max(...ys, 2.5);
  const spanX = Math.max(maxX - minX, 1);
  const spanY = Math.max(maxY - minY, 1);

  const project = (x: number, y: number) => {
    const px = pad + ((x - minX) / spanX) * (width - 2 * pad);
    const py = height - pad - ((y - minY) / spanY) * (height - 2 * pad);
    return { px, py };
  };

  const coordById = new Map<string, { px: number; py: number }>();
  coordById.set("DEPOT", project(0, 0));
  for (const b of bins) {
    coordById.set(b.bin_id, project(b.location_x, b.location_y));
  }

  const routeStops = currentRoute?.route ?? [];
  const visitIndexByBin = new Map<string, number>();
  if (routeStops.length >= 2) {
    routeStops.slice(1, -1).forEach((id, idx) => {
      visitIndexByBin.set(id, idx + 1);
    });
  }

  const depotPos = coordById.get("DEPOT")!;

  return (
    <div className="panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Interactive Collection Map</h2>
          <span className="panel-subtitle">
            Synthetic Local Coordinate Graph (km) — Not Road GPS
          </span>
        </div>
        {currentRoute && (
          <span className="pill ok">
            {currentRoute.visited_bins} / {bins.length} bins routed
          </span>
        )}
      </div>

      <svg
        className="map-svg"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="Collection route map"
      >
        <defs>
          <marker
            id="route-arrow"
            viewBox="0 0 10 10"
            refX="7"
            refY="5"
            markerWidth="6"
            markerHeight="6"
            orient="auto-start-reverse"
          >
            <path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="#15803d" />
          </marker>
        </defs>

        {/* Subtle coordinate grid */}
        {[0.25, 0.5, 0.75].map((f) => (
          <g key={f}>
            <line
              x1={pad}
              y1={pad + f * (height - 2 * pad)}
              x2={width - pad}
              y2={pad + f * (height - 2 * pad)}
              stroke="#e5ece5"
              strokeDasharray="4 4"
            />
            <line
              x1={pad + f * (width - 2 * pad)}
              y1={pad}
              x2={pad + f * (width - 2 * pad)}
              y2={height - pad}
              stroke="#e5ece5"
              strokeDasharray="4 4"
            />
          </g>
        ))}

        {/* Optimized ACO route segments */}
        {routeStops.length >= 2 &&
          routeStops.slice(0, -1).map((fromId, idx) => {
            const toId = routeStops[idx + 1];
            const from = coordById.get(fromId);
            const to = coordById.get(toId);
            if (!from || !to) return null;
            const isReturn = toId === "DEPOT";
            return (
              <line
                key={`${fromId}-${toId}-${idx}`}
                x1={from.px}
                y1={from.py}
                x2={to.px}
                y2={to.py}
                stroke={isReturn ? "#65a30d" : "#15803d"}
                strokeWidth={2.5}
                strokeDasharray={isReturn ? "6 4" : undefined}
                markerEnd="url(#route-arrow)"
              />
            );
          })}

        {/* Depot Marker */}
        <g transform={`translate(${depotPos.px}, ${depotPos.py})`}>
          <rect
            x={-11}
            y={-11}
            width={22}
            height={22}
            rx={5}
            fill="#14532d"
            stroke="#ffffff"
            strokeWidth={2}
          />
          <text
            x={0}
            y={4}
            textAnchor="middle"
            fontSize={10}
            fontWeight={700}
            fill="#ffffff"
          >
            D
          </text>
          <text
            x={0}
            y={23}
            textAnchor="middle"
            fontSize={11}
            fontWeight={700}
            fill="#142218"
          >
            DEPOT (0, 0)
          </text>
        </g>

        {/* Smart Bin Markers */}
        {bins.map((bin) => {
          const pos = coordById.get(bin.bin_id);
          if (!pos) return null;
          const color = statusColor(bin.status);
          const visitNum = visitIndexByBin.get(bin.bin_id);
          const isSelected = selectedBinId === bin.bin_id;
          const isPhysical = bin.source === "PHYSICAL";

          return (
            <g
              key={bin.bin_id}
              transform={`translate(${pos.px}, ${pos.py})`}
              onClick={() => onSelectBin(bin.bin_id)}
              style={{ cursor: "pointer" }}
            >
              {isSelected && (
                <circle r={20} fill="none" stroke="#15803d" strokeWidth={2} />
              )}
              {isPhysical ? (
                <polygon
                  points="0,-14 14,0 0,14 -14,0"
                  fill={color}
                  stroke="#142218"
                  strokeWidth={2}
                />
              ) : (
                <circle
                  r={12}
                  fill={color}
                  stroke="#ffffff"
                  strokeWidth={2}
                />
              )}
              {visitNum !== undefined && (
                <g transform="translate(12, -12)">
                  <circle r={9} fill="#142218" stroke="#ffffff" strokeWidth={1.5} />
                  <text
                    x={0}
                    y={3.5}
                    textAnchor="middle"
                    fontSize={10}
                    fontWeight={700}
                    fill="#ffffff"
                  >
                    {visitNum}
                  </text>
                </g>
              )}
              <text
                x={0}
                y={26}
                textAnchor="middle"
                fontSize={11}
                fontWeight={700}
                fill="#142218"
              >
                {bin.bin_id} ({isPhysical ? "PHY" : "SIM"})
              </text>
              <text
                x={0}
                y={38}
                textAnchor="middle"
                fontSize={10}
                fill="#526356"
              >
                {bin.current_fill_percent !== null
                  ? `${bin.current_fill_percent.toFixed(0)}%`
                  : bin.status}
              </text>
            </g>
          );
        })}
      </svg>

      <div className="map-legend">
        <span className="legend-item">
          <span className="dot" style={{ background: "#14532d", borderRadius: 2 }} />
          Depot
        </span>
        <span className="legend-item">
          ◆ Physical Bin (BIN_01)
        </span>
        <span className="legend-item">
          ● Simulated Bin
        </span>
        <span className="legend-item">
          <span className="dot" style={{ background: "#16a34a" }} />
          Low (&lt;40%)
        </span>
        <span className="legend-item">
          <span className="dot" style={{ background: "#d97706" }} />
          Medium (40–59%)
        </span>
        <span className="legend-item">
          <span className="dot" style={{ background: "#ea580c" }} />
          High (60–79%)
        </span>
        <span className="legend-item">
          <span className="dot" style={{ background: "#dc2626" }} />
          Critical (&ge;80%)
        </span>
        <span className="legend-item">
          <span className="dot" style={{ background: "#64748b" }} />
          Offline / Stale
        </span>
      </div>
    </div>
  );
}
