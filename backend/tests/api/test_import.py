from io import BytesIO
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update

from app.config import get_settings
from app.db.models import DataFile, PlantEvent, Reading, Tag
from app.jobs.queue import enqueue, queue, run_worker
from app.jobs.tasks import recover_stopped_jobs
from app.main import app
from app.services import files

from .conftest import Person
from .small_plant import READINGS_PER_TAG


def count_readings(db, person: Person) -> int:
    return db.scalar(
        select(func.count())
        .select_from(Reading)
        .join(Tag, Tag.id == Reading.tag_id)
        .where(Tag.column_id == person.column_id)
    )


def send(person: Person, name: str, content: bytes, kind: str = "historian"):
    return person.client.post(
        f"/api/columns/{person.column_id}/files",
        data={"kind": kind},
        files={"file": (name, BytesIO(content))},
    )


def file_state(person: Person, file_id: str) -> dict:
    files = person.ok("GET", f"/columns/{person.column_id}/files")
    return next(file for file in files if file["id"] == file_id)


def test_import_keeps_the_file_unchanged_and_reports_what_it_read(loaded, plant):
    file = file_state(loaded, loaded.files["historian"]["id"])
    assert file["status"] == "imported"
    assert file["report"]["rows_read"] == READINGS_PER_TAG
    assert file["report"]["values_imported"] == 8 * READINGS_PER_TAG
    assert file["report"]["interval_seconds"] == 900
    original = loaded.client.get(f"/api/files/{file['id']}/original")
    assert original.content == plant.historian.read_bytes()
    assert original.headers["content-disposition"].startswith("attachment")
    assert original.headers["x-content-type-options"] == "nosniff"


def test_the_same_file_again_adds_nothing(loaded, plant, db):
    before = count_readings(db, loaded)
    again = loaded.upload("historian", plant.historian)
    run_worker(wait=False)
    assert again["already_uploaded"] is True
    assert again["id"] == loaded.files["historian"]["id"]
    assert count_readings(db, loaded) == before
    assert len(loaded.ok("GET", f"/columns/{loaded.column_id}/files")) == 4


def test_an_overlapping_export_adds_new_times_and_keeps_the_first_value(engineer, db):
    first = send(engineer, "a.csv", b"Time,FI-1\n2026-06-01 00:00:00Z,1\n2026-06-01 00:05:00Z,2\n").json()
    second = send(
        engineer,
        "b.csv",
        b"Time,FI-1\n2026-06-01 00:00:00Z,1\n2026-06-01 00:05:00Z,9\n2026-06-01 00:10:00Z,3\n",
    ).json()
    run_worker(wait=False)
    assert file_state(engineer, first["id"])["report"]["values_imported"] == 2
    report = file_state(engineer, second["id"])["report"]
    assert (report["values_imported"], report["values_already_present"], report["conflicting_values"]) == (
        1,
        2,
        1,
    )
    values = db.scalars(
        select(Reading.value).join(Tag).where(Tag.column_id == engineer.column_id).order_by(Reading.ts)
    )
    assert values.all() == [1, 2, 3]


def test_two_imports_at_the_same_moment_store_a_shared_value_once(engineer, db, at_the_same_moment):
    """The second import waits. Without that, it would fail, because the value is there after all."""
    content = "Time,FI-1\n2026-06-0{}T00:00Z,1\n2026-06-05T00:00Z,{}\n"
    send(engineer, "known tag.csv", b"Time,FI-1\n2026-05-01T00:00Z,1\n")
    run_worker(wait=False)
    first, second = (
        UUID(send(engineer, f"{day}.csv", content.format(day, day).encode()).json()["id"]) for day in (1, 2)
    )
    requests = at_the_same_moment(files, "_update_statistics", lambda: files.import_file(second))
    files.import_file(first)
    for request in requests:
        request.result()
    reports = [file_state(engineer, str(id))["report"] for id in (first, second)]
    assert [report["values_already_present"] for report in reports] == [0, 1]
    assert count_readings(db, engineer) == 4


def leave_job_unfinished(db, file_id: str, attempts: int) -> None:
    """Put the database in the state that a killed worker leaves behind."""
    file = db.get(DataFile, file_id)
    file.job_id = enqueue(db, "import_file", file.column_id, file_id=file_id)
    file.status = "importing"
    db.execute(
        text("UPDATE procrastinate_jobs SET status = 'doing', attempts = :attempts WHERE id = :id"),
        {"attempts": attempts, "id": file.job_id},
    )
    db.commit()


def recover() -> None:
    with queue.open():
        recover_stopped_jobs.defer(timestamp=0)
    run_worker(wait=False)


def test_a_job_that_a_crash_interrupted_starts_again_without_double_values(loaded, db):
    before = count_readings(db, loaded)
    file_id = loaded.files["historian"]["id"]
    leave_job_unfinished(db, file_id, attempts=1)
    recover()
    file = file_state(loaded, file_id)
    assert file["status"] == "imported"
    assert (file["report"]["values_imported"], file["report"]["values_already_present"]) == (before, 0)
    assert count_readings(db, loaded) == before


def test_a_job_that_keeps_crashing_ends_with_a_message(loaded, db):
    file_id = loaded.files["historian"]["id"]
    leave_job_unfinished(db, file_id, attempts=3)
    recover()
    file = file_state(loaded, file_id)
    assert file["status"] == "failed"
    assert "stopped several times" in file["error"]


def test_a_row_without_a_job_does_not_wait_forever(engineer, db):
    file_id = send(engineer, "a.csv", b"Time,FI-1\n2026-06-01 00:00:00Z,1\n").json()["id"]
    db.execute(update(DataFile).where(DataFile.id == file_id).values(job_id=None, status="queued"))
    db.execute(text("DELETE FROM procrastinate_jobs WHERE args ->> 'file_id' = :id"), {"id": file_id})
    db.commit()
    recover()
    assert file_state(engineer, file_id)["status"] == "failed"


def test_a_failed_file_explains_the_problem_and_can_be_sent_again(engineer):
    content = b"Time,FI-1\n03/04/2026 00:00,1\n04/04/2026 00:00,2\n"
    file_id = send(engineer, "a.csv", content).json()["id"]
    run_worker(wait=False)
    failed = file_state(engineer, file_id)
    assert failed["status"] == "failed"
    assert failed["error"]

    response = engineer.client.post(
        f"/api/columns/{engineer.column_id}/files",
        data={"kind": "historian", "date_order": "day_first"},
        files={"file": ("a.csv", BytesIO(content))},
    )
    run_worker(wait=False)
    assert response.json()["already_uploaded"] is False
    assert file_state(engineer, response.json()["id"])["status"] == "imported"


@pytest.mark.parametrize(
    ("name", "content", "status"),
    [
        ("plant.exe", b"MZ", 415),
        ("plant.csv", b"PK\x03\x04zip", 415),
        ("plant.xlsx", b"Time,FI-1\n", 415),
        ("plant.xls", b"\xd0\xcf\x11\xe0", 415),
        ("plant.csv", b"", 422),
        ("", b"Time,FI-1\n", 422),
    ],
)
def test_wrong_files_are_refused_before_import(engineer, name, content, status):
    response = send(engineer, name, content)
    assert response.status_code == status
    assert response.json()["message"]
    assert engineer.ok("GET", f"/columns/{engineer.column_id}/files") == []


@pytest.mark.parametrize("declared", [True, False])
def test_a_file_above_the_limit_is_refused(engineer, monkeypatch, declared):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    boundary = "x"
    body = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="kind"\r\n\r\nhistorian\r\n'
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="a.csv"\r\n\r\n'
    ).encode() + b"1,2\n" * 400_000
    chunks = [body[start : start + 65536] for start in range(0, len(body), 65536)]
    response = engineer.client.post(
        f"/api/columns/{engineer.column_id}/files",
        content=body if declared else iter(chunks),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    assert response.status_code == 413
    assert "1 MB" in response.json()["message"]


@pytest.mark.parametrize("path", ["/api/auth/login", "/api/sites", "/api/columns/x/files/y", "/api/unknown"])
def test_only_the_upload_route_takes_large_bodies(database, path):
    """Without this, a visitor who is not logged in can fill the server with 100 MB form data."""
    response = TestClient(app).post(path, files={"file": ("a.csv", BytesIO(b"1,2\n" * 500_000))})
    assert response.status_code == 413


def test_a_path_in_the_file_name_is_removed(engineer):
    assert send(engineer, "..\\..\\etc/plant.csv", b"Time,A\n").json()["name"] == "plant.csv"


def test_control_characters_in_the_file_name_are_removed(engineer):
    body = (
        '--x\r\nContent-Disposition: form-data; name="kind"\r\n\r\nhistorian\r\n'
        '--x\r\nContent-Disposition: form-data; name="file"; filename="pl\x07ant\x00\u202e.csv"\r\n\r\n'
        "Time,A\r\n--x--\r\n"
    )
    response = engineer.client.post(
        f"/api/columns/{engineer.column_id}/files",
        content=body.encode(),
        headers={"Content-Type": "multipart/form-data; boundary=x"},
    )
    assert response.json()["name"] == "plant.csv"


def test_the_original_keeps_a_name_with_special_letters(engineer):
    file = send(engineer, "Kühler März; 2026.csv", b"Time,A\n").json()
    header = engineer.client.get(f"/api/files/{file['id']}/original").headers["content-disposition"]
    assert header == "attachment; filename*=utf-8''K%C3%BChler%20M%C3%A4rz%3B%202026.csv"


def test_event_reports_count_new_and_known_events(engineer):
    header = b"type,start,end,grade,description\n"
    first = b"shutdown,2026-06-01 00:00:00Z,2026-06-01 02:00:00Z,,\n"
    second = b"calibration,2026-06-02 00:00:00Z,2026-06-02 02:00:00Z,,\n"
    send(engineer, "a.csv", header + first, "events")
    file_id = send(engineer, "b.csv", header + first + second, "events").json()["id"]
    run_worker(wait=False)
    report = file_state(engineer, file_id)["report"]
    assert (report["values_imported"], report["values_already_present"]) == (1, 1)
    assert len(engineer.ok("GET", f"/columns/{engineer.column_id}/events")) == 2


def test_a_repeated_grade_change_with_another_grade_is_reported(engineer):
    """The stored grade stays, so the report must not call the new row 'already present' only."""
    grades = [{"name": name, "min_purity": 99} for name in "AB"]
    engineer.ok("PATCH", f"/columns/{engineer.column_id}", json={"grades": grades})
    text = "type,start,end,grade\ngrade_change,2026-06-01 00:00:00Z,2026-06-01 02:00:00Z,{}\n"
    send(engineer, "a.csv", text.format("A").encode(), "events")
    file_id = send(engineer, "b.csv", text.format("B").encode(), "events").json()["id"]
    run_worker(wait=False)
    report = file_state(engineer, file_id)["report"]
    assert (report["values_imported"], report["conflicting_values"]) == (0, 1)
    assert "another grade" in " ".join(report["notes"])
    assert [event["grade"] for event in engineer.ok("GET", f"/columns/{engineer.column_id}/events")] == ["A"]


def test_events_with_an_unknown_grade_are_refused(engineer, db):
    content = (
        b"type,start,end,grade,description\ngrade_change,2026-06-01 00:00:00Z,2026-06-01 02:00:00Z,Z9,\n"
    )
    file_id = send(engineer, "events.csv", content, "events").json()["id"]
    run_worker(wait=False)
    assert "Z9" in file_state(engineer, file_id)["error"]
    assert db.scalar(select(PlantEvent).where(PlantEvent.column_id == engineer.column_id)) is None
