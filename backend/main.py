"""FastAPI application factory, lifespan wiring, CORS, and error handling."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.api.routes import router as api_router
from backend.config import (
    Settings,
    configure_logging,
    ensure_data_dir,
    get_settings,
    load_bins_config,
    load_hardware_config,
    load_routing_config,
    load_scenarios_config,
)
from backend.db.database import (
    BinNotFoundError,
    Database,
    DuplicatePacketError,
    SourceMismatchError,
)
from backend.ingestion.serial_worker import SerialIngestionWorker
from backend.optimization.service import NoRouteAvailableError, RoutingService
from backend.services.telemetry import BaselineCaptureError, TelemetryService
from backend.simulation.simulator import ScenarioNotFoundError, VirtualBinSimulator

logger = logging.getLogger(__name__)


def create_app(settings_override: Optional[Settings] = None) -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = settings_override or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        db_path = ensure_data_dir(settings)
        bins_config = load_bins_config(settings)
        hardware_config = load_hardware_config(settings)
        scenarios_config = load_scenarios_config(settings)
        routing_config = load_routing_config(settings)

        db = Database(db_path)
        db.init_schema()
        db.seed_default_bins(bins_config.bins)

        telemetry_service = TelemetryService(
            db=db,
            settings=settings,
            bins_config=bins_config,
            hardware_config=hardware_config,
            attraction_gamma=routing_config.sd_aco.gamma,
        )
        routing_service = RoutingService(
            db=db,
            telemetry_service=telemetry_service,
            settings=settings,
            bins_config=bins_config,
            routing_config=routing_config,
        )
        telemetry_service.on_state_change = routing_service.notify_state_change

        simulator = VirtualBinSimulator(
            db=db,
            telemetry_service=telemetry_service,
            settings=settings,
            bins_config=bins_config,
            scenarios_config=scenarios_config,
        )
        serial_worker = SerialIngestionWorker(
            telemetry_service=telemetry_service,
            db=db,
            settings=settings,
        )

        application.state.settings = settings
        application.state.db = db
        application.state.bins_config = bins_config
        application.state.hardware_config = hardware_config
        application.state.scenarios_config = scenarios_config
        application.state.routing_config = routing_config
        application.state.telemetry_service = telemetry_service
        application.state.routing_service = routing_service
        application.state.simulator = simulator
        application.state.serial_worker = serial_worker

        serial_worker.start()
        if settings.simulation_enabled and settings.simulation_auto_start:
            await simulator.start()

        logger.info(
            "Backend initialized (db=%s, journal_mode=%s, bins=%d, virtual_bins=%d, serial_status=%s)",
            db.db_path,
            db.get_journal_mode(),
            len(db.list_bin_rows()),
            simulator.virtual_bin_count,
            serial_worker.get_health().status,
        )
        try:
            yield
        finally:
            serial_worker.stop()
            await simulator.stop()
            routing_service.shutdown()
            db.close()
            logger.info("Backend shutdown complete.")

    application = FastAPI(
        title="Swarm Intelligence Smart Waste Collection API",
        version="0.1.0",
        description="Hybrid physical (ESP32/LoRa/ESP8266) and simulated smart waste backend.",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @application.exception_handler(BinNotFoundError)
    async def handle_bin_not_found(
        _request: Request, exc: BinNotFoundError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"error": "bin_not_found", "detail": str(exc)},
        )

    @application.exception_handler(ScenarioNotFoundError)
    async def handle_scenario_not_found(
        _request: Request, exc: ScenarioNotFoundError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"error": "scenario_not_found", "detail": str(exc)},
        )

    @application.exception_handler(NoRouteAvailableError)
    async def handle_no_route_available(
        _request: Request, exc: NoRouteAvailableError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"error": "no_route_available", "detail": str(exc)},
        )

    @application.exception_handler(BaselineCaptureError)
    async def handle_baseline_capture_error(
        _request: Request, exc: BaselineCaptureError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"error": "baseline_capture_unavailable", "detail": str(exc)},
        )

    @application.exception_handler(SourceMismatchError)
    async def handle_source_mismatch(
        _request: Request, exc: SourceMismatchError
    ) -> JSONResponse:
        logger.warning("Source isolation rejection: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"error": "source_isolation_violation", "detail": str(exc)},
        )

    @application.exception_handler(DuplicatePacketError)
    async def handle_duplicate_packet(
        _request: Request, exc: DuplicatePacketError
    ) -> JSONResponse:
        logger.info("Duplicate physical packet ignored: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"error": "duplicate_packet", "detail": str(exc)},
        )

    @application.exception_handler(RequestValidationError)
    async def handle_request_validation(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"error": "validation_error", "detail": exc.errors()},
        )

    @application.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "internal_server_error",
                "detail": "An unexpected internal error occurred.",
            },
        )

    application.include_router(api_router)
    return application


app = create_app()
