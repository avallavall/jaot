"""A route gets a model from the access module, never with a query of its own.

A model filed in a workspace is closed to the rest of the organization, and an
archived one takes no changes. ``project_for`` decides both. Every hole found in
those rules was a route with its own copy of the query: right about the
organization, and silent about the rest.

This reads the source instead of calling the routes, because the route it is
here for has not been written yet. It cannot see a lookup that a route delegates
to ``app/services`` by handing it an id, so do not add one there. It does not see
a project reached through a join from another row either: hold that row to
``enforce_model_workspace``.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.contract

_ROOT = Path(__file__).resolve().parents[2]

_WATCHED = frozenset({"ModelProject", "ModelProjectVersion", "ModelProjectDataset"})

#: Where looking one up by id is the job.
_THE_DOOR = frozenset({"app/api/v2/_access.py", "app/api/deps.py"})

#: Many at once, to put the name of the model next to rows the caller already has.
#: Nothing of the model but its name (and its author) leaves these.
_NAMES_FOR_A_LIST = frozenset(
    {
        ("app/api/v2/triggers.py", "_model_names"),
        ("app/api/v2/routes/models/execution.py", "_attach_model_names"),
        ("app/api/v2/routes/admin/executions.py", "_model_names"),
    }
)


class _Lookups(ast.NodeVisitor):
    """Collects ``(function, line)`` of every lookup by id of a watched model."""

    def __init__(self, tree: ast.Module) -> None:
        self.found: list[tuple[str, int]] = []
        self._function = "<module>"
        self._queries: set[str] = set()
        self._names = {name: name for name in _WATCHED}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for name in node.names:
                    if name.name in _WATCHED and name.asname:
                        self._names[name.asname] = name.name
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
                model = self._model(self._unaliased(node.value))
                if model:
                    self._names[node.targets[0].id] = model
        self.visit(tree)

    @staticmethod
    def _unaliased(node: ast.expr) -> ast.expr:
        """``aliased(ModelProject)`` is still ModelProject."""
        if isinstance(node, ast.Call) and node.args:
            called = node.func.attr if isinstance(node.func, ast.Attribute) else None
            called = node.func.id if isinstance(node.func, ast.Name) else called
            if called == "aliased":
                return node.args[0]
        return node

    def _model(self, node: ast.AST) -> str | None:
        if isinstance(node, ast.Name):
            return self._names.get(node.id)
        if isinstance(node, ast.Attribute) and node.attr in _WATCHED:
            return node.attr
        return None

    def _is_id(self, node: ast.AST) -> bool:
        return (
            isinstance(node, ast.Attribute)
            and node.attr == "id"
            and self._model(node.value) is not None
        )

    def _is_parent_id(self, node: ast.AST) -> bool:
        """``ModelProjectVersion.model_project_id``, or the one of a dataset."""
        return (
            isinstance(node, ast.Attribute)
            and node.attr == "model_project_id"
            and self._model(node.value) is not None
        )

    @staticmethod
    def _of_a_row_in_hand(node: ast.AST) -> bool:
        """``project.id``: a project somebody loaded, against an id that just arrived."""
        return isinstance(node, ast.Attribute) and node.attr == "id"

    def _is_column(self, node: ast.AST) -> bool:
        """``ModelExecution.model_project_id``: the other side of a join."""
        if not isinstance(node, ast.Attribute):
            return False
        owner = node.value
        name = owner.id if isinstance(owner, ast.Name) else getattr(owner, "attr", "")
        return self._model(owner) is not None or name[:1].isupper()

    def _queries_one(self, node: ast.AST) -> bool:
        """Does this chain start in ``query(X)``, ``select(X)`` or a variable with one?"""
        while isinstance(node, (ast.Call, ast.Attribute)):
            if isinstance(node, ast.Call):
                func = node.func
                called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
                if called in ("query", "select") and any(
                    self._model(arg) or self._model(getattr(arg, "value", arg)) for arg in node.args
                ):
                    return True
                node = func
            else:
                node = node.value
        return isinstance(node, ast.Name) and node.id in self._queries

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        outer = self._function, self._queries
        self._function, self._queries = node.name, set()
        for child in ast.walk(node):
            if isinstance(child, ast.Assign) and self._queries_one(child.value):
                self._queries |= {t.id for t in child.targets if isinstance(t, ast.Name)}
        self.generic_visit(node)
        self._function, self._queries = outer

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Compare(self, node: ast.Compare) -> None:
        sides = [node.left, *node.comparators]
        if any(isinstance(op, ast.Eq) for op in node.ops):
            by_id = [side for side in sides if not self._is_id(side)]
            by_parent = [side for side in sides if not self._is_parent_id(side)]
            if (len(by_id) < len(sides) and not any(map(self._is_column, by_id))) or (
                len(by_parent) < len(sides)
                and not any(self._is_column(s) or self._of_a_row_in_hand(s) for s in by_parent)
            ):
                self.found.append((self._function, node.lineno))
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        if isinstance(func, ast.Attribute):
            by_id = {
                # db.get(X, id), and the older db.query(X).get(id)
                "get": (bool(node.args) and self._model(node.args[0]) is not None)
                or self._queries_one(func.value),
                "get_one": bool(node.args) and self._model(node.args[0]) is not None,
                "filter_by": any(
                    word.arg == "id"
                    or (word.arg == "model_project_id" and not self._of_a_row_in_hand(word.value))
                    for word in node.keywords
                )
                and self._queries_one(func.value),
                "in_": self._is_id(func.value),
            }
            if by_id.get(func.attr):
                self.found.append((self._function, node.lineno))
        self.generic_visit(node)


def _lookups(source: str) -> list[tuple[str, int]]:
    return _Lookups(ast.parse(source)).found


def _routes() -> dict[str, str]:
    files = [
        *(_ROOT / "app" / "api").rglob("*.py"),
        *(_ROOT / "app" / "domains").glob("*/routes/**/*.py"),
    ]
    return {
        path.relative_to(_ROOT).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(files)
    }


# CONTRACT-TEST: projects-are-loaded-in-one-place
#   No route looks up a model project, a version or a dataset by id outside
#   app/api/v2/_access.py and app/api/deps.py.
def test_no_route_looks_up_a_model_by_id() -> None:
    offenders = [
        f"{path}:{line} in {function}()"
        for path, source in _routes().items()
        if path not in _THE_DOOR
        for function, line in _lookups(source)
        if (path, function) not in _NAMES_FOR_A_LIST
    ]
    assert offenders == [], (
        "These look up a model project, a version or a dataset by id on their own. Ask "
        "app/api/v2/_access.py instead: project_for(..., ProjectUse.<what for>), then "
        "version_of / dataset_of. For a row that belongs to a model, "
        "enforce_model_workspace in app/api/deps.py.\n  " + "\n  ".join(offenders)
    )


def test_the_exceptions_are_still_there() -> None:
    """An exception for a function that is gone would cover the next one with its name."""
    routes = _routes()
    present = {(path, function) for path in routes for function, _ in _lookups(routes[path])}
    assert _NAMES_FOR_A_LIST <= present


def test_it_reads_the_routes_of_the_domains_too() -> None:
    assert any(path.startswith("app/domains/solver/routes/") for path in _routes())


def test_it_finds_the_lookups_where_they_are_allowed() -> None:
    """If the module's own queries went unseen, so would anybody else's."""
    routes = _routes()
    found = {function for function, _ in _lookups(routes["app/api/v2/_access.py"])}
    assert {"project_for", "version_of", "dataset_of", "dataset_for"} <= found
    assert _lookups(routes["app/api/deps.py"])


@pytest.mark.parametrize(
    "line",
    [
        "db.query(ModelProject).filter(ModelProject.id == project_id).first()",
        "db.query(ModelProject).filter(project_id == ModelProject.id).first()",
        "db.query(ModelProject.id).filter(ModelProject.id == body.project_id).first()",
        "db.query(ModelProjectVersion).filter(ModelProjectVersion.id == v, other).first()",
        "db.scalar(select(ModelProjectDataset).where(ModelProjectDataset.id == dataset_id))",
        "db.execute(select(P).where(and_(P.id == pid, P.organization_id == org.id)))",
        "db.query(Imported).filter(Imported.id == pid).first()",
        "db.query(models.ModelProject).filter(models.ModelProject.id == pid).first()",
        "db.query(ModelProject).filter_by(id=pid).first()",
        "db.query(ModelProject).options(defer(x)).filter_by(id=pid).first()",
        "db.query(ModelProject).get(pid)",
        "db.get(ModelProject, pid)",
        "db.get_one(ModelProjectVersion, vid)",
        "db.query(ModelProject).filter(ModelProject.id.in_([pid])).all()",
        # Its versions and its datasets, from the id of a project nobody checked.
        "db.query(ModelProjectVersion).filter(ModelProjectVersion.model_project_id == pid).all()",
        "db.query(ModelProjectDataset).filter_by(model_project_id=body.project_id).all()",
    ],
)
def test_it_catches_a_lookup_however_it_is_written(line: str) -> None:
    source = (
        "from app.models import ModelProject, ModelProject as Imported\n"
        "P = aliased(ModelProject)\n"
        f"async def route(db, pid):\n    return {line}\n"
    )
    assert _lookups(source) == [("route", 4)]


@pytest.mark.parametrize("lookup", ["q.filter_by(id=pid).first()", "q.get(pid)"])
def test_it_follows_a_query_kept_in_a_variable(lookup: str) -> None:
    source = (
        "def route(db, pid):\n"
        "    q = db.query(ModelProject)\n"
        "    q = q.options(defer(x))\n"
        f"    return {lookup}\n"
        "def another(db, pid):\n"
        "    q = db.query(ModelExecution)\n"
        f"    return {lookup}\n"
    )
    assert _lookups(source) == [("route", 4)]


@pytest.mark.parametrize(
    "line",
    [
        # Every model of an organization is a list, and has its own filter.
        "db.query(ModelProject).filter(ModelProject.organization_id == org.id).all()",
        # A join, not a lookup.
        "q.join(ModelProject, ModelProject.id == ModelExecution.model_project_id)",
        "q.join(P, ModelExecution.model_project_id == P.id)",
        # Rows that belong to a model go through enforce_model_workspace.
        "db.query(ModelExecution).filter(ModelExecution.model_project_id == pid).all()",
        "db.query(ModelExecution).filter(ModelExecution.id == eid).first()",
        # A project already in hand.
        "project.id == other_id",
        "db.query(ModelProjectDataset).filter(ModelProjectDataset.model_project_id == project.id)",
        "db.query(ModelProjectVersion).filter_by(model_project_id=project.id).all()",
        "payload.get('ModelProject', pid)",
    ],
)
def test_it_leaves_the_rest_alone(line: str) -> None:
    source = f"P = aliased(ModelProject)\ndef route(db, pid):\n    return {line}\n"
    assert _lookups(source) == []
