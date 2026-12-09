"""Dynamic reactive dependency graph engine (Python 3.10+, stdlib only).

Exports:
    CycleError: Raised on static/dynamic computed dependency cycles or infinite
        synchronous effect update loops.
    ReactiveGraph: Core reactive graph supporting signals, lazy glitch-free
        computed nodes, side-effect observers with cleanup, and nested
        transactional batches with savepoint rollback.
"""

from __future__ import annotations

from typing import Any, Callable, Generic, NamedTuple, TypeVar

__all__ = ["CycleError", "ReactiveGraph", "Signal", "Computed"]

T = TypeVar("T")

_UNSET: Any = object()

# Node freshness states
_CLEAN = 0
_CHECK = 1
_DIRTY = 2

# Loop-detection guards for synchronous cascading effects
_MAX_EFFECT_REENTRIES = 256
_MAX_FLUSH_WAVES = 10_000


class CycleError(Exception):
    """Raised when a cyclic dependency or infinite synchronous effect loop is detected."""


def _strict_equal(a: Any, b: Any) -> bool:
    """Strict type + value equivalence (e.g. 1 != True, 0 != False, 0 != 0.0)."""
    return type(a) is type(b) and bool(a == b)


class _DepRecord(NamedTuple):
    """Snapshot of an upstream dependency observed during a consumer's last run."""

    version: int
    value: Any
    has_error: bool


class _ComputedSnapshot(NamedTuple):
    """Transactional savepoint snapshot of a Computed node's mutable state."""

    state: int
    has_value: bool
    value: Any
    has_error: bool
    version: int
    dirty_write_epoch: int
    deps: dict[Signal[Any] | Computed[Any], _DepRecord]


class _BatchFrame:
    """Undo log and deferred effect set for one nesting level of ReactiveGraph.batch."""

    __slots__ = ("signal_undo", "computed_undo", "effect_undo", "pending_effects")

    def __init__(self) -> None:
        self.signal_undo: dict[Signal[Any], Any] = {}
        self.computed_undo: dict[Computed[Any], _ComputedSnapshot] = {}
        self.effect_undo: dict[_Effect, int] = {}
        self.pending_effects: set[_Effect] = set()


def _dep_changed(dep: Signal[Any] | Computed[Any], rec: _DepRecord) -> bool:
    """Return True iff `dep` currently differs from the recorded observation `rec`."""
    if dep._version == rec.version and dep._has_error == rec.has_error:
        return False
    if dep._has_error != rec.has_error:
        return True
    if dep._has_error:
        return True
    return not _strict_equal(dep._value, rec.value)


class Signal(Generic[T]):
    """Mutable reactive source cell."""

    __slots__ = ("_graph", "_value", "_version", "_subs")

    _state: int = _CLEAN
    _has_error: bool = False

    def __init__(self, graph: ReactiveGraph, initial_value: T) -> None:
        self._graph = graph
        self._value: T = initial_value
        self._version: int = 0
        self._subs: set[Computed[Any] | _Effect] = set()

    def get(self) -> T:
        """Read the current signal value and register a dependency if tracked."""
        self._graph._track_node(self)
        return self._value

    def set(self, new_value: T) -> None:
        """Update the signal value if strictly different from the current value."""
        if _strict_equal(self._value, new_value):
            return
        graph = self._graph
        if graph._batch_stack:
            frame = graph._batch_stack[-1]
            if self not in frame.signal_undo:
                frame.signal_undo[self] = self._value
        self._value = new_value
        self._version += 1
        graph._write_epoch += 1
        graph._clear_transient_errors()
        graph._propagate_dirty(self)
        if not graph._batch_stack and not graph._flushing and graph._pending_effects:
            graph._flush()


class Computed(Generic[T]):
    """Lazy, memoized, glitch-free derived reactive node."""

    __slots__ = (
        "_graph",
        "_fn",
        "_state",
        "_has_value",
        "_value",
        "_has_error",
        "_error",
        "_version",
        "_deps",
        "_subs",
        "_evaluating",
        "_notified_epoch",
        "_dirty_write_epoch",
        "_err_epoch",
    )

    def __init__(self, graph: ReactiveGraph, fn: Callable[[], T]) -> None:
        self._graph = graph
        self._fn = fn
        self._state: int = _DIRTY
        self._has_value: bool = False
        self._value: Any = _UNSET
        self._has_error: bool = False
        self._error: BaseException | None = None
        self._version: int = 0
        self._deps: dict[Signal[Any] | Computed[Any], _DepRecord] = {}
        self._subs: set[Computed[Any] | _Effect] = set()
        self._evaluating: bool = False
        self._notified_epoch: int = -1
        self._dirty_write_epoch: int = 0
        self._err_epoch: int = 0

    def _replace_deps(
        self, new_deps: dict[Signal[Any] | Computed[Any], _DepRecord]
    ) -> None:
        old_deps = self._deps
        added = False
        if old_deps:
            for dep in old_deps:
                if dep not in new_deps:
                    dep._subs.discard(self)
        for dep in new_deps:
            if dep not in old_deps:
                dep._subs.add(self)
                added = True
        self._deps = new_deps
        if added:
            self._graph._prop_epoch += 1

    def _record_error(self, exc: BaseException) -> None:
        graph = self._graph
        self._state = _DIRTY
        self._has_error = True
        self._error = exc
        self._version += 1
        self._err_epoch = graph._err_epoch
        graph._errored_nodes.append(self)

    def get(self) -> T:
        """Return the up-to-date computed value, evaluating lazily as needed."""
        graph = self._graph
        if self._evaluating:
            err = CycleError("Cyclic dependency detected in computed graph")
            err._cycle_node = self  # type: ignore[attr-defined]
            raise err

        if self._err_epoch == graph._err_epoch and self._error is not None:
            graph._track_node(self)
            raise self._error

        if self._state != _CLEAN:
            graph._read_depth += 1
            try:
                self._update()
            except BaseException:
                graph._track_node(self)
                raise
            finally:
                graph._read_depth -= 1
                if graph._read_depth == 0 and not graph._flushing:
                    graph._clear_transient_errors()

        graph._track_node(self)
        return self._value  # type: ignore[no-any-return]

    def _update(self) -> None:
        if self._state == _CLEAN:
            return
        graph = self._graph
        if self._evaluating:
            err = CycleError("Cyclic dependency detected in computed graph")
            err._cycle_node = self  # type: ignore[attr-defined]
            raise err

        if self._err_epoch == graph._err_epoch and self._error is not None:
            raise self._error

        if graph._batch_stack:
            graph._snapshot_computed(self)

        self._evaluating = True
        try:
            need_recompute = (
                self._state == _DIRTY or not self._has_value or self._has_error
            )
            if not need_recompute:
                prev_deps = graph._active_deps
                graph._active_deps = None
                try:
                    for dep, rec in list(self._deps.items()):
                        if isinstance(dep, Computed) and dep._state != _CLEAN:
                            try:
                                dep._update()
                            except CycleError as exc:
                                cycle_node = getattr(exc, "_cycle_node", None)
                                if cycle_node is not None and cycle_node._evaluating:
                                    self._record_error(exc)
                                    raise
                                need_recompute = True
                                break
                            except Exception:
                                need_recompute = True
                                break
                        if _dep_changed(dep, rec):
                            need_recompute = True
                            break
                        if dep._version != rec.version:
                            self._deps[dep] = _DepRecord(
                                dep._version, rec.value, rec.has_error
                            )
                finally:
                    graph._active_deps = prev_deps

            if not need_recompute:
                self._state = _CLEAN
                return

            new_deps: dict[Signal[Any] | Computed[Any], _DepRecord] = {}
            prev_deps = graph._active_deps
            graph._active_deps = new_deps
            try:
                new_val = self._fn()
            except BaseException as exc:
                if new_deps:
                    self._replace_deps(new_deps)
                if isinstance(exc, Exception):
                    self._record_error(exc)
                else:
                    self._state = _DIRTY
                raise
            finally:
                graph._active_deps = prev_deps

            self._replace_deps(new_deps)
            changed = (
                not self._has_value
                or self._has_error
                or not _strict_equal(self._value, new_val)
            )
            if changed:
                self._value = new_val
                self._has_value = True
                self._has_error = False
                self._error = None
                self._err_epoch = 0
                self._version += 1
            self._state = _CLEAN
        finally:
            self._evaluating = False


class _Effect:
    """Side-effect observer with automatic cleanup and idempotent disposal."""

    __slots__ = (
        "_graph",
        "_fn",
        "_id",
        "_state",
        "_disposed",
        "_cleanup",
        "_deps",
        "_notified_epoch",
    )

    def __init__(
        self, graph: ReactiveGraph, fn: Callable[[], Any], effect_id: int
    ) -> None:
        self._graph = graph
        self._fn = fn
        self._id = effect_id
        self._state: int = _CLEAN
        self._disposed: bool = False
        self._cleanup: Callable[[], Any] | None = None
        self._deps: dict[Signal[Any] | Computed[Any], _DepRecord] = {}
        self._notified_epoch: int = -1

    def _replace_deps(
        self, new_deps: dict[Signal[Any] | Computed[Any], _DepRecord]
    ) -> None:
        old_deps = self._deps
        added = False
        if old_deps:
            for dep in old_deps:
                if dep not in new_deps:
                    dep._subs.discard(self)
        for dep in new_deps:
            if dep not in old_deps:
                dep._subs.add(self)
                added = True
        self._deps = new_deps
        if added:
            self._graph._prop_epoch += 1

    def _detach_all(self) -> None:
        if self._deps:
            for dep in self._deps:
                dep._subs.discard(self)
            self._deps = {}

    def _run_cleanup(self) -> None:
        cleanup = self._cleanup
        if cleanup is None:
            return
        self._cleanup = None
        graph = self._graph
        prev_deps = graph._active_deps
        graph._active_deps = None
        try:
            cleanup()
        finally:
            graph._active_deps = prev_deps

    def dispose(self) -> None:
        """Idempotently dispose this effect and execute any pending cleanup once."""
        if self._disposed:
            return
        self._disposed = True
        self._state = _CLEAN
        self._detach_all()
        self._run_cleanup()

    def _should_rerun(self) -> bool:
        """Validate dependencies in order and return True iff any dependency changed."""
        if self._disposed or self._state == _CLEAN:
            return False
        graph = self._graph
        changed = False
        prev_deps = graph._active_deps
        graph._active_deps = None
        try:
            for dep, rec in list(self._deps.items()):
                if isinstance(dep, Computed) and dep._state != _CLEAN:
                    try:
                        dep._update()
                    except Exception:
                        changed = True
                        break
                if _dep_changed(dep, rec):
                    changed = True
                    break
                if dep._version != rec.version:
                    self._deps[dep] = _DepRecord(
                        dep._version, rec.value, rec.has_error
                    )
        finally:
            graph._active_deps = prev_deps

        if not changed:
            self._state = _CLEAN
            return False
        return True

    def _execute(self, initial: bool) -> None:
        graph = self._graph
        new_deps: dict[Signal[Any] | Computed[Any], _DepRecord] = {}
        prev_deps = graph._active_deps
        graph._active_deps = new_deps
        self._state = _CLEAN
        graph._prop_epoch += 1
        write_epoch_before = graph._write_epoch
        try:
            res = self._fn()
        except BaseException:
            if initial:
                self._detach_all()
                self._disposed = True
                self._cleanup = None
            elif new_deps:
                self._replace_deps(new_deps)
            raise
        finally:
            graph._active_deps = prev_deps
            graph._prop_epoch += 1

        if self._disposed:
            self._detach_all()
            if callable(res):
                prev_d = graph._active_deps
                graph._active_deps = None
                try:
                    res()
                finally:
                    graph._active_deps = prev_d
            return

        self._replace_deps(new_deps)
        self._cleanup = res if callable(res) else None

        # Detect writes made during fn() that invalidated dependencies already read.
        if graph._write_epoch != write_epoch_before:
            for dep, rec in self._deps.items():
                if _dep_changed(dep, rec):
                    self._state = _CHECK
                    graph._enqueue_effect(self)
                    break
                if isinstance(dep, Computed):
                    if (not rec.has_error and dep._state != _CLEAN) or (
                        rec.has_error and dep._dirty_write_epoch > write_epoch_before
                    ):
                        self._state = _CHECK
                        graph._enqueue_effect(self)
                        break


class ReactiveGraph:
    """Fine-grained dynamic reactive dependency graph engine."""

    __slots__ = (
        "_active_deps",
        "_batch_stack",
        "_flushing",
        "_pending_effects",
        "_prop_epoch",
        "_write_epoch",
        "_err_epoch",
        "_errored_nodes",
        "_read_depth",
        "_next_effect_id",
    )

    def __init__(self) -> None:
        self._active_deps: dict[Signal[Any] | Computed[Any], _DepRecord] | None = None
        self._batch_stack: list[_BatchFrame] = []
        self._flushing: bool = False
        self._pending_effects: set[_Effect] = set()
        self._prop_epoch: int = 0
        self._write_epoch: int = 0
        self._err_epoch: int = 1
        self._errored_nodes: list[Computed[Any]] = []
        self._read_depth: int = 0
        self._next_effect_id: int = 0

    def signal(self, initial_value: T) -> Signal[T]:
        """Create a mutable signal initialized with `initial_value`."""
        return Signal(self, initial_value)

    def computed(self, fn: Callable[[], T]) -> Computed[T]:
        """Create a lazy memoized derived node computed by zero-arg `fn`."""
        return Computed(self, fn)

    def effect(self, fn: Callable[[], Any]) -> Callable[[], None]:
        """Create a side-effect observer, run `fn()` synchronously, and return `dispose()`."""
        eff = _Effect(self, fn, self._next_effect_id)
        self._next_effect_id += 1
        self._prop_epoch += 1

        owns_flush = not self._batch_stack and not self._flushing
        if owns_flush:
            self._flushing = True
        try:
            eff._execute(initial=True)
            if owns_flush and self._pending_effects:
                self._drain_flush(initial_counts={eff: 1})
        except BaseException:
            eff._detach_all()
            eff._disposed = True
            eff._cleanup = None
            raise
        finally:
            if owns_flush:
                self._pending_effects.clear()
                self._flushing = False
                self._prop_epoch += 1
                if self._read_depth == 0:
                    self._clear_transient_errors()

        return eff.dispose

    def batch(self, fn: Callable[[], T]) -> T:
        """Execute `fn()` in an atomic nested transaction with savepoint rollback."""
        frame = _BatchFrame()
        self._batch_stack.append(frame)
        try:
            result = fn()
        except BaseException:
            self._batch_stack.pop()
            self._rollback_batch(frame)
            raise

        self._batch_stack.pop()
        if self._batch_stack:
            parent = self._batch_stack[-1]
            for sig, old_val in frame.signal_undo.items():
                if sig not in parent.signal_undo:
                    parent.signal_undo[sig] = old_val
            for comp, snap in frame.computed_undo.items():
                if comp not in parent.computed_undo:
                    parent.computed_undo[comp] = snap
            for eff, old_state in frame.effect_undo.items():
                if eff not in parent.effect_undo:
                    parent.effect_undo[eff] = old_state
            parent.pending_effects.update(frame.pending_effects)
        else:
            self._pending_effects.update(frame.pending_effects)
            if not self._flushing and self._pending_effects:
                self._flush()
        return result

    def _clear_transient_errors(self) -> None:
        if self._errored_nodes:
            for node in self._errored_nodes:
                node._error = None
            self._errored_nodes.clear()
            self._err_epoch += 1

    def _track_node(self, dep: Signal[Any] | Computed[Any]) -> None:
        active_deps = self._active_deps
        if active_deps is not None and dep not in active_deps:
            active_deps[dep] = _DepRecord(
                dep._version,
                _UNSET if dep._has_error else dep._value,
                dep._has_error,
            )

    def _snapshot_computed(self, comp: Computed[Any]) -> None:
        frame = self._batch_stack[-1]
        if comp not in frame.computed_undo:
            frame.computed_undo[comp] = _ComputedSnapshot(
                state=comp._state,
                has_value=comp._has_value,
                value=comp._value,
                has_error=comp._has_error,
                version=comp._version,
                dirty_write_epoch=comp._dirty_write_epoch,
                deps=dict(comp._deps),
            )

    def _snapshot_effect(self, eff: _Effect) -> None:
        frame = self._batch_stack[-1]
        if eff not in frame.effect_undo:
            frame.effect_undo[eff] = eff._state

    def _enqueue_effect(self, eff: _Effect) -> None:
        if eff._disposed:
            return
        if self._batch_stack:
            self._batch_stack[-1].pending_effects.add(eff)
        else:
            self._pending_effects.add(eff)

    def _propagate_dirty(self, source: Signal[Any]) -> None:
        if not source._subs:
            return
        epoch = self._prop_epoch
        in_batch = bool(self._batch_stack)
        target_effects = (
            self._batch_stack[-1].pending_effects
            if in_batch
            else self._pending_effects
        )

        stack: list[Computed[Any] | _Effect] = list(source._subs)
        while stack:
            node = stack.pop()
            if isinstance(node, _Effect):
                if node._disposed:
                    continue
                if node._state != _CLEAN and node._notified_epoch == epoch:
                    continue
                if in_batch:
                    self._snapshot_effect(node)
                node._state = _CHECK
                node._notified_epoch = epoch
                target_effects.add(node)
            else:
                if node._state != _CLEAN and node._notified_epoch == epoch:
                    continue
                if in_batch:
                    self._snapshot_computed(node)
                if node._state == _CLEAN:
                    node._state = _CHECK
                node._notified_epoch = epoch
                node._dirty_write_epoch = self._write_epoch
                if node._subs:
                    stack.extend(node._subs)

    def _rollback_batch(self, frame: _BatchFrame) -> None:
        for sig, old_val in frame.signal_undo.items():
            sig._value = old_val
            sig._version += 1

        for comp, snap in frame.computed_undo.items():
            for dep in comp._deps:
                if dep not in snap.deps:
                    dep._subs.discard(comp)
            for dep in snap.deps:
                if dep not in comp._deps:
                    dep._subs.add(comp)
            comp._deps = dict(snap.deps)
            comp._state = snap.state
            comp._has_value = snap.has_value
            comp._value = snap.value
            comp._has_error = snap.has_error
            comp._error = None
            comp._err_epoch = 0
            comp._version = snap.version
            comp._dirty_write_epoch = snap.dirty_write_epoch

        for eff, old_state in frame.effect_undo.items():
            if not eff._disposed:
                eff._state = old_state

        self._prop_epoch += 1
        self._clear_transient_errors()

    def _flush(self) -> None:
        if self._flushing:
            return
        self._flushing = True
        try:
            self._drain_flush()
        finally:
            self._pending_effects.clear()
            self._flushing = False
            self._prop_epoch += 1
            if self._read_depth == 0:
                self._clear_transient_errors()

    def _drain_flush(self, initial_counts: dict[_Effect, int] | None = None) -> None:
        run_counts: dict[_Effect, int] = dict(initial_counts) if initial_counts else {}
        waves = 0
        while self._pending_effects:
            waves += 1
            if waves > _MAX_FLUSH_WAVES:
                raise CycleError("Infinite synchronous effect loop detected")
            wave = sorted(self._pending_effects, key=lambda e: e._id)
            self._pending_effects.clear()
            self._prop_epoch += 1
            for eff in wave:
                if eff._disposed or eff._state == _CLEAN:
                    continue
                if not eff._should_rerun():
                    continue
                count = run_counts.get(eff, 0) + 1
                if count > _MAX_EFFECT_REENTRIES:
                    raise CycleError("Infinite synchronous effect loop detected")
                run_counts[eff] = count
                eff._run_cleanup()
                if eff._disposed:
                    continue
                eff._execute(initial=False)