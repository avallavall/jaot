"""Share the backend test files out between the parts CI runs at the same time.

    python scripts/ci_test_parts.py --part 1 --of 4        # the files of one part
    python scripts/ci_test_parts.py --check parts --of 4   # did the parts run every file once?
    python scripts/ci_test_parts.py --record a.xml b.xml   # new durations, from JUnit reports

The files are shared by how long they take, not by how many there are: ten of the 283
take more than a third of the time. The durations are in ``ci_test_durations.json``
and only affect the balance. The files themselves come from the disk, so a new one is in
a part without anybody adding it anywhere, and one missing from the JSON counts as the
median. Record them from the JUnit reports of a CI run (each part uploads its own): on
another computer the files take other times, and the parts come out uneven.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DURATIONS = Path(__file__).with_name("ci_test_durations.json")


def all_files(root: Path = ROOT) -> list[str]:
    """Every file pytest collects: ``python_files`` in pyproject.toml is ``test_*.py``."""
    return sorted(p.relative_to(root).as_posix() for p in (root / "tests").rglob("test_*.py"))


def split(files: Iterable[str], seconds: Mapping[str, float], of: int) -> list[list[str]]:
    """Longest file first, each into the part with the least work so far."""
    unknown = statistics.median(seconds.values()) if seconds else 1.0
    parts: list[list[str]] = [[] for _ in range(of)]
    load = [0.0] * of
    for path in sorted(files, key=lambda f: (-seconds.get(f, unknown), f)):
        lightest = load.index(min(load))
        parts[lightest].append(path)
        load[lightest] += seconds.get(path, unknown)
    return parts


def problems(ran: Mapping[str, list[str]], files: Iterable[str], of: int) -> list[str]:
    """What is wrong with the parts that ran. Empty when every file ran exactly once."""
    found = []
    if len(ran) != of:
        found.append(f"{of} parts expected, {len(ran)} reported: {sorted(ran)}")
    times = Counter(path for part in ran.values() for path in part)
    expected = set(files)
    found += [f"in no part: {path}" for path in sorted(expected - times.keys())]
    found += [f"does not exist: {path}" for path in sorted(times.keys() - expected)]
    found += [f"in {n} parts: {path}" for path, n in sorted(times.items()) if n > 1]
    return found


def durations_from(reports: Iterable[Path], files: Iterable[str]) -> dict[str, float]:
    """Seconds per file, from the ``classname`` of each JUnit test case."""
    known = {path.removesuffix(".py").replace("/", "."): path for path in files}
    totals: defaultdict[str, float] = defaultdict(float)
    for report in reports:
        for case in ET.parse(report).iter("testcase"):
            module = case.get("classname", "")
            while module and module not in known:
                module = module.rpartition(".")[0]  # drop the test class
            if module:
                totals[known[module]] += float(case.get("time", 0))
    return {path: round(total, 1) for path, total in sorted(totals.items())}


def _check(folder: Path, of: int) -> int:
    ran = {p.name: p.read_text(encoding="utf-8").split() for p in folder.glob("files-*.txt")}
    found = problems(ran, all_files(), of)
    for line in found:
        print(f"::error::{line}")
    if found:
        return 1
    tests = {
        report.name: sum(1 for _ in ET.parse(report).iter("testcase"))
        for report in sorted(folder.glob("junit-*.xml"))
    }
    print(f"{sum(map(len, ran.values()))} files, each in one part. Tests: {tests}")
    print(f"{sum(tests.values())} tests in total")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--part", type=int, help="print the files of this part, from 1")
    action.add_argument("--check", type=Path, help="folder with the reports of every part")
    action.add_argument("--record", type=Path, nargs="+", help="JUnit reports to read")
    parser.add_argument("--of", type=int, default=4, help="how many parts there are")
    args = parser.parse_args(argv)

    if args.check:
        return _check(args.check, args.of)
    if args.record:
        seconds = durations_from(args.record, all_files())
        DURATIONS.write_text(json.dumps(seconds, indent=2) + "\n", encoding="utf-8", newline="\n")
        return 0
    if not 1 <= args.part <= args.of:
        parser.error(f"--part goes from 1 to {args.of}")
    seconds = json.loads(DURATIONS.read_text(encoding="utf-8"))
    print("\n".join(split(all_files(), seconds, args.of)[args.part - 1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
