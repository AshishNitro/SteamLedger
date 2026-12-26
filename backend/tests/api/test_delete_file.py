"""An engineer can take back a wrong upload."""

from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import func, select, update

from app.db.models import DataFile, Reading, Tag
from app.db.session import new_session
from app.errors import Refused
from app.jobs.queue import run_worker
from app.services import files, runs
from app.storage import FolderStorage, get_storage

from .conftest import COLUMN, Person


def upload(
    person: Person, folder: Path, name: str, content: str, kind="historian", date_order="auto"
) -> dict:
    (folder / name).write_text(content, encoding="utf-8")
    file = person.upload(kind, folder / name, date_order)
    run_worker(wait=False)
    return file


def delete(person: Person, file: dict) -> None:
    assert person.ok("DELETE", f"/files/{file['id']}")["status"] == "deleting"
    run_worker(wait=False)


def file_ids(person: Person) -> list[str]:
    return [file["id"] for file in person.ok("GET", f"/columns/{person.column_id}/files")]


def values(db, person: Person, tag: str) -> dict[str, float]:
    rows = db.execute(
        select(Reading.ts, Reading.value)
        .join(Tag, Tag.id == Reading.tag_id)
        .where(Tag.column_id == person.column_id, Tag.name == tag)
    )
    return {f"{ts:%m-%d %H:%M}": value for ts, value in rows}


def test_a_file_with_the_wrong_date_order_can_be_deleted_and_sent_again(engineer, db, tmp_path):
    content = "Time,FI-1\n03/04/2026 10:00,5\n03/04/2026 11:00,6\n"
    wrong = upload(engineer, tmp_path, "feed.csv", content, date_order="month_first")
    key = db.get(DataFile, wrong["id"]).storage_key
    delete(engineer, wrong)
    db.expire_all()
    assert file_ids(engineer) == []
    assert values(db, engineer, "FI-1") == {}
    with get_storage().local_copy(key) as original:
        assert not original.exists()

    again = upload(engineer, tmp_path, "feed.csv", content, date_order="day_first")
    assert not again["already_uploaded"]
    assert values(db, engineer, "FI-1") == {"04-03 08:00": 5, "04-03 09:00": 6}


def test_a_file_can_be_sent_again_before_the_deletion_has_run(engineer, db, tmp_path):
    content = "Time,FI-1\n03/04/2026 10:00,5\n"
    wrong = upload(engineer, tmp_path, "feed.csv", content, date_order="month_first")
    engineer.ok("DELETE", f"/files/{wrong['id']}")
    again = upload(engineer, tmp_path, "feed.csv", content, date_order="day_first")
    assert file_ids(engineer) == [again["id"]]
    assert values(db, engineer, "FI-1") == {"04-03 08:00": 5}


def test_values_that_another_file_also_has_stay(engineer, db, tmp_path):
    first = upload(engineer, tmp_path, "a.csv", "Time,FI-1\n2026-03-01 10:00Z,1\n2026-03-01 11:00Z,2\n")
    second = upload(engineer, tmp_path, "b.csv", "Time,FI-1\n2026-03-01 11:00Z,7\n2026-03-01 12:00Z,3\n")
    assert values(db, engineer, "FI-1") == {"03-01 10:00": 1, "03-01 11:00": 2, "03-01 12:00": 3}
    delete(engineer, first)
    assert values(db, engineer, "FI-1") == {"03-01 11:00": 7, "03-01 12:00": 3}
    [left] = engineer.ok("GET", f"/columns/{engineer.column_id}/files")
    assert (left["id"], left["status"], left["report"]["values_already_present"]) == (
        second["id"],
        "imported",
        0,
    )
    [tag] = engineer.ok("GET", f"/columns/{engineer.column_id}/tags")["tags"]
    assert (tag["count"], tag["maximum"]) == (2, 7)


def test_an_older_analysis_keeps_its_result_and_names_the_deleted_file(loaded):
    run = loaded.analyze()
    [deviation] = loaded.ok("GET", f"/runs/{run['id']}/deviations")
    loaded.ok("PUT", f"/deviations/{deviation['id']}/review", json={"conclusion": "useful"})
    delete(loaded, loaded.files["historian"])

    [kept] = loaded.ok("GET", f"/columns/{loaded.column_id}/runs")
    assert kept["summary"] == run["summary"]
    assert {file["name"] for file in kept["files"] if file["deleted"]} == {"historian.csv"}
    detail = loaded.ok("GET", f"/deviations/{deviation['id']}")
    assert detail["review"]["conclusion"] == "useful"
    loaded.ok("GET", f"/deviations/{deviation['id']}/trends")
    report = loaded.client.get(f"/api/deviations/{deviation['id']}/report").text
    assert "historian.csv (deleted later)" in report
    assert "lab.csv (deleted later)" not in report


def test_the_tag_choices_stay_but_the_analysis_waits_for_new_data(loaded, plant):
    delete(loaded, loaded.files["historian"])
    setup = loaded.ok("GET", f"/columns/{loaded.column_id}")["setup"]
    assert "steam_flow" in setup["missing_required"]
    assert "distillate_purity" not in setup["missing_required"]
    assert not setup["can_analyze"]
    assert not setup["can_check_quality"]

    loaded.upload("historian", plant.historian)
    run_worker(wait=False)
    assert loaded.ok("GET", f"/columns/{loaded.column_id}")["setup"]["can_analyze"]
    assert loaded.analyze()["status"] == "done"


def test_a_tag_that_was_never_mapped_disappears_with_its_last_value(engineer, tmp_path):
    delete(engineer, upload(engineer, tmp_path, "x.csv", "Time,WRONG-1\n2026-03-01 10:00Z,1\n"))
    assert engineer.ok("GET", f"/columns/{engineer.column_id}/tags")["tags"] == []


def test_a_new_laboratory_unit_needs_a_new_confirmation(engineer, tmp_path):
    header = "sample_time,test,value,unit\n"
    old = upload(engineer, tmp_path, "lab.csv", header + "2026-03-01 10:00Z,MEOH-D,99.7,wt%\n", "lab")
    path = f"/columns/{engineer.column_id}"
    [tag] = engineer.ok("GET", f"{path}/tags")["tags"]
    items = [{"tag_id": tag["id"], "meaning": "distillate_purity", "unit": "wt%"}]
    engineer.ok("PUT", f"{path}/mapping", json={"items": items})
    delete(engineer, old)
    upload(engineer, tmp_path, "lab2.csv", header + "2026-03-01 10:00Z,MEOH-D,0.997,wt fraction\n", "lab")
    [tag] = engineer.ok("GET", f"{path}/tags")["tags"]
    assert (tag["file_unit"], tag["count"], tag["meaning"]) == ("wt fraction", 1, None)


def test_events_that_an_engineer_added_or_changed_stay(engineer, tmp_path):
    content = (
        "start,end,type,description\n"
        "2026-03-01 10:00,2026-03-01 12:00,shutdown,Wrong plant\n"
        "2026-03-05 10:00,2026-03-05 12:00,shutdown,Pump\n"
    )
    file = upload(engineer, tmp_path, "events.csv", content, "events")
    path = f"/columns/{engineer.column_id}/events"
    pump = next(event for event in engineer.ok("GET", path) if event["description"] == "Pump")
    times = {"start_local": "2026-03-05T10:00", "end_local": "2026-03-05T15:00"}
    engineer.ok("PUT", f"/events/{pump['id']}", json={"type": "shutdown", "description": "Pump", **times})
    times = {"start_local": "2026-03-09T10:00", "end_local": "2026-03-09T15:00"}
    engineer.ok("POST", path, json={"type": "calibration", "description": "By hand", **times})
    delete(engineer, file)
    assert [event["description"] for event in engineer.ok("GET", path)] == ["Pump", "By hand"]


def test_the_tag_list_before_a_deleted_one_counts_again(engineer, tmp_path):
    upload(engineer, tmp_path, "x.csv", "Time,FI-1\n2026-03-01 10:00Z,1\n")
    upload(engineer, tmp_path, "old.csv", "tag,description,unit\nFI-1,Feed flow,kg/h\n", "tag_list")
    new = upload(engineer, tmp_path, "new.csv", "tag,description,unit\nFI-1,Wrong plant,bar\n", "tag_list")
    delete(engineer, new)
    [tag] = engineer.ok("GET", f"/columns/{engineer.column_id}/tags")["tags"]
    assert (tag["description"], tag["file_unit"]) == ("Feed flow", "kg/h")


def test_a_file_that_waits_for_its_import_cannot_be_deleted_yet(engineer, plant):
    file = engineer.upload("lab", plant.lab)
    response = engineer.client.delete(f"/api/files/{file['id']}")
    assert (response.status_code, response.json()["code"]) == (409, "file_pending")


def test_an_analysis_cannot_start_during_a_deletion(loaded):
    loaded.ok("DELETE", f"/files/{loaded.files['lab']['id']}")
    response = loaded.client.post(f"/api/columns/{loaded.column_id}/runs", json={"kind": "full"})
    assert (response.status_code, response.json()["code"]) == (409, "files_pending")


def test_a_deletion_that_stops_changes_nothing_and_can_be_repeated(engineer, db, tmp_path, monkeypatch):
    file = upload(engineer, tmp_path, "x.csv", "Time,FI-1\n2026-03-01 10:00Z,1\n")
    with monkeypatch.context() as broken:
        broken.setattr(files, "_update_statistics", lambda *_: 1 / 0)
        delete(engineer, file)
    [stopped] = engineer.ok("GET", f"/columns/{engineer.column_id}/files")
    assert (stopped["status"], stopped["error"]) == (
        "deleting",
        "The deletion stopped. Delete the file again.",
    )
    assert values(db, engineer, "FI-1") == {"03-01 10:00": 1}
    delete(engineer, file)
    assert file_ids(engineer) == []


def test_the_values_of_other_columns_stay(loaded, db, tmp_path):
    count = select(func.count()).select_from(Reading)
    before = db.scalar(count)
    column = loaded.ok("POST", f"/sites/{loaded.site_id}/columns", json=COLUMN | {"name": "T-200"})
    other = Person(loaded.client, loaded.user, loaded.site_id, column["id"])
    delete(other, upload(other, tmp_path, "x.csv", "Time,FI-101\n2026-06-01 00:00Z,1\n"))
    assert db.scalar(count) == before


def test_an_event_that_an_engineer_removed_does_not_come_back_with_another_deletion(engineer, tmp_path):
    header = "start,end,type,description\n"
    shared = "2026-03-01 10:00,2026-03-01 12:00,shutdown,In both files\n"
    wrong = "2026-03-05 10:00,2026-03-05 12:00,shutdown,Never happened\n"
    first = upload(engineer, tmp_path, "a.csv", header + shared, "events")
    second = upload(engineer, tmp_path, "b.csv", header + shared + wrong, "events")
    path = f"/columns/{engineer.column_id}/events"
    removed = next(event for event in engineer.ok("GET", path) if event["description"] == "Never happened")
    engineer.ok("DELETE", f"/events/{removed['id']}")
    delete(engineer, first)
    assert [event["description"] for event in engineer.ok("GET", path)] == ["In both files"]
    delete(engineer, second)
    assert engineer.ok("GET", path) == []


def test_a_corrected_tag_list_wins_over_an_older_one_after_a_deletion(engineer, tmp_path):
    upload(engineer, tmp_path, "x.csv", "Time,FI-1\n2026-03-01 10:00Z,1\n")
    upload(engineer, tmp_path, "old.csv", "tag,description,unit\nFI-1,Old text,bar\n", "tag_list")
    wrong = upload(engineer, tmp_path, "wrong.csv", "tag,description,unit\nFI-1,Wrong,K\n", "tag_list")
    engineer.ok("DELETE", f"/files/{wrong['id']}")
    upload(engineer, tmp_path, "new.csv", "tag,description,unit\nFI-1,Feed flow,kg/h\n", "tag_list")
    [tag] = engineer.ok("GET", f"/columns/{engineer.column_id}/tags")["tags"]
    assert (tag["description"], tag["file_unit"]) == ("Feed flow", "kg/h")


def test_no_original_stays_behind_when_the_deletion_stops_at_the_storage(engineer, db, tmp_path, monkeypatch):
    file = upload(engineer, tmp_path, "x.csv", "Time,FI-1\n2026-03-01 10:00Z,1\n")
    key = db.get(DataFile, file["id"]).storage_key
    with monkeypatch.context() as broken:
        broken.setattr(FolderStorage, "delete", lambda *_: 1 / 0)
        delete(engineer, file)
    assert file_ids(engineer) == [file["id"]]
    delete(engineer, file)
    assert file_ids(engineer) == []
    with get_storage().local_copy(key) as original:
        assert not original.exists()


def test_a_second_deletion_at_the_same_moment_finds_no_file(engineer, db, tmp_path):
    file_id = UUID(upload(engineer, tmp_path, "x.csv", "Time,FI-1\n2026-03-01 10:00Z,1\n")["id"])
    file = db.get(DataFile, file_id)
    files.delete_file(file_id)
    with pytest.raises(Refused) as refusal:
        files.request_deletion(db, file)
    assert refusal.value.status_code == 404


def request_deletion(file: dict) -> None:
    with new_session() as session:
        files.request_deletion(session, session.get(DataFile, UUID(file["id"])))


def test_a_deletion_cannot_slip_in_before_an_analysis_that_uses_the_file(loaded, at_the_same_moment):
    """The analysis would run after the deletion, without the values of a file that it names."""
    lab = loaded.files["lab"]
    at_the_same_moment(runs, "enqueue", lambda: request_deletion(lab))
    assert len(loaded.ok("GET", f"/runs/{loaded.analyze()['id']}/deviations")) == 1
    run_worker(wait=False)
    assert lab["id"] not in file_ids(loaded)


def test_a_file_that_is_imported_again_cannot_be_deleted_at_that_moment(
    engineer, tmp_path, at_the_same_moment
):
    """The new import would overwrite the status 'deleting', and an analysis could start too early."""
    first = upload(engineer, tmp_path, "a.csv", "Time,FI-1\n2026-03-01 10:00Z,1\n")
    second = upload(engineer, tmp_path, "b.csv", "Time,FI-1\n2026-03-01 10:00Z,2\n")
    engineer.ok("DELETE", f"/files/{first['id']}")
    requests = at_the_same_moment(files, "enqueue", lambda: request_deletion(second))
    files.delete_file(UUID(first["id"]))
    with pytest.raises(Refused, match="Wait until this file is imported"):
        requests[0].result()


def test_values_of_a_failed_file_do_not_keep_out_the_same_values(engineer, db, tmp_path):
    """After a deletion, a file is imported again. When that fails, its earlier values are still stored."""
    content = "Time,FI-1\n2026-03-01 10:00Z,1\n2026-03-01 11:00Z,2\n"
    failed = upload(engineer, tmp_path, "x.csv", content)
    db.execute(update(DataFile).where(DataFile.id == failed["id"]).values(status="failed"))
    db.commit()
    again = upload(engineer, tmp_path, "x.csv", content)
    owners = select(Reading.data_file_id).join(Tag).where(Tag.column_id == engineer.column_id)
    assert set(db.scalars(owners)) == {UUID(again["id"])}


def test_the_deletion_of_a_file_that_was_never_imported_leaves_the_others_alone(engineer, tmp_path):
    upload(engineer, tmp_path, "a.csv", "Time,FI-1\n2026-03-01 10:00Z,1\n")
    upload(engineer, tmp_path, "b.csv", "Time,FI-1\n2026-03-01 10:00Z,1\n2026-03-01 11:00Z,2\n")
    failed = upload(engineer, tmp_path, "c.csv", "Time,FI-1\nyesterday,1\n")
    files.delete_file(UUID(failed["id"]))
    left = engineer.ok("GET", f"/columns/{engineer.column_id}/files")
    assert [file["status"] for file in left] == ["imported", "imported"]
