import pytest

from app.jobs.queue import run_worker

from .conftest import new_engineer
from .small_plant import HISTORIAN_TAGS, LAB_TESTS

ATTACK = "<script>alert(1)</script>"


@pytest.fixture(scope="module")
def report(plant):
    """The files of one engineer and their report. The tests only read them."""
    person = new_engineer()
    person.load(plant)
    person.ok("PATCH", f"/columns/{person.column_id}", json={"name": f"T-100 {ATTACK}"})
    [deviation] = person.ok("GET", f"/runs/{person.analyze()['id']}/deviations")
    review = {"conclusion": "known", "comment": f"Trap {ATTACK}"}
    person.ok("PUT", f"/deviations/{deviation['id']}/review", json=review)
    return person.files, person.client.get(f"/api/deviations/{deviation['id']}/report")


def test_the_report_holds_the_evidence_and_the_method(report):
    files, response = report
    html = response.text
    for file in files.values():
        assert file["sha256"] in html
    for expected in (
        "Investigate.",
        "What to check next",
        "limit 99.5 wt%",
        "Off-spec share",
        "Expected range",
        "Already known",
        "not approved by an engineer",
        "FI-201",
        "Fewest comparable periods",
        "Europe/Berlin",
        "Estimated value",
        "<svg",
    ):
        assert expected in html
    assert "caused by" not in html
    assert "wasted" not in html


def test_names_from_plant_files_cannot_run_code(engineer, plant, tmp_path):
    """Everything here comes from outside: file names, tag names, test names, and grade names."""
    attack = "\"><img src=x onerror=alert(1)>'"
    engineer.ok(
        "PATCH",
        f"/columns/{engineer.column_id}",
        json={
            "product": f"Product {attack}",
            "grades": [{"name": f"Grade {attack}", "min_purity": 99.5}],
            "initial_grade": f"Grade {attack}",
        },
    )
    changed = {}
    for kind, name in (("historian", "FI-201"), ("lab", "MEOH-D")):
        # The file name has no characters that Windows forbids, so the test also runs there.
        changed[kind] = tmp_path / f"{kind} & 'copy'.csv"
        text = getattr(plant, kind).read_text(encoding="utf-8")
        quoted = '"' + f"{name} {attack}".replace('"', '""') + '"'
        changed[kind].write_text(text.replace(name, quoted), encoding="utf-8")
        engineer.upload(kind, changed[kind])
    run_worker(wait=False)
    known = HISTORIAN_TAGS | LAB_TESTS
    items = [
        {"tag_id": tag["id"], "meaning": meaning, "unit": unit}
        for tag in engineer.ok("GET", f"/columns/{engineer.column_id}/tags")["tags"]
        for meaning, unit in [known[tag["name"].split()[0]]]
    ]
    engineer.ok("PUT", f"/columns/{engineer.column_id}/mapping", json={"items": items})
    [deviation] = engineer.ok("GET", f"/runs/{engineer.analyze()['id']}/deviations")
    html = engineer.client.get(f"/api/deviations/{deviation['id']}/report").text
    assert "<img" not in html
    for name in ("Product", "Grade", "FI-201", "MEOH-D"):
        assert f"{name} &#34;&gt;&lt;img src=x onerror=alert(1)&gt;&#39;" in html
    assert "historian &amp; &#39;copy&#39;.csv" in html


def test_the_report_is_a_download_and_cannot_run_code(report):
    _, response = report
    assert response.headers["content-disposition"].startswith("attachment")
    assert ATTACK not in response.text
    assert "&lt;script&gt;" in response.text
