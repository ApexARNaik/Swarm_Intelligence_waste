"""FastAPI REST endpoints for health, bins, bin history, simulation, and collection (PRD Section 14)."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Body, Depends, Query, Request

from backend.ingestion.serial_worker import SerialIngestionWorker
from backend.models.records import (
    BinDetailResponse,
    BinHistoryResponse,
    BinsListResponse,
    GasBaselineRequest,
    GasBaselineResponse,
    HealthResponse,
)
from backend.optimization.service import (
    RouteComparisonResponse,
    RouteCurrentResponse,
    RouteOptimizeRequest,
    RoutingService,
)
from backend.services.telemetry import TelemetryService
from backend.simulation.simulator import (
    CollectionEventRequest,
    CollectionEventResponse,
    SimulatedBinState,
    SimulationBinPatch,
    SimulationResetRequest,
    SimulationScenarioRequest,
    SimulationStartRequest,
    SimulationStatusResponse,
    VirtualBinSimulator,
)

router = APIRouter(prefix="/api", tags=["telemetry"])


def get_telemetry_service(request: Request) -> TelemetryService:
    """Dependency providing the application-scoped TelemetryService."""
    return request.app.state.telemetry_service


def get_simulator(request: Request) -> VirtualBinSimulator:
    """Dependency providing the application-scoped VirtualBinSimulator."""
    return request.app.state.simulator


def get_serial_worker(request: Request) -> SerialIngestionWorker:
    """Dependency providing the application-scoped SerialIngestionWorker."""
    return request.app.state.serial_worker


def get_routing_service(request: Request) -> RoutingService:
    """Dependency providing the application-scoped RoutingService."""
    return request.app.state.routing_service


@router.get("/health", response_model=HealthResponse)
def get_health(
    service: TelemetryService = Depends(get_telemetry_service),
    simulator: VirtualBinSimulator = Depends(get_simulator),
    serial_worker: SerialIngestionWorker = Depends(get_serial_worker),
) -> HealthResponse:
    """Return backend, SQLite WAL, gateway, and simulator health status."""
    return service.get_health(
        simulator_running=simulator.get_status().running,
        serial_health=serial_worker.get_health(),
    )


@router.get("/bins", response_model=BinsListResponse)
def list_bins(
    service: TelemetryService = Depends(get_telemetry_service),
) -> BinsListResponse:
    """Return current states for all physical and simulated bins."""
    return service.list_bins()


@router.get("/bins/{bin_id}", response_model=BinDetailResponse)
def get_bin(
    bin_id: str,
    service: TelemetryService = Depends(get_telemetry_service),
) -> BinDetailResponse:
    """Return current state and data-quality metadata for a specific bin."""
    return service.get_bin(bin_id)


@router.get("/bin-history/{bin_id}", response_model=BinHistoryResponse)
def get_bin_history(
    bin_id: str,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    service: TelemetryService = Depends(get_telemetry_service),
) -> BinHistoryResponse:
    """Return paginated historical readings for a specific bin."""
    return service.get_bin_history(bin_id, limit=limit, offset=offset)


@router.get("/bins/{bin_id}/gas-baseline", response_model=GasBaselineResponse)
def get_bin_gas_baseline(
    bin_id: str,
    service: TelemetryService = Depends(get_telemetry_service),
) -> GasBaselineResponse:
    """Return persisted gas sensor baseline configuration and deviation."""
    return service.get_gas_baseline(bin_id)


@router.post("/bins/{bin_id}/gas-baseline", response_model=GasBaselineResponse)
def set_bin_gas_baseline(
    bin_id: str,
    payload: Optional[GasBaselineRequest] = Body(default=None),
    service: TelemetryService = Depends(get_telemetry_service),
) -> GasBaselineResponse:
    """Capture and persist a normal gas baseline for relative threshold alerts."""
    return service.set_gas_baseline(bin_id, payload)


@router.delete("/bins/{bin_id}/gas-baseline", response_model=GasBaselineResponse)
def clear_bin_gas_baseline(
    bin_id: str,
    service: TelemetryService = Depends(get_telemetry_service),
) -> GasBaselineResponse:
    """Clear persisted gas baseline and restore unconfigured state."""
    return service.clear_gas_baseline(bin_id)


@router.get("/simulation/status", response_model=SimulationStatusResponse)
def get_simulation_status(
    simulator: VirtualBinSimulator = Depends(get_simulator),
) -> SimulationStatusResponse:
    """Return virtual-bin simulator status and configured virtual bin states."""
    return simulator.get_status()


@router.post("/simulation/start", response_model=SimulationStatusResponse)
async def start_simulation(
    payload: Optional[SimulationStartRequest] = Body(default=None),
    simulator: VirtualBinSimulator = Depends(get_simulator),
) -> SimulationStatusResponse:
    """Start periodic virtual-bin telemetry generation."""
    interval = payload.update_interval_sec if payload is not None else None
    return await simulator.start(update_interval_sec=interval)


@router.post("/simulation/stop", response_model=SimulationStatusResponse)
async def stop_simulation(
    simulator: VirtualBinSimulator = Depends(get_simulator),
) -> SimulationStatusResponse:
    """Stop periodic virtual-bin telemetry generation."""
    return await simulator.stop()


@router.post("/simulation/reset", response_model=SimulationStatusResponse)
def reset_simulation(
    payload: Optional[SimulationResetRequest] = Body(default=None),
    simulator: VirtualBinSimulator = Depends(get_simulator),
) -> SimulationStatusResponse:
    """Reset virtual bins to default or scenario state with optional seed."""
    if payload is None:
        return simulator.reset()
    return simulator.reset(
        scenario=payload.scenario,
        seed=payload.seed,
        virtual_bin_count=payload.virtual_bin_count,
    )


@router.post("/simulation/scenario", response_model=SimulationStatusResponse)
def apply_simulation_scenario(
    payload: SimulationScenarioRequest,
    simulator: VirtualBinSimulator = Depends(get_simulator),
) -> SimulationStatusResponse:
    """Apply a predefined demonstration scenario to virtual bins."""
    return simulator.apply_scenario(payload.scenario)


@router.patch("/simulation/bins/{bin_id}", response_model=SimulatedBinState)
def patch_simulated_bin(
    bin_id: str,
    payload: SimulationBinPatch,
    simulator: VirtualBinSimulator = Depends(get_simulator),
) -> SimulatedBinState:
    """Adjust virtual bin properties (rejects BIN_01 / physical bins)."""
    return simulator.patch_bin(bin_id, payload)


@router.post("/collection/events", response_model=CollectionEventResponse)
def record_collection_event(
    payload: CollectionEventRequest,
    simulator: VirtualBinSimulator = Depends(get_simulator),
) -> CollectionEventResponse:
    """Record an operator-confirmed collection event (resets fill for simulated bins only)."""
    return simulator.collect_bin(
        payload.bin_id,
        route_id=payload.route_id,
        notes=payload.notes,
    )


@router.post("/route/optimize", response_model=RouteCurrentResponse)
def optimize_routes(
    payload: Optional[RouteOptimizeRequest] = Body(default=None),
    routing_service: RoutingService = Depends(get_routing_service),
) -> RouteCurrentResponse:
    """Recalculate ACO and baseline routes on the current snapshot immediately."""
    return routing_service.optimize_now(reason="operator_request", request=payload)


@router.get("/route/current", response_model=RouteCurrentResponse)
def get_current_route(
    routing_service: RoutingService = Depends(get_routing_service),
) -> RouteCurrentResponse:
    """Return the latest persisted ACO route and convergence metrics."""
    return routing_service.get_current_route()


@router.get("/route/comparison", response_model=RouteComparisonResponse)
def get_route_comparison(
    routing_service: RoutingService = Depends(get_routing_service),
) -> RouteComparisonResponse:
    """Return Fixed Order, Nearest Neighbor, and ACO metrics on identical snapshot."""
    return routing_service.get_route_comparison()
