"""The whole way through the app, as an engineer with new plant files takes it."""

from dataclasses import asdict

import pandas as pd

from app.jobs.queue import run_worker
from app.simulator.export import write_files
from app.simulator.plant import simulate

from .api.conftest import database, engineer  # noqa: F401


def overlap(one: dict, start: pd.Timestamp, end: pd.Timestamp) -> bool:
    return pd.Timestamp(one["start"]) < end and pd.Timestamp(one["end"]) > start


def test_from_plant_files_to_a_report(engineer, tmp_path):  # noqa: F811
    plant = simulate(3)
    column = engineer.ok("POST", f"/sites/{engineer.site_id}/columns", json=asdict(plant.column))
    engineer.column_id = column["id"]
    path = f"/columns/{column['id']}"

    for kind, file in write_files(plant, tmp_path).items():
        engineer.upload(kind, file)
    assert engineer.ok("GET", path)["setup"]["files_pending"] == 4
    run_worker(wait=False)
    files = engineer.ok("GET", f"{path}/files")
    assert {file["status"] for file in files} == {"imported"}, [file["error"] for file in files]
    assert {file["report"]["rejected_times"] for file in files} == {0}
    assert len(engineer.ok("GET", f"{path}/events")) == len(plant.events)

    tags = engineer.ok("GET", f"{path}/tags")["tags"]
    suggested = {tag["name"]: (tag["suggestion"]["meaning"], tag["suggestion"]["unit"]) for tag in tags}
    assert suggested == plant.mapping
    items = [{"tag_id": tag["id"]} | {k: tag["suggestion"][k] for k in ("meaning", "unit")} for tag in tags]
    engineer.ok("PUT", f"{path}/mapping", json={"items": items})
    assert engineer.ok("GET", path)["setup"]["can_analyze"]

    run = engineer.analyze()
    assert run["status"] == "done", run["error"]
    deviations = engineer.ok("GET", f"/runs/{run['id']}/deviations")
    first = deviations[0]
    assert first["level"] == "investigate"
    assert any(overlap(first, problem.start, problem.end) for problem in plant.answer_key)
    shutdowns = [event for event in plant.events if event.type == "shutdown"]
    periods = engineer.ok("GET", f"/runs/{run['id']}/periods")["periods"]
    assert shutdowns
    assert not any(overlap(period, event.start, event.end) for period in periods for event in shutdowns)

    open_before = engineer.ok("GET", path)["open_deviations"]
    conclusion = {"conclusion": "useful", "comment": "Reflux was above its target.", "minutes_spent": 45}
    engineer.ok("PUT", f"/deviations/{first['id']}/review", json=conclusion)
    assert engineer.ok("GET", path)["open_deviations"] == open_before - 1

    report = engineer.client.get(f"/api/deviations/{first['id']}/report").text
    assert conclusion["comment"] in report
    assert plant.column.name in report
    assert all(file["sha256"] in report for file in files)
