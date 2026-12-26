import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pandas as pd
import pytest
from sqlalchemy import select

from app.db.models import AnalysisRun, Review
from app.engine.pipeline import analyze
from app.engine.rules import RuleSet
from app.engine.types import AnalysisInput, Event, Grade
from app.jobs.queue import run_worker

from .conftest import add_user, log_in
from .small_plant import HISTORIAN_TAGS, LAB_TESTS, PROBLEM, READINGS_PER_TAG, SHUTDOWN


def result_of(person, run: dict) -> dict:
    return {
        view: person.ok("GET", f"/runs/{run['id']}/{view}") for view in ("quality", "periods", "deviations")
    } | {"summary": person.ok("GET", f"/runs/{run['id']}")["summary"]}


@pytest.fixture
def analyzed(loaded):
    run = loaded.analyze()
    assert run["status"] == "done", run["error"]
    return loaded, run


def test_the_analysis_finds_the_planted_problem(shared):
    person, run = shared
    [deviation] = person.ok("GET", f"/runs/{run['id']}/deviations")
    assert abs(pd.Timestamp(deviation["start"]) - PROBLEM[0]) <= pd.Timedelta("8h")
    assert abs(pd.Timestamp(deviation["end"]) - PROBLEM[1]) <= pd.Timedelta("8h")
    # The planted increase is 12 %. The first and last period can also hold some normal time.
    assert 9 < deviation["excess_pct"] < 12.5
    assert deviation["estimated_value"] == pytest.approx(deviation["excess_steam_t"] * 30)
    assert (deviation["kind"], deviation["level"], deviation["basis"]) == (
        "high_steam",
        "investigate",
        "product",
    )
    assert deviation["purity"] == pytest.approx(99.7)
    assert deviation["purity_limit"] == 99.5
    assert deviation["start"] <= deviation["purity_sampled_at"] < deviation["end"]
    column = person.ok("GET", f"/columns/{person.column_id}")
    assert (column["latest_run_id"], column["deviations"], column["open_deviations"]) == (run["id"], 1, 1)
    assert (column["watch_items"], column["off_spec_warnings"]) == (0, 0)


def test_high_steam_while_off_spec_is_a_separate_warning(engineer, plant, tmp_path):
    lab = pd.read_csv(plant.lab)
    in_problem = pd.to_datetime(lab["sample_time"], utc=True).between(*PROBLEM)
    lab.loc[in_problem & (lab["test"] == "MEOH-D"), "value"] = 98.0
    lab.to_csv(tmp_path / "lab.csv", index=False)
    engineer.load(replace(plant, lab=tmp_path / "lab.csv"))
    run = engineer.analyze()
    assert run["summary"]["off_spec_warnings"] == 1
    assert engineer.ok("GET", f"/columns/{engineer.column_id}")["off_spec_warnings"] == 1
    [warning] = [
        deviation
        for deviation in engineer.ok("GET", f"/runs/{run['id']}/deviations")
        if deviation["kind"] == "off_spec_steam"
    ]
    assert (warning["basis"], warning["off_spec_share"], warning["purity"]) == ("feed", 1, 98)
    assert warning["specific_steam"] == pytest.approx(4.6 * 1.12 / 10, rel=0.02)

    trends = engineer.ok("GET", f"/deviations/{warning['id']}/trends?pad_hours=0")
    assert all(band["middle"] == pytest.approx(4.6, rel=0.02) for band in trends["expected_steam"])
    report = engineer.client.get(f"/api/deviations/{warning['id']}/report").text
    assert "high steam use while the product is off-spec" in report
    assert "t steam per t feed" in report


def test_the_service_gives_the_same_result_as_the_engine(shared, plant):
    person, run = shared
    raw = pd.read_csv(plant.historian, index_col="Time")
    raw.index = pd.to_datetime(raw.index, utc=True)
    readings = pd.DataFrame(
        {
            meaning: raw[tag] / 1000 if unit == "kg/h" else raw[tag]
            for tag, (meaning, unit) in HISTORIAN_TAGS.items()
        }
    )
    lab = pd.read_csv(plant.lab)
    direct = analyze(
        AnalysisInput(
            readings=readings,
            lab=pd.DataFrame(
                {
                    "meaning": lab["test"].map({test: meaning for test, (meaning, _) in LAB_TESTS.items()}),
                    "sample_time": pd.to_datetime(lab["sample_time"], utc=True),
                    "value": lab["value"].astype(float),
                }
            ),
            events=(Event("shutdown", *SHUTDOWN),),
            grades=(Grade("A", 99.5),),
            initial_grade="A",
            rules=RuleSet(),
            tags={meaning: tag for tag, (meaning, _) in (HISTORIAN_TAGS | LAB_TESTS).items()},
            steam_cost_per_t=30.0,
        )
    )
    served = result_of(person, run)
    assert [period["status"] for period in served["periods"]["periods"]] == [p.status for p in direct.periods]
    assert [period["expected"] for period in served["periods"]["periods"]] == pytest.approx(
        [period.expected for period in direct.periods]
    )
    [deviation], [expected] = served["deviations"], direct.deviations
    assert deviation["excess_steam_t"] == pytest.approx(expected.excess_steam_t)
    assert (deviation["level_reason"], deviation["checks"]) == (expected.level_reason, list(expected.checks))
    assert served["summary"]["usable_share"] == pytest.approx(direct.summary.usable_share)


def test_an_old_run_does_not_change(analyzed, plant, tmp_path):
    person, run = analyzed
    before = json.dumps(result_of(person, run), sort_keys=True)
    trend_path = f"/deviations/{result_of(person, run)['deviations'][0]['id']}/trends"
    trends_before = person.ok("GET", trend_path)

    person.map_tags(FI_201=("steam_flow", "t/h"))
    person.ok("POST", f"/columns/{person.column_id}/rules", json={"values": {"spread_multiplier": 9}})
    person.ok("DELETE", f"/events/{person.ok('GET', f'/columns/{person.column_id}/events')[0]['id']}")
    later = tmp_path / "later.csv"
    later.write_text("Time,FI-201\n2026-06-21 00:01:00Z,99999\n", encoding="utf-8")
    person.upload("historian", later)
    run_worker(wait=False)
    newer = person.analyze()

    assert json.dumps(result_of(person, run), sort_keys=True) == before
    assert person.ok("GET", trend_path) == trends_before
    assert (newer["mapping_version"], newer["rules_version"], len(newer["files"])) == (2, 2, 5)


def test_missing_measurements_are_named(loaded):
    tags = loaded.ok("GET", f"/columns/{loaded.column_id}/tags")["tags"]
    items = [
        {"tag_id": tag["id"], "meaning": tag["meaning"], "unit": tag["unit"]}
        for tag in tags
        if tag["meaning"] not in ("steam_flow", "distillate_purity")
    ]
    loaded.ok("PUT", f"/columns/{loaded.column_id}/mapping", json={"items": items, "base_version": 1})
    response = loaded.client.post(f"/api/columns/{loaded.column_id}/runs", json={"kind": "full"})
    assert response.status_code == 409
    assert response.json()["details"] == ["Reboiler steam flow", "Distillate purity"]
    assert loaded.analyze("quality")["status"] == "done"


def test_an_analysis_waits_for_files(loaded, tmp_path):
    more = tmp_path / "more.csv"
    more.write_text("Time,FI-101\n2026-07-09 00:00:00Z,1\n", encoding="utf-8")
    loaded.upload("historian", more)
    response = loaded.client.post(f"/api/columns/{loaded.column_id}/runs", json={"kind": "full"})
    assert response.json()["code"] == "files_pending"


def test_a_file_that_arrives_during_an_analysis_does_not_enter_it(loaded, tmp_path):
    started = loaded.ok("POST", f"/columns/{loaded.column_id}/runs", json={"kind": "full"})
    later = tmp_path / "later.csv"
    later.write_text("Time,FI-201\n2026-07-10 00:00:00Z,4600\n", encoding="utf-8")
    loaded.upload("historian", later)
    run_worker(wait=False)
    first = loaded.ok("GET", f"/runs/{started['id']}")
    second = loaded.analyze()
    assert (first["status"], len(first["files"]), len(second["files"])) == ("done", 4, 5)
    assert first["summary"]["data_end"] < "2026-07-10" <= second["summary"]["data_end"]


def test_two_starts_at_the_same_time_give_one_run(loaded):
    def start(_):
        return loaded.client.post(f"/api/columns/{loaded.column_id}/runs", json={"kind": "full"}).status_code

    with ThreadPoolExecutor(4) as pool:
        statuses = sorted(pool.map(start, range(4)))
    assert statuses == [202, 409, 409, 409]
    run_worker(wait=False)
    assert loaded.ok("GET", f"/columns/{loaded.column_id}")["active_run_id"] is None


def test_the_limits_say_what_the_result_does_not_prove(analyzed):
    person, run = analyzed
    assert "The rules are not approved by an engineer." in run["summary"]["limits"]
    rules = person.ok("GET", f"/columns/{person.column_id}/rules")["current"]
    person.ok("POST", f"/rules/{rules['id']}/approve")
    assert "The rules are not approved by an engineer." not in person.analyze()["summary"]["limits"]


def review(person, deviation: dict, conclusion: str) -> dict:
    body = {"conclusion": conclusion, "comment": "Checked the trap", "minutes_spent": 20}
    return person.ok("PUT", f"/deviations/{deviation['id']}/review", json=body)


def test_a_conclusion_moves_to_the_same_case_in_the_next_run(analyzed):
    person, run = analyzed
    [deviation] = person.ok("GET", f"/runs/{run['id']}/deviations")
    review(person, deviation, "unclear")
    assert review(person, deviation, "useful")["review"]["carried_over"] is False
    [repeated] = person.ok("GET", f"/runs/{person.analyze()['id']}/deviations")
    assert repeated["id"] != deviation["id"]
    assert repeated["review"]["conclusion"] == "useful"
    assert repeated["review"]["comment"] == "Checked the trap"
    assert repeated["review"]["carried_over"] is True
    assert person.ok("GET", f"/columns/{person.column_id}")["open_deviations"] == 0


def test_a_false_alarm_joins_later_baselines_until_the_engineer_changes_it(analyzed, db):
    person, run = analyzed
    [deviation] = person.ok("GET", f"/runs/{run['id']}/deviations")
    review(person, deviation, "false")
    accepted = db.get(AnalysisRun, person.analyze()["id"]).accepted
    assert [interval["start"] for interval in accepted] == [deviation["start"].replace("Z", "+00:00")]
    review(person, deviation, "useful")
    assert db.get(AnalysisRun, person.analyze()["id"]).accepted == []


def test_trends_show_steam_with_its_range_and_the_lab_results_as_points(shared):
    person, run = shared
    [deviation] = person.ok("GET", f"/runs/{run['id']}/deviations")
    trends = person.ok("GET", f"/deviations/{deviation['id']}/trends?pad_hours=24")
    series = {line["meaning"]: line for line in trends["series"]}
    assert series["distillate_purity"]["style"] == "points"
    assert all(len(line["points"]) <= 1500 for line in series.values())
    in_case = [
        band for band in trends["expected_steam"] if deviation["start"] <= band["start"] < deviation["end"]
    ]
    assert in_case
    assert all(band["low"] < band["middle"] < band["high"] < 5.0 for band in in_case)
    assert person.client.get(f"/api/deviations/{deviation['id']}/trends?pad_hours=9999").status_code == 422


def test_the_latest_of_two_reviewers_counts_and_both_stay_in_the_history(analyzed, db):
    person, run = analyzed
    colleague = log_in(add_user(person.user.organization_id, person.site_id))
    [deviation] = person.ok("GET", f"/runs/{run['id']}/deviations")
    review(person, deviation, "false")
    review(colleague, deviation, "useful")
    [seen] = person.ok("GET", f"/runs/{run['id']}/deviations")
    assert seen["review"]["conclusion"] == "useful"
    history = db.scalars(select(Review).where(Review.deviation_id == deviation["id"]).order_by(Review.id))
    assert [(row.conclusion, row.reviewed_by_id) for row in history] == [
        ("false", person.user.id),
        ("useful", colleague.user.id),
    ]


def test_without_a_steam_cost_there_is_no_value(loaded):
    loaded.ok("PATCH", f"/columns/{loaded.column_id}", json={"steam_cost_per_t": None, "currency": None})
    run = loaded.analyze()
    assert run["summary"]["excess_steam_t"] > 0
    assert (run["summary"]["estimated_value"], run["summary"]["currency"]) == (None, None)
    [deviation] = loaded.ok("GET", f"/runs/{run['id']}/deviations")
    assert deviation["estimated_value"] is None
    report = loaded.client.get(f"/api/deviations/{deviation['id']}/report").text
    assert "Estimated value" not in report
    assert "No steam cost is set" in report


def shut_down(person, start: str, end: str) -> None:
    body = {"type": "shutdown", "start_local": start, "end_local": end}
    person.ok("POST", f"/columns/{person.column_id}/events", json=body)


def test_overlapping_shutdowns_over_all_data_leave_no_result(loaded):
    shut_down(loaded, "2026-05-20T00:00", "2026-06-15T00:00")
    shut_down(loaded, "2026-06-10T00:00", "2026-07-20T00:00")
    run = loaded.analyze()
    assert run["status"] == "done", run["error"]
    result = result_of(loaded, run)
    assert (result["periods"]["periods"], result["deviations"]) == ([], [])
    assert (run["summary"]["operating_hours"], run["summary"]["usable_share"]) == (0, 0)
    assert [(share["id"], share["hours"]) for share in run["summary"]["time_shares"]] == [
        ("shutdown", 24 * 24)
    ]
    assert loaded.ok("GET", f"/columns/{loaded.column_id}")["usable_share"] == 0


def test_a_run_says_that_events_or_column_settings_changed_later(analyzed):
    person, _ = analyzed
    column = f"/columns/{person.column_id}"

    def changed() -> list[tuple[bool, bool]]:
        listed = person.ok("GET", f"{column}/runs")
        return [(run["events_changed"], run["settings_changed"]) for run in listed]

    assert changed() == [(False, False)]
    body = {"type": "shutdown", "start_local": "2026-05-20T00:00", "end_local": "2026-05-20T06:00"}
    event = person.ok("POST", f"{column}/events", json=body)
    assert changed() == [(True, False)]
    person.ok("DELETE", f"/events/{event['id']}")
    assert changed() == [(False, False)]
    person.ok("PATCH", column, json={"lab_lag_minutes": 45})
    assert changed() == [(False, True)]
    person.analyze("quality")
    assert changed() == [(False, False), (False, True)]


def test_events_outside_the_data_change_nothing(analyzed):
    person, run = analyzed
    shut_down(person, "2025-01-01T00:00", "2025-02-01T00:00")
    shut_down(person, "2027-01-01T00:00", "2027-02-01T00:00")
    before, after = result_of(person, run), result_of(person, person.analyze())
    assert after["summary"] == before["summary"]
    assert after["quality"]["exclusions"] == before["quality"]["exclusions"]


def load_changed(person, plant, folder, kind: str, change) -> None:
    """Load the small plant after a change to the table of one file."""
    table = change(pd.read_csv(getattr(plant, kind)))
    table.to_csv(folder / f"{kind}.csv", index=False)
    person.load(replace(plant, **{kind: folder / f"{kind}.csv"}))


def test_three_days_of_data_are_not_enough_to_compare(engineer, plant, tmp_path):
    load_changed(engineer, plant, tmp_path, "historian", lambda table: table.head(3 * 96))
    result = result_of(engineer, engineer.analyze())
    assert result["deviations"] == []
    assert result["periods"]["periods"]
    assert {period["status"] for period in result["periods"]["periods"]} == {"insufficient"}
    assert all(period["reason"] for period in result["periods"]["periods"])
    assert result["summary"]["range_coverage"] is None


def test_old_laboratory_results_do_not_describe_new_operation(engineer, plant, tmp_path):
    def year_earlier(table):
        return table.assign(sample_time=table["sample_time"].str.replace("2026", "2025"))

    load_changed(engineer, plant, tmp_path, "lab", year_earlier)
    result = result_of(engineer, engineer.analyze())
    assert result["deviations"] == []
    assert {period["purity"] for period in result["periods"]["periods"]} == {None}
    assert "no_purity" in {share["id"] for share in result["summary"]["time_shares"]}


def test_a_late_report_still_belongs_to_its_sample_time(engineer, plant, tmp_path):
    late = "2026-08-01 00:00:00+0000"
    load_changed(engineer, plant, tmp_path, "lab", lambda table: table.assign(result_time=late))
    [deviation] = engineer.ok("GET", f"/runs/{engineer.analyze()['id']}/deviations")
    assert deviation["start"] <= deviation["purity_sampled_at"] < deviation["end"]


def test_purity_as_a_fraction_gives_the_same_result(engineer, plant, tmp_path):
    def as_fraction(table):
        return table.assign(value=table["value"] / 100, unit="kg/kg")

    load_changed(engineer, plant, tmp_path, "lab", as_fraction)
    engineer.map_tags(MEOH_D=("distillate_purity", "kg/kg"), MEOH_F=("feed_composition", "kg/kg"))
    [deviation] = engineer.ok("GET", f"/runs/{engineer.analyze()['id']}/deviations")
    assert deviation["purity"] == pytest.approx(99.7)
    assert deviation["kind"] == "high_steam"


def test_a_wrong_unit_shows_as_impossible_values(loaded):
    """10,000 kg/h that is mapped as t/h is more than any column can take."""
    loaded.map_tags(FI_101=("feed_flow", "t/h"))
    run = loaded.analyze()
    assert run["status"] == "done", run["error"]
    result = result_of(loaded, run)
    [feed] = [tag for tag in result["quality"]["tags"] if tag["meaning"] == "feed_flow"]
    assert (feed["good_share"], feed["impossible_count"]) == (0, READINGS_PER_TAG)
    assert result["deviations"] == []


def test_a_steam_meter_that_shows_only_zero_does_not_stop_the_analysis(engineer, plant, tmp_path):
    load_changed(engineer, plant, tmp_path, "historian", lambda table: table.assign(**{"FI-201": 0}))
    run = engineer.analyze()
    assert run["status"] == "done", run["error"]
    assert engineer.ok("GET", f"/runs/{run['id']}/deviations") == []


def test_one_reading_is_not_enough_and_the_message_says_so(engineer, tmp_path):
    path = tmp_path / "one.csv"
    path.write_text("Time,FI-101\n2026-06-01 00:00:00Z,10000\n", encoding="utf-8")
    engineer.upload("historian", path)
    run_worker(wait=False)
    engineer.map_tags()
    run = engineer.analyze("quality")
    assert (run["status"], run["error"]) == ("failed", "At least two readings are needed.")
    assert engineer.client.get(f"/api/runs/{run['id']}/quality").json()["code"] == "not_finished"
    assert engineer.ok("GET", f"/columns/{engineer.column_id}")["active_run_id"] is None
