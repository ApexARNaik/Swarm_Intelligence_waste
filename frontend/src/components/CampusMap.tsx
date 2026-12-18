import { useState } from "react";
import { RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import type { BinDetail, RouteCurrentResponse } from "../types/api";
import { formatNumber, statusColor } from "../utils/format";

interface CampusMapProps {
  bins: BinDetail[];
  currentRoute: RouteCurrentResponse | null;
  selectedBinId: string | null;
  onSelectBin: (binId: string) => void;
}

export function CampusMap({
  bins,
  currentRoute,
  selectedBinId,
  onSelectBin,
}: CampusMapProps) {
  const [zoom, setZoom] = useState<number>(1);
  const [hoveredId, setHoveredId] = useState<string | null>(null);

  const width = 680;
  const height = 380;
  const pad = 56;

  const allPoints = [
    { id: "DEPOT", x: 0, y: 0 },
    ...bins.map((b) => ({ id: b.bin_id, x: b.location_x, y: b.location_y })),
  ];

  const xs = allPoints.map((p) => p.x);
  const ys = allPoints.map((p) => p.y);
  const minX = Math.min(...xs, -0.6);
  const maxX = Math.max(...xs, 4.1);
  const minY = Math.min(...ys, -2.5);
  const maxY = Math.max(...ys, 2.6);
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
  const inspectedBin =
    bins.find((b) => b.bin_id === (hoveredId ?? selectedBinId)) ?? null;

  // Zoom around map center
  const vw = width / zoom;
  const vh = height / zoom;
  const vx = (width - vw) / 2;
  const vy = (height - vh) / 2;

  return (
    <div className="panel map-panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Campus Collection Network</h2>
          <span className="panel-subtitle">
            Illustrative campus layout · Straight-line graph distances (not road GPS)
          </span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <button
            type="button"
            className="btn btn-icon"
            aria-label="Zoom in map"
            onClick={() => setZoom((z) => Math.min(2.0, Number((z + 0.25).toFixed(2))))}
          >
            <ZoomIn size={14} />
          </button>
          <button
            type="button"
            className="btn btn-icon"
            aria-label="Zoom out map"
            onClick={() => setZoom((z) => Math.max(0.85, Number((z - 0.25).toFixed(2))))}
          >
            <ZoomOut size={14} />
          </button>
          <button
            type="button"
            className="btn btn-icon"
            aria-label="Reset map view"
            onClick={() => setZoom(1)}
          >
            <RotateCcw size={14} />
          </button>
        </div>
      </div>

      <div style={{ position: "relative" }}>
        <svg
          className="campus-svg"
          viewBox={`${vx} ${vy} ${vw} ${vh}`}
          role="img"
          aria-label="Campus waste collection map"
        >
          <defs>
            <marker
              id="campus-route-arrow"
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#15803d" />
            </marker>
            <marker
              id="campus-return-arrow"
              viewBox="0 0 10 10"
              refX="8"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#65a30d" />
            </marker>
          </defs>

          {/* Soft Campus Grounds */}
          <rect x={0} y={0} width={width} height={height} fill="#f2f6f2" />

          {/* Green Spaces & Campus Lawns */}
          <ellipse cx={335} cy={175} rx={130} ry={66} fill="#e0efe1" />
          <ellipse cx={545} cy={88} rx={82} ry={52} fill="#e3f1e4" />
          <ellipse cx={160} cy={295} rx={95} ry={48} fill="#e3f1e4" />

          {/* Decorative Campus Pathways & Roads (visual backdrop only) */}
          <g fill="none" stroke="#e3e9e3" strokeLinecap="round">
            <path d="M 40 205 Q 250 185 455 188 T 650 158" strokeWidth={16} />
            <path d="M 110 345 Q 190 210 295 75" strokeWidth={12} />
            <path d="M 445 335 Q 485 210 535 72" strokeWidth={12} />
          </g>
          <g fill="none" stroke="#f7faf7" strokeDasharray="6 6" strokeWidth={1.5}>
            <path d="M 40 205 Q 250 185 455 188 T 650 158" />
          </g>

          {/* Stylized Campus Buildings */}
          <g fill="#e6ece6" stroke="#d1dcd2" strokeWidth={1.2}>
            <rect x={65} y={145} width={64} height={36} rx={5} />
            <rect x={225} y={108} width={68} height={34} rx={5} />
            <rect x={365} y={55} width={86} height={38} rx={5} />
            <rect x={525} y={135} width={76} height={42} rx={5} />
            <rect x={425} y={265} width={88} height={38} rx={5} />
            <rect x={165} y={272} width={74} height={34} rx={5} />
          </g>
          <g fill="#738477" fontSize={9.5} fontWeight={600} textAnchor="middle">
            <text x={97} y={167}>Depot Yard</text>
            <text x={259} y={129}>Engg. Block</text>
            <text x={408} y={78}>North Quad</text>
            <text x={563} y={160}>Library</text>
            <text x={469} y={288}>Cafeteria</text>
            <text x={202} y={293}>Hostel Gate</text>
          </g>

          {/* Actual Routing Graph Edges (matches backend synthetic distances) */}
          {routeStops.length >= 2 &&
            routeStops.slice(0, -1).map((fromId, idx) => {
              const toId = routeStops[idx + 1];
              const from = coordById.get(fromId);
              const to = coordById.get(toId);
              if (!from || !to) return null;
              const isReturn = toId === "DEPOT";

              // Shorten line endpoint slightly so arrows stop cleanly outside marker
              const dx = to.px - from.px;
              const dy = to.py - from.py;
              const len = Math.hypot(dx, dy) || 1;
              const ux = dx / len;
              const uy = dy / len;
              const x1 = from.px + ux * 16;
              const y1 = from.py + uy * 16;
              const x2 = to.px - ux * 18;
              const y2 = to.py - uy * 18;

              return (
                <g key={`${fromId}-${toId}-${idx}`}>
                  <line
                    x1={x1}
                    y1={y1}
                    x2={x2}
                    y2={y2}
                    stroke={isReturn ? "#65a30d" : "#15803d"}
                    strokeWidth={3}
                    strokeDasharray={isReturn ? "7 5" : undefined}
                    markerEnd={
                      isReturn
                        ? "url(#campus-return-arrow)"
                        : "url(#campus-route-arrow)"
                    }
                  />
                </g>
              );
            })}

          {/* Depot Hub Icon */}
          <g transform={`translate(${depotPos.px}, ${depotPos.py})`}>
            <circle r={18} fill="#dcfce7" stroke="#15803d" strokeWidth={2} />
            {/* Stylized Warehouse / Hub Icon */}
            <path
              d="M -9 4 L -9 -3 L 0 -9 L 9 -3 L 9 4 Z"
              fill="#15803d"
            />
            <rect x={-3} y={-1} width={6} height={5} fill="#ffffff" />
            <text
              x={0}
              y={30}
              textAnchor="middle"
              fontSize={10.5}
              fontWeight={700}
              fill="#142218"
            >
              DEPOT
            </text>
          </g>

          {/* Waste Bin Markers */}
          {bins.map((bin) => {
            const pos = coordById.get(bin.bin_id);
            if (!pos) return null;
            const color = statusColor(bin.status);
            const visitNum = visitIndexByBin.get(bin.bin_id);
            const isSelected = selectedBinId === bin.bin_id;
            const isHovered = hoveredId === bin.bin_id;
            const isPhysical = bin.source === "PHYSICAL";

            return (
              <g
                key={bin.bin_id}
                transform={`translate(${pos.px}, ${pos.py})`}
                onClick={() => onSelectBin(bin.bin_id)}
                onMouseEnter={() => setHoveredId(bin.bin_id)}
                onMouseLeave={() => setHoveredId(null)}
                style={{ cursor: "pointer" }}
              >
                {(isSelected || isHovered) && (
                  <circle
                    r={22}
                    fill="rgba(21, 128, 61, 0.1)"
                    stroke="#15803d"
                    strokeWidth={1.8}
                  />
                )}

                {/* Marker container: distinct outline for Physical node */}
                <circle
                  r={15}
                  fill="#ffffff"
                  stroke={isPhysical ? "#142218" : color}
                  strokeWidth={isPhysical ? 2.6 : 2}
                />

                {/* Stylized Waste Bin Icon */}
                <g transform="translate(0, 1)">
                  <rect x={-6} y={-5} width={12} height={11} rx={2} fill={color} />
                  <rect x={-7.5} y={-8} width={15} height={2.5} rx={1} fill={color} />
                  <rect x={-2.5} y={-10} width={5} height={2} rx={0.8} fill={color} />
                  <line x1={-2.2} y1={-3} x2={-2.2} y2={3.5} stroke="#ffffff" strokeWidth={1.1} />
                  <line x1={2.2} y1={-3} x2={2.2} y2={3.5} stroke="#ffffff" strokeWidth={1.1} />
                </g>

                {/* Numbered Route Sequence Badge */}
                {visitNum !== undefined && (
                  <g transform="translate(13, -13)">
                    <circle r={9.5} fill="#142218" stroke="#ffffff" strokeWidth={1.6} />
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

                {/* Source & Fill Caption */}
                <text
                  x={0}
                  y={27}
                  textAnchor="middle"
                  fontSize={10.5}
                  fontWeight={700}
                  fill="#142218"
                >
                  {bin.bin_id} · {isPhysical ? "PHY" : "SIM"}
                </text>
                <text
                  x={0}
                  y={38}
                  textAnchor="middle"
                  fontSize={9.5}
                  fontWeight={600}
                  fill={color}
                >
                  {bin.current_fill_percent !== null
                    ? `${bin.current_fill_percent.toFixed(0)}%`
                    : bin.status}
                </text>
              </g>
            );
          })}
        </svg>

        {inspectedBin && (
          <div className="map-inspector" aria-label="Selected bin details">
            <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
              <strong>{inspectedBin.bin_id}</strong>
              <span className={`source-tag ${inspectedBin.source}`}>
                {inspectedBin.source === "PHYSICAL" ? "Physical" : "Virtual"}
              </span>
            </div>
            <div className="map-inspector-grid">
              <span>Fill: {formatNumber(inspectedBin.current_fill_percent, 1, "%")}</span>
              <span>Status: {inspectedBin.status}</span>
              <span>Gas: {inspectedBin.gas_status_label}</span>
              <span>Priority: {inspectedBin.priority.toFixed(2)}</span>
            </div>
          </div>
        )}
      </div>

      <div className="map-legend">
        <span className="legend-item">
          <span className="dot" style={{ background: "#15803d" }} />
          Active Route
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
