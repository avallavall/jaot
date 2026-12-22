"""CI runs the backend suite in parts. Together they must be the whole suite.

A file left out of every part would never run again, and CI would stay green.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from scripts import ci_test_parts as parts

FILES = parts.all_files()
SECONDS = json.loads(parts.DURATIONS.read_text(encoding="utf-8"))


# CONTRACT-TEST: every backend test file runs in exactly one part of the CI
def test_the_parts_are_the_whole_suite() -> None:
    shared = parts.split(FILES, SECONDS, of=4)

    assert Counter(path for part in shared for path in part) == Counter(FILES)
    assert Path(__file__).relative_to(parts.ROOT).as_posix() in FILES


def test_a_new_file_is_shared_out_without_touching_the_durations() -> None:
    shared = parts.split([*FILES, "tests/test_brand_new.py"], SECONDS, of=4)

    assert sum(part.count("tests/test_brand_new.py") for part in shared) == 1


def test_a_deleted_file_is_in_no_part() -> None:
    shared = parts.split(["tests/test_a.py"], {"tests/test_a.py": 1, "tests/test_gone.py": 9}, of=2)

    assert shared == [["tests/test_a.py"], []]


def test_the_files_are_shared_by_time_and_not_by_number() -> None:
    seconds = {"slow.py": 90.0, "a.py": 30.0, "b.py": 30.0, "c.py": 30.0}

    assert parts.split(seconds, seconds, of=2) == [["slow.py"], ["a.py", "b.py", "c.py"]]


def test_no_part_is_much_longer_than_the_rest() -> None:
    """The slowest part decides how long CI takes, so the balance is the point."""
    known = [path for path in FILES if path in SECONDS]
    load = [sum(SECONDS[path] for path in part) for part in parts.split(known, SECONDS, of=4)]

    assert max(load) <= 1.1 * sum(load) / 4


@pytest.mark.parametrize(
    ("ran", "expected"),
    [
        ({"1": ["a.py"], "2": ["b.py"]}, []),
        ({"1": ["a.py"], "2": []}, ["in no part: b.py"]),
        ({"1": ["a.py", "b.py"], "2": ["b.py"]}, ["in 2 parts: b.py"]),
        ({"1": ["a.py", "b.py"], "2": ["c.py"]}, ["does not exist: c.py"]),
        ({"1": ["a.py", "b.py"]}, ["2 parts expected, 1 reported: ['1']"]),
    ],
    ids=["complete", "missing", "repeated", "unknown", "a part did not report"],
)
def test_the_check_after_the_run_names_what_is_wrong(
    ran: dict[str, list[str]], expected: list[str]
) -> None:
    assert parts.problems(ran, ["a.py", "b.py"], of=2) == expected


def test_the_check_fails_the_job(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    shared = parts.split(FILES, SECONDS, of=4)
    for number, part in enumerate(shared, start=1):
        (tmp_path / f"files-{number}.txt").write_text("\n".join(part), encoding="utf-8")
    assert parts.main(["--check", str(tmp_path), "--of", "4"]) == 0

    (tmp_path / "files-3.txt").write_text("\n".join(shared[2][1:]), encoding="utf-8")

    assert parts.main(["--check", str(tmp_path), "--of", "4"]) == 1
    assert f"::error::in no part: {shared[2][0]}" in capsys.readouterr().out


def test_durations_are_read_per_file_and_not_per_class(tmp_path: Path) -> None:
    report = tmp_path / "junit.xml"
    report.write_text(
        "<testsuites><testsuite>"
        '<testcase classname="tests.api.test_a" name="one" time="1.25"/>'
        '<testcase classname="tests.api.test_a.TestThing" name="two" time="2.0"/>'
        '<testcase classname="tests.test_b" name="three" time="0.5"/>'
        "</testsuite></testsuites>",
        encoding="utf-8",
    )

    seconds = parts.durations_from([report], ["tests/api/test_a.py", "tests/test_b.py"])

    assert seconds == {"tests/api/test_a.py": 3.2, "tests/test_b.py": 0.5}
