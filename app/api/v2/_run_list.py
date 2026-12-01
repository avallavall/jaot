"""Filter, search and sort options shared by the lists of runs.

The executions list and a trigger's run history showed runs newest first and
nothing else. With five solvers nobody could find "the JAOS runs", or the
slowest run, or the run of a given model. Both lists take the same options, and
every value is checked against a fixed list, so a caller can never name a
column to sort by.
"""

from __future__ import annotations

from typing import Any, Literal

from sqlalchemy.sql.elements import ColumnElement

from app.domains.solver.queue_routing import SOLVER_QUEUE_MAP

#: The solvers a run can be filtered by: every solver JAOT can run. "auto" is
#: not one of them. Every enqueue path resolves it before it writes the row.
#: An empty value means no filter, as it does for status and origin.
SOLVER_FILTER_PATTERN = "^(" + "|".join(sorted(SOLVER_QUEUE_MAP)) + ")?$"

#: The columns a list of runs can be sorted by. ``execution_time_ms`` is the
#: run's duration.
RunSortBy = Literal["created_at", "execution_time_ms", "objective_value"]
SortOrder = Literal["asc", "desc"]

#: The longest search text accepted. An execution id is 36 characters and a
#: model name 255; nobody types more than this into a search box.
SEARCH_MAX_LENGTH = 100


#: The escape character ``like_pattern`` uses. Pass it as ``escape=`` to ILIKE.
LIKE_ESCAPE = "\\"


def like_pattern(term: str) -> str:
    """``%term%`` for an ILIKE, with the LIKE wildcards in ``term`` escaped.

    Execution ids contain underscores, and ``_`` matches any character in LIKE.
    Escaped, "exe_1" finds ids that contain "exe_1" and nothing else.
    """
    escaped = (
        term.replace(LIKE_ESCAPE, LIKE_ESCAPE * 2)
        .replace("%", LIKE_ESCAPE + "%")
        .replace("_", LIKE_ESCAPE + "_")
    )
    return f"%{escaped}%"


def sort_clauses(
    column: ColumnElement[Any],
    order: SortOrder,
    *tiebreakers: ColumnElement[Any],
) -> list[Any]:
    """The ORDER BY for a nullable sort column: runs without a value last, then ties.

    A failed run has no objective and sometimes no duration. Sorting them first
    in either direction would fill the first page with dashes. The tiebreakers
    keep the order stable from one page to the next.

    Not for the creation date. It is never null, and a plain ``DESC`` there is
    what lets PostgreSQL read the page straight off the (organization, date)
    index. ``DESC NULLS LAST`` does not match that index's order.
    """
    primary = column.asc() if order == "asc" else column.desc()
    return [primary.nullslast(), *(tiebreaker.desc() for tiebreaker in tiebreakers)]
