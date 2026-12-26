from dataclasses import replace

import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.config import get_settings
from app.db.models import AnalysisRun, ColumnUnit, DataFile
from app.main import app
from app.services import demo
from app.services.demo import add_simulated_column
from app.simulator.plant import simulate

from .conftest import Person


def two_months():
    """The start of the demo plant, with its first steam problem. test_workflow.py uses all six months."""
    plant = simulate()
    end = plant.readings.index[0] + pd.Timedelta(days=60)
    lab = plant.lab[plant.lab["sample_time"] < end]
    return replace(plant, readings=plant.readings[plant.readings.index < end], lab=lab)


def test_the_demo_is_ready_after_setup_and_a_repeat_adds_nothing(db, monkeypatch):
    monkeypatch.setattr(demo, "simulate", two_months)
    add_simulated_column()
    settings = get_settings()
    person = Person(TestClient(app), user=None)
    person.ok("POST", "/auth/login", json={"email": settings.demo_email, "password": settings.demo_password})
    [site] = person.ok("GET", "/sites")
    [column] = site["columns"]
    assert column["data_note"] == "Simulated data"
    assert column["setup"]["can_analyze"]
    assert column["deviations"] > 0
    run = person.ok("GET", f"/runs/{column['latest_run_id']}")
    assert "This is simulated data. It does not prove accuracy or savings." in run["summary"]["limits"]

    def rows():
        return [
            db.scalar(select(func.count()).select_from(table).where(table.column_id == column["id"]))
            for table in (DataFile, AnalysisRun)
        ] + [db.scalar(select(func.count()).select_from(ColumnUnit).where(ColumnUnit.site_id == site["id"]))]

    before = rows()
    add_simulated_column()
    assert rows() == before == [4, 1, 1]
