"""Columns, tags, events, and rules."""

import pytest

from app.jobs.queue import run_worker

from .conftest import COLUMN, add_user, log_in
from .small_plant import READINGS_PER_TAG


@pytest.mark.parametrize(
    "change",
    [
        {"timezone": "Mars/Base"},
        {"initial_grade": "Z"},
        {"grades": [{"name": "A", "min_purity": 99}, {"name": "A", "min_purity": 98}]},
        {"currency": None},
        {"unknown_field": 1},
    ],
)
def test_a_wrong_column_is_refused_with_a_message(engineer, change):
    response = engineer.client.post(
        f"/api/sites/{engineer.site_id}/columns", json=COLUMN | {"name": "T-200"} | change
    )
    assert response.status_code == 422
    assert set(response.json()) == {"code", "message", "details"}


def test_two_columns_of_a_site_cannot_share_a_name(engineer):
    response = engineer.client.post(f"/api/sites/{engineer.site_id}/columns", json=COLUMN)
    assert response.json()["code"] == "name_taken"


def test_the_steam_cost_can_be_removed(engineer):
    path = f"/columns/{engineer.column_id}"
    column = engineer.ok("PATCH", path, json={"steam_cost_per_t": None, "currency": None})
    assert column["steam_cost_per_t"] is None
    assert engineer.client.patch(f"/api{path}", json={"name": None}).status_code == 422


def test_tags_show_the_plant_description_statistics_and_a_suggestion(engineer, plant):
    engineer.upload("historian", plant.historian)
    engineer.upload("tag_list", plant.tag_list)
    run_worker(wait=False)
    tags = {tag["name"]: tag for tag in engineer.ok("GET", f"/columns/{engineer.column_id}/tags")["tags"]}
    steam = tags["FI-201"]
    assert steam["description"] == "Reboiler steam flow"
    assert steam["count"] == READINGS_PER_TAG
    assert 4500 < steam["minimum"] < 4600 < steam["maximum"]
    assert len(steam["spark"]) == 60
    assert max(steam["spark"]) > 1.1 * min(steam["spark"])
    assert steam["suggestion"]["meaning"] == "steam_flow"
    assert steam["suggestion"]["unit"] == "kg/h"
    assert (steam["known_units"], tags["PI-101"]["known_units"]) == (["kg/h"], ["bar", "bar(g)"])


def test_two_tags_with_the_same_description_get_no_suggestion(engineer, tmp_path):
    """The app does not choose between two steam meters. The engineer does."""
    history, tag_list = tmp_path / "history.csv", tmp_path / "tags.csv"
    history.write_text("Time,FI-201,FI-202,FI-101\n2026-06-01 00:00:00Z,1,2,3\n", encoding="utf-8")
    tag_list.write_text(
        "tag,description,unit\nFI-201,Reboiler steam flow,kg/h\nFI-202,Steam flow to reboiler,kg/h\n"
        "FI-101,Feed flow,kg/h\n",
        encoding="utf-8",
    )
    engineer.upload("historian", history)
    engineer.upload("tag_list", tag_list)
    run_worker(wait=False)
    tags = {tag["name"]: tag for tag in engineer.ok("GET", f"/columns/{engineer.column_id}/tags")["tags"]}
    assert tags["FI-201"]["suggestion"] is None
    assert tags["FI-202"]["suggestion"] is None
    assert tags["FI-101"]["suggestion"]["meaning"] == "feed_flow"


def test_a_tag_of_another_organization_cannot_be_mapped(loaded):
    foreign = loaded.ok("GET", f"/columns/{loaded.column_id}/tags")["tags"][0]
    stranger = log_in(add_user())
    site = stranger.ok("POST", "/sites", json={"name": "South"})
    column = stranger.ok("POST", f"/sites/{site['id']}/columns", json=COLUMN)
    item = {"tag_id": foreign["id"], "meaning": foreign["meaning"], "unit": foreign["unit"]}
    response = stranger.client.put(f"/api/columns/{column['id']}/mapping", json={"items": [item]})
    assert response.status_code == 422
    assert foreign["name"] not in response.text


def test_a_mapping_from_an_old_page_does_not_replace_a_newer_one(loaded):
    path = f"/columns/{loaded.column_id}"
    loaded.map_tags(TI_103=("bottom_temperature", "degC"), TI_102=("feed_temperature", "degC"))
    newer = loaded.ok("GET", f"{path}/tags")
    items = [
        {key: tag[source] for key, source in (("tag_id", "id"), ("meaning", "meaning"), ("unit", "unit"))}
        for tag in newer["tags"]
        if tag["name"] != "TI-103"
    ]
    response = loaded.client.put(f"/api{path}/mapping", json={"items": items, "base_version": 1})
    assert (response.status_code, response.json()["code"]) == (409, "mapping_changed")
    assert loaded.ok("GET", f"{path}/tags") == newer


def test_mapping_problems_name_the_tag(loaded):
    path = f"/columns/{loaded.column_id}"
    tags = {tag["name"]: tag["id"] for tag in loaded.ok("GET", f"{path}/tags")["tags"]}
    items = [
        {"tag_id": tags["FI-101"], "meaning": "feed_flow", "unit": "bar"},
        {"tag_id": tags["FI-102"], "meaning": "distillate_purity", "unit": "wt%"},
        {"tag_id": tags["FI-103"], "meaning": "bottoms_flow", "unit": "kg/h"},
        {"tag_id": tags["FI-201"], "meaning": "bottoms_flow", "unit": "kg/h"},
        {"tag_id": 0, "meaning": "steam_flow", "unit": "kg/h"},
    ]
    response = loaded.client.put(f"/api{path}/mapping", json={"items": items})
    assert response.status_code == 422
    details = " ".join(response.json()["details"])
    for expected in (
        "FI-101: bar",
        "FI-102: Distillate purity",
        "Bottoms flow: choose one tag",
        "unknown tag",
    ):
        assert expected in details


def test_saving_the_same_mapping_keeps_the_version(loaded):
    assert loaded.map_tags()["mapping_version"] == 1
    assert loaded.map_tags(FI_101=("feed_flow", "t/h"))["mapping_version"] == 2


def add_event(engineer, start: str, end: str, **more):
    body = {"type": "shutdown", "start_local": start, "end_local": end} | more
    return engineer.client.post(f"/api/columns/{engineer.column_id}/events", json=body)


def test_event_times_are_plant_time(engineer):
    event = add_event(engineer, "2026-07-01T10:00", "2026-07-01T12:00").json()
    assert (event["start"], event["end"]) == ("2026-07-01T08:00:00Z", "2026-07-01T10:00:00Z")


def test_an_event_in_the_repeated_hour_covers_both_hours(engineer):
    event = add_event(engineer, "2026-10-25T02:30", "2026-10-25T02:45").json()
    assert (event["start"], event["end"]) == ("2026-10-25T00:30:00Z", "2026-10-25T01:45:00Z")


@pytest.mark.parametrize(
    ("start", "end", "more"),
    [
        ("2026-03-29T02:30", "2026-03-29T04:00", {}),
        ("2026-07-01T10:00", "2026-07-01T10:00", {}),
        ("2026-07-01T10:00", "2026-07-01T09:00", {}),
        ("0001-01-01T00:00", "2026-07-01T10:00", {}),
        ("0026-07-01T10:00", "0026-07-01T12:00", {}),
        ("2026-07-01T10:00", "9999-12-31T23:59", {}),
        ("2026-07-01T10:00+02:00", "2026-07-01T12:00+02:00", {}),
        ("2026-07-01T10:00", "2026-07-01T12:00", {"type": "grade_change"}),
        ("2026-07-01T10:00", "2026-07-01T12:00", {"type": "grade_change", "grade": "Z"}),
    ],
)
def test_impossible_events_are_refused(engineer, start, end, more):
    assert add_event(engineer, start, end, **more).status_code == 422


def test_events_can_change_and_go_away_but_not_repeat(engineer):
    event = add_event(engineer, "2026-07-01T10:00", "2026-07-01T12:00").json()
    assert add_event(engineer, "2026-07-01T10:00", "2026-07-01T12:00").status_code == 409
    change = {
        "type": "grade_change",
        "grade": "A",
        "start_local": "2026-07-01T10:00",
        "end_local": "2026-07-01T13:00",
    }
    assert engineer.ok("PUT", f"/events/{event['id']}", json=change)["grade"] == "A"
    engineer.ok("DELETE", f"/events/{event['id']}")
    assert engineer.ok("GET", f"/columns/{engineer.column_id}/events") == []


def test_a_rule_change_makes_a_new_version_that_nobody_has_approved(engineer):
    path = f"/columns/{engineer.column_id}/rules"
    first = engineer.ok("GET", path)["current"]
    assert first["approved_at"] is None
    assert engineer.ok("POST", f"/rules/{first['id']}/approve")["current"]["approved_by"] == "Test Engineer"
    changed = engineer.ok("POST", path, json={"values": {"min_comparables": 12}, "note": "More evidence"})
    assert changed["current"]["version"] == 2
    assert changed["current"]["approved_at"] is None
    assert changed["current"]["values"] == first["values"] | {"min_comparables": 12}
    assert changed["history"][1]["approved_by"] == "Test Engineer"
    assert engineer.client.post(f"/api/rules/{first['id']}/approve").json()["code"] == "not_current"


@pytest.mark.parametrize("values", [{"min_comparables": 1}, {"no_such_rule": 1}, {"min_period_hours": 40}])
def test_wrong_rule_values_are_refused(engineer, values):
    response = engineer.client.post(f"/api/columns/{engineer.column_id}/rules", json={"values": values})
    assert response.status_code == 422


def test_a_column_with_files_can_be_deleted(engineer, plant):
    engineer.upload("historian", plant.historian)
    run_worker(wait=False)
    engineer.ok("DELETE", f"/columns/{engineer.column_id}")
    assert engineer.client.get(f"/api/columns/{engineer.column_id}").status_code == 404
    sites = engineer.ok("GET", "/sites")
    assert sites[0]["columns"] == []


def test_a_site_with_columns_can_be_deleted(engineer, plant):
    engineer.upload("historian", plant.historian)
    run_worker(wait=False)
    engineer.ok("DELETE", f"/sites/{engineer.site_id}")
    assert engineer.ok("GET", "/sites") == []
    assert engineer.client.get(f"/api/columns/{engineer.column_id}").status_code == 404
