# Domain: Solver — UML Class Diagram

> First extracted bounded context. Protocols instead of ABCs; Protocol composition for multi-objective.

## Diagram

```mermaid
classDiagram
    class SolverCapabilities {
        +name: str
        +supports_continuous: bool
        +supports_integer: bool
        +supports_binary: bool
        +supports_quadratic: bool
        +supports_sensitivity: bool
        +supports_warm_start: bool
        +supports_multi_objective: bool
        +supports_progress: bool
    }

    class SolverAdapter {
        <<Protocol>>
        +capabilities: SolverCapabilities
        +is_available() bool
        +version() str|None
        +solve(problem, warm_start, on_progress) OptimizationResult
    }

    class CachedVersion {
        <<mixin>>
        +version() str|None
        #_read_version() str|None
    }

    class SCIPAdapter {
        +capabilities
        +is_available() bool
        #_read_version() str|None
        +solve(problem) OptimizationResult
    }

    class HiGHSAdapter {
        +capabilities
        +is_available() bool
        #_read_version() str|None
        +solve(problem) OptimizationResult
    }

    class CBCAdapter {
        +capabilities
        +binary_path() str|None
        +is_available() bool
        #_read_version() str|None
        +solve(problem) OptimizationResult
    }

    class GLPKAdapter {
        +capabilities
        +binary_path() str|None
        +is_available() bool
        #_read_version() str|None
        +solve(problem) OptimizationResult
    }

    class JAOSAdapter {
        +capabilities
        +is_available() bool
        #_read_version() str|None
        +solve(problem) OptimizationResult
    }

    class HexalyAdapter {
        +capabilities
        +is_available() bool
        #_read_version() str|None
        +solve(problem) OptimizationResult
    }

    class MultiObjectiveSolverAdapter {
        <<Protocol>>
        +solve_multi_objective(problem, config) list~ParetoPoint~
    }

    class SolverError {
        <<Exception>>
    }
    class SolverNotFoundError {
        <<Exception>>
    }
    class SolverUnavailableError {
        <<Exception>>
    }
    class SolverQueueMismatchError {
        <<Exception>>
    }
    class LinearOnlyError {
        <<Exception>>
        +code: str
        +params: dict
    }

    class OptimizationProblem {
        +objective: Objective
        +variables: list~Variable~
        +constraints: list~Constraint~
    }
    class OptimizationResult {
        +status: SolverStatus
        +objective_value: float|None
        +solution: dict|None
        +sensitivity: SensitivityResult|None
    }
    class ParetoPoint {
        +solution: dict
        +objective_values: dict
    }

    class SolverRegistry {
        -_adapters: dict~str, SolverAdapter~
        +register(name, adapter)
        +get(name) SolverAdapter
        +list_available() list~SolverCapabilities~
        +reset()
    }

    SolverError <|-- SolverNotFoundError
    SolverError <|-- SolverUnavailableError
    SolverError <|-- SolverQueueMismatchError
    SolverError <|-- LinearOnlyError

    SolverAdapter <|.. SCIPAdapter
    SolverAdapter <|.. HiGHSAdapter
    SolverAdapter <|.. CBCAdapter
    SolverAdapter <|.. GLPKAdapter
    SolverAdapter <|.. JAOSAdapter
    SolverAdapter <|.. HexalyAdapter
    SolverAdapter <|-- MultiObjectiveSolverAdapter

    CachedVersion <|-- SCIPAdapter
    CachedVersion <|-- HiGHSAdapter
    CachedVersion <|-- CBCAdapter
    CachedVersion <|-- GLPKAdapter
    CachedVersion <|-- JAOSAdapter
    CachedVersion <|-- HexalyAdapter

    SolverAdapter ..> SolverCapabilities
    SolverAdapter ..> OptimizationProblem
    SolverAdapter ..> OptimizationResult
    MultiObjectiveSolverAdapter ..> ParetoPoint
    SolverRegistry --> SolverAdapter
    SolverRegistry ..> SolverNotFoundError : raises
    SolverRegistry ..> SolverUnavailableError : raises
```

## Notes

- **`SolverAdapter`:** `typing.Protocol` without `@runtime_checkable` — static mypy is enough (PEP 544). `app/domains/solver/adapters/base.py`. `validate_license()` left the Protocol in Phase 7.4 / D-10: Hexaly loads the platform licence in `__init__` and fail-fasts, so there is no per-request gate.
- **`CachedVersion`:** the one place "ask the solver its version, once per process" is written. Inheritance rather than a fifth copy of the same four lines — that copy-paste is how HexalyAdapter ended up without a cache, re-reading package metadata on every solver listing. Two of the six start a child process to answer, so the cache is not cosmetic. `app/domains/solver/adapters/base.py`.
- **`CBCAdapter` / `GLPKAdapter`:** command-line solvers driven as separate processes, never linked (GLPK is GPLv3 and JAOT is Apache-2.0). They report their own absence through `is_available()`, so an image built without the binary simply does not list them.
- **`JAOSAdapter`:** the JAOS C library, loaded into the worker process through the ctypes binding in its wheel. It imports `jaos` lazily, so a process without the wheel still starts and `is_available()` returns False. Automatic routing never picks it: a user names it or selects it in the comparer.
- **`SolverCapabilities`:** `frozen=True` dataclass, immutable metadata per adapter.
- **Exceptions:** `SolverError` and four subclasses. `SolverQueueMismatchError` is raised by `_assert_queue_match()` if the container's `SOLVER_QUEUE` env var does not match the task's queue. `LinearOnlyError` (also a `ValueError`) is a linear-only solver refusing a quadratic model; it carries a `code` and `params` so the page can show the refusal in the reader's language.
- **`MultiObjectiveSolverAdapter`:** an opt-in extension. No adapter implements it today: all six set `supports_multi_objective=False`, and `SolverService` runs the weighted-sum and epsilon-constraint loops by calling `adapter.solve()` on scalarized subproblems.
- **Registry:** `SolverRegistry` is filled once by `register_default_adapters()` at startup and only read afterwards. `get()` lowercases the name. `reset()` clears it and is for tests.
- **Queue routing:** `resolve_queue(solver_name)` (`queue_routing.py`) maps each solver to its own queue: `"scip" → "solve_scip"`, `"highs" → "solve_highs"`, and likewise `solve_cbc`, `solve_glpk`, `solve_jaos`, `solve_hexaly`. Solver comparisons use `solve_compare`, which is not keyed by a solver.
- **Celery tasks:** `solve_async`, `solve_multi_objective_async` and `solve_model_async` in `app/domains/solver/tasks/solve_tasks.py` — they call `_assert_queue_match()` as the first statement inside the outer `try`.
