"""Shared pytest fixtures using isolated temporary file-backed SQLite DBs."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings, load_bins_config, load_hardware_config
from backend.db.database import Database
from backend.main import create_app
from backend.services.telemetry import TelemetryService


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    """Provide isolated settings with temporary SQLite file and no hardware port."""
    db_file = tmp_path / "test_smart_waste.db"
    return Settings(
        app_env="test",
        database_path=str(db_file),
        serial_enabled=True,
        serial_port="",
        physical_stale_timeout_sec=30,
    )


@pytest.fixture()
def db(test_settings: Settings) -> Iterator[Database]:
    """Initialized file-backed SQLite Database with 5 default bins."""
    database = Database(test_settings.database_path)
    database.init_schema()
    bins_cfg = load_bins_config(test_settings)
    database.seed_default_bins(bins_cfg.bins)
    try:
        yield database
    finally:
        database.close()


@pytest.fixture()
def telemetry_service(db: Database, test_settings: Settings) -> TelemetryService:
    """TelemetryService wired to the isolated test DB."""
    return TelemetryService(
        db=db,
        settings=test_settings,
        bins_config=load_bins_config(test_settings),
        hardware_config=load_hardware_config(test_settings),
    )


@pytest.fixture()
def client(test_settings: Settings) -> Iterator[TestClient]:
    """FastAPI TestClient with active lifespan against temporary DB."""
    app = create_app(settings_override=test_settings)
    with TestClient(app) as test_client:
        yield test_client
