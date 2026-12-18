"""Dynamic routing orchestrator, snapshot persistence, and comparison service."""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field

from backend.config import BinsConfig, RoutingConfig, Settings
from backend.db.database import Database, from_utc_iso, utc_now
from backend.models.records import BinDetailResponse
from backend.models.telemetry import BinStatus, RouteAlgorithm, RouteResult
from backend.optimization.aco import (
    ACOTraceIteration,
    ConvergencePoint,
    OptimizationTrace,
    solve_aco,
    solve_sd_aco,
)
from backend.optimization.baseline import (
    solve_exact_enumeration,
    solve_fixed_order,
    solve_nearest_neighbor,
)
from backend.optimization.cost import GraphNode, RoutingGraph
from backend.services.telemetry import TelemetryService

logger = logging.getLogger(__name__)


class NoRouteAvailableError(Exception):
    """Raised when no persisted route exists yet."""


class ExcludedBinInfo(BaseModel):
    """Explains why a registered bin was excluded from the active route."""

    bin_id: str
    status: BinStatus
    reason: str


class RouteOptimizeRequest(BaseModel):
    """Optional overrides for POST /api/route/optimize."""

    model_config = ConfigDict(allow_inf_nan=False)

    seed: Optional[int] = None
    ants: Optional[int] = Field(default=None, ge=1, le=500)
    iterations: Optional[int] = Field(default=None, ge=1, le=2000)
    alpha: Optional[float] = Field(default=None, ge=0.0)
    beta: Optional[float] = Field(default=None, ge=0.0)
    evaporation_rho: Optional[float] = Field(default=None, gt=0.0, lt=1.0)
    tau_base: Optional[float] = Field(default=None, gt=0.0)
    lambda_sensor: Optional[float] = Field(default=None, ge=0.0)
    gamma: Optional[float] = Field(default=None, ge=0.0, le=5.0)


class RouteCurrentResponse(BaseModel):
    """Detailed ACO route response returned by /api/route/optimize and /api/route/current."""

    model_config = ConfigDict(allow_inf_nan=False)

    route_id: Optional[int] = None
    algorithm: RouteAlgorithm
    snapshot_id: str
    route: list[str]
    eligible_bins: int
    eligible_bin_ids: list[str]
    visited_bins: int
    distance_km: float
    estimated_time_min: float
    urgency_delay_score: float
    objective_cost: float
    computation_ms: float
    distance_basis: str
    created_at: datetime
    trigger_reason: str = "manual"
    candidate_routes_evaluated: int = 0
    sensor_attractions: dict[str, float] = Field(default_factory=dict)
    convergence_history: list[ConvergencePoint] = Field(default_factory=list)
    aco_trace: Optional[OptimizationTrace] = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    excluded_bins: list[ExcludedBinInfo] = Field(default_factory=list)


class RouteComparisonResponse(BaseModel):
    """Identical-snapshot comparison across Fixed Order, Nearest Neighbor, ACO, and SD-ACO."""

    snapshot_id: str
    created_at: datetime
    distance_basis: str
    eligible_bin_ids: list[str]
    excluded_bins: list[ExcludedBinInfo]
    algorithms: list[RouteResult]
    exact_optimal: Optional[RouteResult] = None
    all_bin_reference: Optional[RouteResult] = None
    candidate_routes_evaluated: int = 0
    sensor_attractions: dict[str, float] = Field(default_factory=dict)
    aco_convergence_history: list[ConvergencePoint] = Field(default_factory=list)
    sd_aco_convergence_history: list[ConvergencePoint] = Field(default_factory=list)
    aco_trace: Optional[OptimizationTrace] = None
    aco_parameters: dict[str, Any] = Field(default_factory=dict)
    sd_aco_parameters: dict[str, Any] = Field(default_factory=dict)


class RoutingService:
    """Thread-safe, debounced routing orchestrator backed by SQLite snapshots."""

    def __init__(
        self,
        *,
        db: Database,
        telemetry_service: TelemetryService,
        settings: Settings,
        bins_config: BinsConfig,
        routing_config: RoutingConfig,
    ) -> None:
        self.db = db
        self.telemetry_service = telemetry_service
        self.settings = settings
        self.bins_config = bins_config
        self.routing_config = routing_config

        self._run_lock = threading.Lock()
        self._debounce_lock = threading.Lock()
        self._debounce_timer: Optional[threading.Timer] = None
        self._pending_reason: Optional[str] = None
        self._last_optimized_mono: Optional[float] = None
        self._last_snapshot_summary: dict[str, tuple[bool, BinStatus, float]] = {}
        self._closed = False
        self.optimization_count: int = 0

    def _debounce_seconds(self) -> float:
        if self.settings.optimizer_debounce_sec is not None:
            return max(0.0, float(self.settings.optimizer_debounce_sec))
        return max(0.0, float(self.routing_config.dynamic_updates.debounce_sec))

    def _build_graph(self, bins: list[BinDetailResponse]) -> RoutingGraph:
        depot_cfg = self.bins_config.depot
        depot = GraphNode(
            node_id=str(depot_cfg.get("id", "DEPOT")),
            location_x=float(depot_cfg.get("location_x", 0.0)),
            location_y=float(depot_cfg.get("location_y", 0.0)),
        )
        bin_nodes = [
            GraphNode(
                node_id=b.bin_id,
                location_x=b.location_x,
                location_y=b.location_y,
            )
            for b in bins
        ]
        return RoutingGraph(
            depot=depot,
            bins=bin_nodes,
            graph_config=self.routing_config.graph,
        )

    def _cancel_pending_timer(self) -> None:
        with self._debounce_lock:
            if self._debounce_timer is not None:
                self._debounce_timer.cancel()
                self._debounce_timer = None
            self._pending_reason = None

    def shutdown(self) -> None:
        """Cancel any scheduled debounced optimization run."""
        self._closed = True
        self._cancel_pending_timer()

    def _has_material_change(
        self, bins: list[BinDetailResponse]
    ) -> tuple[bool, str]:
        """Detect PRD Section 12.7 triggers relative to last optimized snapshot."""
        if not self._last_snapshot_summary:
            return True, "initial_snapshot"

        delta_threshold = self.routing_config.dynamic_updates.material_priority_delta
        reasons: list[str] = []

        for b in bins:
            prev = self._last_snapshot_summary.get(b.bin_id)
            if prev is None:
                reasons.append(f"bin_added:{b.bin_id}")
                continue
            prev_eligible, prev_status, prev_priority = prev

            if b.eligible != prev_eligible:
                reasons.append(f"eligibility_changed:{b.bin_id}")
            if b.status == BinStatus.CRITICAL and prev_status != BinStatus.CRITICAL:
                reasons.append(f"critical_reached:{b.bin_id}")
            prev_offline = prev_status in (BinStatus.OFFLINE, BinStatus.STALE)
            curr_offline = b.status in (BinStatus.OFFLINE, BinStatus.STALE)
            if prev_offline != curr_offline:
                reasons.append(f"connectivity_changed:{b.bin_id}")
            if abs(b.priority - prev_priority) >= delta_threshold:
                reasons.append(f"priority_delta:{b.bin_id}")

        if reasons:
            return True, reasons[0]
        return False, ""

    def notify_state_change(
        self, reason: str, force: bool = False
    ) -> Optional[RouteCurrentResponse]:
        """Evaluate trigger conditions and run or debounce route recalculation."""
        if self._closed:
            return None
        bins_list = self.telemetry_service.list_bins().bins
        changed, detected_reason = self._has_material_change(bins_list)
        if not force and not changed:
            return None

        effective_reason = reason or detected_reason
        debounce_sec = self._debounce_seconds()
        now_mono = time.monotonic()

        with self._debounce_lock:
            if (
                not force
                and debounce_sec > 0.0
                and self._last_optimized_mono is not None
                and (now_mono - self._last_optimized_mono) < debounce_sec
            ):
                remaining = debounce_sec - (now_mono - self._last_optimized_mono)
                self._pending_reason = effective_reason
                if self._debounce_timer is None:
                    timer = threading.Timer(
                        max(0.01, remaining),
                        self._run_debounced,
                    )
                    timer.daemon = True
                    self._debounce_timer = timer
                    timer.start()
                logger.debug(
                    "Debounced route recalculation (reason=%s, delay=%.2fs)",
                    effective_reason,
                    remaining,
                )
                return None

        return self.optimize_now(reason=effective_reason)

    def _run_debounced(self) -> None:
        with self._debounce_lock:
            if self._closed:
                return
            reason = self._pending_reason or "debounced_update"
            self._debounce_timer = None
            self._pending_reason = None
        if self._closed:
            return
        try:
            self.optimize_now(reason=reason)
        except Exception:
            logger.exception("Debounced optimization run failed.")

    def optimize_now(
        self,
        *,
        reason: str = "manual",
        request: Optional[RouteOptimizeRequest] = None,
    ) -> RouteCurrentResponse:
        """Compute ACO and baseline routes on a locked snapshot and persist results."""
        self._cancel_pending_timer()

        with self._run_lock:
            now = utc_now()
            bins_list = self.telemetry_service.list_bins(now=now).bins
            graph = self._build_graph(bins_list)

            eligible_bins = [b for b in bins_list if b.eligible]
            eligible_ids = sorted(b.bin_id for b in eligible_bins)
            priorities = {b.bin_id: b.priority for b in eligible_bins}
            excluded_bins = [
                ExcludedBinInfo(
                    bin_id=b.bin_id,
                    status=b.status,
                    reason=b.exclusion_reason or f"Status {b.status.value}",
                )
                for b in bins_list
                if not b.eligible
            ]

            snapshot_id = f"snapshot-{uuid.uuid4().hex[:12]}"
            state_payload = {
                "trigger_reason": reason,
                "excluded_bins": [e.model_dump(mode="json") for e in excluded_bins],
                "bins": {
                    b.bin_id: {
                        "source": b.source.value,
                        "status": b.status.value,
                        "fill_percent": b.current_fill_percent,
                        "priority": b.priority,
                        "eligible": b.eligible,
                        "location_x": b.location_x,
                        "location_y": b.location_y,
                    }
                    for b in bins_list
                },
            }

            obj_cfg = self.routing_config.objective
            speed_kmh = self.routing_config.graph.demo_vehicle_speed_kmh
            distance_basis = self.routing_config.graph.distance_basis

            # 1. Fixed-Order baseline (also establishes shared D_ref)
            fixed_res = solve_fixed_order(
                graph=graph,
                eligible_ids=eligible_ids,
                priorities=priorities,
                snapshot_id=snapshot_id,
                objective_config=obj_cfg,
                vehicle_speed_kmh=speed_kmh,
                distance_basis=distance_basis,
            )
            d_ref = fixed_res.distance_km

            # 2. Nearest Neighbor baseline
            nn_res = solve_nearest_neighbor(
                graph=graph,
                eligible_ids=eligible_ids,
                priorities=priorities,
                snapshot_id=snapshot_id,
                reference_distance_km=d_ref,
                objective_config=obj_cfg,
                vehicle_speed_kmh=speed_kmh,
                distance_basis=distance_basis,
            )

            # 3. Original Priority-Aware ACO (preserved for baseline comparison)
            aco_out = solve_aco(
                graph=graph,
                eligible_ids=eligible_ids,
                priorities=priorities,
                snapshot_id=snapshot_id,
                reference_distance_km=d_ref,
                objective_config=obj_cfg,
                aco_config=self.routing_config.aco,
                vehicle_speed_kmh=speed_kmh,
                seed=request.seed if request else None,
                ants=request.ants if request else None,
                iterations=request.iterations if request else None,
                alpha=request.alpha if request else None,
                beta=request.beta if request else None,
                evaporation_rho=request.evaporation_rho if request else None,
                distance_basis=distance_basis,
            )

            # 4. Proposed Sensor-Driven Pheromone ACO (SD-ACO, active primary route)
            sd_aco_out = solve_sd_aco(
                graph=graph,
                eligible_ids=eligible_ids,
                priorities=priorities,
                snapshot_id=snapshot_id,
                reference_distance_km=d_ref,
                objective_config=obj_cfg,
                aco_config=self.routing_config.aco,
                sd_aco_config=self.routing_config.sd_aco,
                vehicle_speed_kmh=speed_kmh,
                seed=request.seed if request else None,
                ants=request.ants if request else None,
                iterations=request.iterations if request else None,
                alpha=request.alpha if request else None,
                beta=request.beta if request else None,
                evaporation_rho=request.evaporation_rho if request else None,
                tau_base=request.tau_base if request else None,
                lambda_sensor=request.lambda_sensor if request else None,
                gamma=request.gamma if request else None,
                distance_basis=distance_basis,
            )

            # 5. Exact permutation enumeration for small eligible sets (N <= 7)
            exact_res: Optional[RouteResult] = None
            if len(eligible_ids) <= 7:
                exact_res = solve_exact_enumeration(
                    graph=graph,
                    eligible_ids=eligible_ids,
                    priorities=priorities,
                    snapshot_id=snapshot_id,
                    reference_distance_km=d_ref,
                    objective_config=obj_cfg,
                    vehicle_speed_kmh=speed_kmh,
                    distance_basis=distance_basis,
                )

            # 6. Conventional All-Bin Fixed Route (clearly separated from fair benchmark)
            all_ids = sorted(b.bin_id for b in bins_list)
            all_priorities = {b.bin_id: b.priority for b in bins_list}
            all_bin_ref = solve_fixed_order(
                graph=graph,
                eligible_ids=all_ids,
                priorities=all_priorities,
                snapshot_id=snapshot_id,
                objective_config=obj_cfg,
                vehicle_speed_kmh=speed_kmh,
                distance_basis=distance_basis,
                algorithm=RouteAlgorithm.ALL_BIN_FIXED,
                reference_distance_km=d_ref if d_ref > 0 else None,
            )

            # Persist snapshot and all route results atomically per table
            self.db.save_route_snapshot(
                snapshot_id=snapshot_id,
                eligible_bins=eligible_ids,
                state_payload=state_payload,
                distance_matrix_version="v1",
                created_at=now,
            )

            for res in (fixed_res, nn_res, all_bin_ref):
                self.db.save_route(
                    snapshot_id=snapshot_id,
                    algorithm=res.algorithm.value,
                    route=res.route,
                    distance=res.distance_km,
                    distance_basis=res.distance_basis,
                    estimated_time=res.estimated_time_min,
                    urgency_delay_score=res.urgency_delay_score,
                    objective_cost=res.objective_cost,
                    computation_ms=res.computation_ms,
                    parameters={"trigger_reason": reason},
                    created_at=now,
                )

            if exact_res is not None:
                self.db.save_route(
                    snapshot_id=snapshot_id,
                    algorithm=exact_res.algorithm.value,
                    route=exact_res.route,
                    distance=exact_res.distance_km,
                    distance_basis=exact_res.distance_basis,
                    estimated_time=exact_res.estimated_time_min,
                    urgency_delay_score=exact_res.urgency_delay_score,
                    objective_cost=exact_res.objective_cost,
                    computation_ms=exact_res.computation_ms,
                    parameters={"max_bins": 7},
                    created_at=now,
                )

            orig_aco_meta = {
                "params": aco_out.parameters,
                "trigger_reason": reason,
                "candidate_routes_evaluated": aco_out.trace.candidate_routes_evaluated,
                "convergence_history": [
                    pt.model_dump(mode="json") for pt in aco_out.convergence_history
                ],
                "excluded_bins": [e.model_dump(mode="json") for e in excluded_bins],
                "eligible_bin_ids": eligible_ids,
            }
            self.db.save_route(
                snapshot_id=snapshot_id,
                algorithm=RouteAlgorithm.ACO.value,
                route=aco_out.result.route,
                distance=aco_out.result.distance_km,
                distance_basis=aco_out.result.distance_basis,
                estimated_time=aco_out.result.estimated_time_min,
                urgency_delay_score=aco_out.result.urgency_delay_score,
                objective_cost=aco_out.result.objective_cost,
                computation_ms=aco_out.result.computation_ms,
                parameters=orig_aco_meta,
                created_at=now,
            )

            all_bin_attractions = {
                b.bin_id: b.sensor_attraction for b in bins_list
            }
            sd_aco_meta = {
                "params": sd_aco_out.parameters,
                "trigger_reason": reason,
                "candidate_routes_evaluated": sd_aco_out.trace.candidate_routes_evaluated,
                "sensor_attractions": all_bin_attractions,
                "convergence_history": [
                    pt.model_dump(mode="json") for pt in sd_aco_out.convergence_history
                ],
                "aco_trace": sd_aco_out.trace.model_dump(mode="json"),
                "excluded_bins": [e.model_dump(mode="json") for e in excluded_bins],
                "eligible_bin_ids": eligible_ids,
            }
            sd_route_id = self.db.save_route(
                snapshot_id=snapshot_id,
                algorithm=RouteAlgorithm.SD_ACO.value,
                route=sd_aco_out.result.route,
                distance=sd_aco_out.result.distance_km,
                distance_basis=sd_aco_out.result.distance_basis,
                estimated_time=sd_aco_out.result.estimated_time_min,
                urgency_delay_score=sd_aco_out.result.urgency_delay_score,
                objective_cost=sd_aco_out.result.objective_cost,
                computation_ms=sd_aco_out.result.computation_ms,
                parameters=sd_aco_meta,
                created_at=now,
            )

            self._last_snapshot_summary = {
                b.bin_id: (b.eligible, b.status, b.priority) for b in bins_list
            }
            self._last_optimized_mono = time.monotonic()
            self.optimization_count += 1

            logger.info(
                "Optimized snapshot %s (reason=%s, eligible=%d, sd_aco_dist=%.3f km, sd_aco_cost=%.4f, ms=%.2f)",
                snapshot_id,
                reason,
                len(eligible_ids),
                sd_aco_out.result.distance_km,
                sd_aco_out.result.objective_cost,
                sd_aco_out.result.computation_ms,
            )

            return RouteCurrentResponse(
                route_id=sd_route_id,
                algorithm=sd_aco_out.result.algorithm,
                snapshot_id=snapshot_id,
                route=sd_aco_out.result.route,
                eligible_bins=sd_aco_out.result.eligible_bins,
                eligible_bin_ids=eligible_ids,
                visited_bins=sd_aco_out.result.visited_bins,
                distance_km=sd_aco_out.result.distance_km,
                estimated_time_min=sd_aco_out.result.estimated_time_min,
                urgency_delay_score=sd_aco_out.result.urgency_delay_score,
                objective_cost=sd_aco_out.result.objective_cost,
                computation_ms=sd_aco_out.result.computation_ms,
                distance_basis=sd_aco_out.result.distance_basis,
                created_at=now,
                trigger_reason=reason,
                candidate_routes_evaluated=sd_aco_out.trace.candidate_routes_evaluated,
                sensor_attractions=all_bin_attractions,
                convergence_history=sd_aco_out.convergence_history,
                aco_trace=sd_aco_out.trace,
                parameters=sd_aco_out.parameters,
                excluded_bins=excluded_bins,
            )

    def get_current_route(self) -> RouteCurrentResponse:
        """Return latest persisted SD-ACO (or fallback ACO) route without mutating timestamp."""
        row = self.db.get_latest_route(algorithm=RouteAlgorithm.SD_ACO.value)
        if row is None:
            row = self.db.get_latest_route(algorithm=RouteAlgorithm.ACO.value)
        if row is None:
            raise NoRouteAvailableError(
                "No route has been computed yet. Call POST /api/route/optimize first."
            )

        snap = self.db.get_route_snapshot(row["snapshot_id"])
        eligible_ids = (
            json.loads(snap["eligible_bins_json"]) if snap is not None else []
        )
        param_meta = json.loads(row["parameter_json"] or "{}")
        convergence = [
            ConvergencePoint.model_validate(pt)
            for pt in param_meta.get("convergence_history", [])
        ]
        trace_raw = param_meta.get("aco_trace")
        aco_trace = (
            OptimizationTrace.model_validate(trace_raw)
            if trace_raw is not None
            else None
        )
        excluded = [
            ExcludedBinInfo.model_validate(item)
            for item in param_meta.get("excluded_bins", [])
        ]

        return RouteCurrentResponse(
            route_id=int(row["route_id"]),
            algorithm=RouteAlgorithm(row["algorithm"]),
            snapshot_id=row["snapshot_id"],
            route=json.loads(row["route_json"]),
            eligible_bins=len(eligible_ids),
            eligible_bin_ids=eligible_ids,
            visited_bins=max(0, len(json.loads(row["route_json"])) - 2)
            if json.loads(row["route_json"])
            else 0,
            distance_km=float(row["distance"]),
            estimated_time_min=float(row["estimated_time"]),
            urgency_delay_score=float(row["urgency_delay_score"]),
            objective_cost=float(row["objective_cost"]),
            computation_ms=float(row["computation_ms"]),
            distance_basis=row["distance_basis"],
            created_at=from_utc_iso(row["created_at"]),  # type: ignore[arg-type]
            trigger_reason=param_meta.get("trigger_reason", "manual"),
            candidate_routes_evaluated=int(
                param_meta.get("candidate_routes_evaluated", 0)
            ),
            sensor_attractions={
                str(k): float(v)
                for k, v in (param_meta.get("sensor_attractions") or {}).items()
            },
            convergence_history=convergence,
            aco_trace=aco_trace,
            parameters=param_meta.get("params", {}),
            excluded_bins=excluded,
        )

    def get_route_comparison(self) -> RouteComparisonResponse:
        """Return Fixed Order, Nearest Neighbor, ACO, and SD-ACO metrics from identical snapshot."""
        current = self.get_current_route()
        snapshot_id = current.snapshot_id
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM routes WHERE snapshot_id = ? ORDER BY route_id ASC;",
                (snapshot_id,),
            ).fetchall()

        by_algo: dict[str, RouteResult] = {}
        orig_aco_conv: list[ConvergencePoint] = []
        orig_aco_params: dict[str, Any] = {}

        for r in rows:
            route_stops = json.loads(r["route_json"])
            visited = max(0, len(route_stops) - 2) if route_stops else 0
            algo = RouteAlgorithm(r["algorithm"])
            if algo == RouteAlgorithm.ACO:
                meta = json.loads(r["parameter_json"] or "{}")
                orig_aco_conv = [
                    ConvergencePoint.model_validate(pt)
                    for pt in meta.get("convergence_history", [])
                ]
                orig_aco_params = meta.get("params", {})

            by_algo[algo.value] = RouteResult(
                algorithm=algo,
                snapshot_id=snapshot_id,
                route=route_stops,
                eligible_bins=visited if algo == RouteAlgorithm.ALL_BIN_FIXED else current.eligible_bins,
                visited_bins=visited,
                distance_km=float(r["distance"]),
                estimated_time_min=float(r["estimated_time"]),
                urgency_delay_score=float(r["urgency_delay_score"]),
                objective_cost=float(r["objective_cost"]),
                computation_ms=float(r["computation_ms"]),
                distance_basis=r["distance_basis"],
                created_at=from_utc_iso(r["created_at"]),  # type: ignore[arg-type]
            )

        fair_algorithms = [
            by_algo[name]
            for name in (
                RouteAlgorithm.FIXED_ORDER.value,
                RouteAlgorithm.NEAREST_NEIGHBOR.value,
                RouteAlgorithm.ACO.value,
                RouteAlgorithm.SD_ACO.value,
            )
            if name in by_algo
        ]

        return RouteComparisonResponse(
            snapshot_id=snapshot_id,
            created_at=current.created_at,
            distance_basis=current.distance_basis,
            eligible_bin_ids=current.eligible_bin_ids,
            excluded_bins=current.excluded_bins,
            algorithms=fair_algorithms,
            exact_optimal=by_algo.get(RouteAlgorithm.EXACT_OPTIMAL.value),
            all_bin_reference=by_algo.get(RouteAlgorithm.ALL_BIN_FIXED.value),
            candidate_routes_evaluated=current.candidate_routes_evaluated,
            sensor_attractions=current.sensor_attractions,
            aco_convergence_history=orig_aco_conv or current.convergence_history,
            sd_aco_convergence_history=current.convergence_history,
            aco_trace=current.aco_trace,
            aco_parameters=orig_aco_params,
            sd_aco_parameters=current.parameters,
        )
