from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any, Callable, TypeVar

T = TypeVar("T")

_UNSET: Any = object()

_CLEAN = 0
_CHECK = 1
_DIRTY = 2

_UNDO_SIGNAL = 0
_UNDO_STATE = 1
_UNDO_COMPUTED_VAL = 2
_UNDO_DEPS = 3

_MAX_EFFECT_ITERATIONS = 100


class CycleError(Exception):
    """Raised when a dependency cycle or infinite effect loop is detected."""


def _strict_equal(a: Any, b: Any) -> bool:
    """Return True only when both exact runtime type and value are equal."""
    return type(a) is type(b) and bool(a == b)


class _DepSource:
    """Base class for readable reactive nodes (signals and computeds)."""

    __slots__ = ("_graph", "_value", "_version", "_subscribers")

    def __init__(self, graph: ReactiveGraph, value: Any) -> None:
        self._graph = graph
        self._value = value
        self._version = 0
        self._subscribers: dict[Any, None] = {}


class Signal(_DepSource):
    """Mutable reactive value container."""

    __slots__ = ()

    def get(self) -> Any:
        graph = self._graph
        val = self._value
        ver = self._version
        tracker = graph._current_deps
        if tracker is not None and graph._current_graph is graph:
            tracker.setdefault(self, (ver, val))
        return val

    def set(self, new_value: Any) -> None:
        self._graph._set_signal(self, new_value)


class Computed(_DepSource):
    """Lazily evaluated, memoized derived reactive node."""

    __slots__ = ("_fn", "_deps", "_state", "_has_value", "_evaluating")

    def __init__(self, graph: ReactiveGraph, fn: Callable[[], Any]) -> None:
        super().__init__(graph, _UNSET)
        self._fn = fn
        # Ordered mapping: source -> (version_at_read, value_at_read)
        self._deps: dict[_DepSource, tuple[int, Any]] = {}
        self._state = _DIRTY
        self._has_value = False
        self._evaluating = False

    def get(self) -> Any:
        graph = self._graph
        if self._evaluating:
            raise CycleError("Cycle detected in computed dependency graph")
        graph._ensure_fresh(self)
        val = self._value
        ver = self._version
        tracker = graph._current_deps
        if tracker is not None and graph._current_graph is graph:
            tracker.setdefault(self, (ver, val))
        return val


class _EffectNode:
    """Internal representation of a reactive side-effect observer."""

    __slots__ = ("_graph", "_fn", "_deps", "_state", "_cleanup", "_disposed")

    def __init__(self, graph: ReactiveGraph, fn: Callable[[], Any]) -> None:
        self._graph = graph
        self._fn = fn
        # Ordered mapping: source -> (version_at_read, value_at_read)
        self._deps: dict[_DepSource, tuple[int, Any]] = {}
        self._state = _CLEAN
        self._cleanup: Callable[[], Any] | None = None
        self._disposed = False


_ObserverNode = Computed | _EffectNode


@dataclass(slots=True)
class _BatchFrame:
    undo: list[tuple[Any, ...]]
    pending_len: int


class ReactiveGraph:
    """Fine-grained, lazy, glitch-free dynamic reactive dependency graph."""

    def __init__(self) -> None:
        self._current_graph: ReactiveGraph | None = None
        self._current_deps: dict[_DepSource, tuple[int, Any]] | None = None
        self._batch_frames: list[_BatchFrame] = []
        self._pending_effects: list[_EffectNode] = []
        self._pending_set: set[_EffectNode] = set()
        self._flushing = False
        self._effect_run_counts: dict[_EffectNode, int] = {}

    def signal(self, initial_value: Any) -> Signal:
        return Signal(self, initial_value)

    def computed(self, fn: Callable[[], Any]) -> Computed:
        return Computed(self, fn)

    def effect(self, fn: Callable[[], Any]) -> Callable[[], None]:
        eff = _EffectNode(self, fn)

        def dispose() -> None:
            if eff._disposed:
                return
            eff._disposed = True
            self._detach_deps(eff)
            eff._state = _CLEAN
            cleanup = eff._cleanup
            eff._cleanup = None
            if cleanup is not None:
                self._run_untracked(cleanup)

        started_flush = False
        if not self._flushing and not self._batch_frames:
            started_flush = True
            self._flushing = True

        try:
            self._execute_effect_body(eff, is_initial=True)
            if started_flush:
                self._drain_pending_effects()
        except BaseException:
            # Ensure failed initial creation does not leak an un-disposable effect.
            if not eff._disposed:
                eff._disposed = True
                self._detach_deps(eff)
                cleanup = eff._cleanup
                eff._cleanup = None
                if cleanup is not None:
                    self._run_untracked(cleanup)
            raise
        finally:
            if started_flush:
                self._finish_flush()

        return dispose

    def batch(self, fn: Callable[[], T]) -> T:
        frame = _BatchFrame(undo=[], pending_len=len(self._pending_effects))
        self._batch_frames.append(frame)
        try:
            result = fn()
        except BaseException:
            self._batch_frames.pop()
            self._rollback_frame(frame)
            raise

        self._batch_frames.pop()
        if self._batch_frames:
            # Merge committed inner undo log into parent frame so an outer failure
            # rolls back inner mutations as well.
            self._batch_frames[-1].undo.extend(frame.undo)
            return result

        if not self._flushing and self._pending_effects:
            self._flush_effects()
        return result

    # ------------------------------------------------------------------
    # Internal state & savepoint helpers
    # ------------------------------------------------------------------

    def _log(self, entry: tuple[Any, ...]) -> None:
        if self._batch_frames:
            self._batch_frames[-1].undo.append(entry)

    def _set_state(self, node: _ObserverNode, new_state: int) -> None:
        old_state = node._state
        if old_state == new_state:
            return
        self._log((_UNDO_STATE, node, old_state))
        node._state = new_state

    def _set_deps(
        self,
        node: _ObserverNode,
        new_deps: dict[_DepSource, tuple[int, Any]],
        *,
        record_undo: bool = True,
    ) -> None:
        old_deps = node._deps
        if record_undo:
            self._log((_UNDO_DEPS, node, old_deps))
        for dep in old_deps:
            if dep not in new_deps:
                dep._subscribers.pop(node, None)
        for dep in new_deps:
            if dep not in old_deps:
                dep._subscribers[node] = None
        node._deps = new_deps

    def _detach_deps(self, node: _ObserverNode) -> None:
        old_deps = node._deps
        if not old_deps:
            return
        for dep in old_deps:
            dep._subscribers.pop(node, None)
        node._deps = {}

    def _rollback_frame(self, frame: _BatchFrame) -> None:
        while len(self._pending_effects) > frame.pending_len:
            eff = self._pending_effects.pop()
            self._pending_set.discard(eff)

        for entry in reversed(frame.undo):
            kind = entry[0]
            if kind == _UNDO_SIGNAL:
                _, sig, old_val, old_ver = entry
                sig._value = old_val
                sig._version = old_ver
            elif kind == _UNDO_STATE:
                _, node, old_state = entry
                node._state = old_state
            elif kind == _UNDO_COMPUTED_VAL:
                _, comp, old_val, old_has_val, old_ver = entry
                comp._value = old_val
                comp._has_value = old_has_val
                comp._version = old_ver
            elif kind == _UNDO_DEPS:
                _, node, old_deps = entry
                self._set_deps(node, old_deps, record_undo=False)

    def _run_untracked(self, fn: Callable[[], Any]) -> Any:
        prev_graph = self._current_graph
        prev_deps = self._current_deps
        self._current_graph = None
        self._current_deps = None
        try:
            return fn()
        finally:
            self._current_graph = prev_graph
            self._current_deps = prev_deps

    # ------------------------------------------------------------------
    # Propagation & lazy evaluation
    # ------------------------------------------------------------------

    def _set_signal(self, sig: Signal, new_value: Any) -> None:
        if _strict_equal(sig._value, new_value):
            return
        self._log((_UNDO_SIGNAL, sig, sig._value, sig._version))
        sig._value = new_value
        sig._version += 1
        self._mark_downstream_check(sig)
        if not self._batch_frames and not self._flushing and self._pending_effects:
            self._flush_effects()

    def _mark_downstream_check(self, source: _DepSource) -> None:
        if not source._subscribers:
            return
        queue = deque(source._subscribers.keys())
        visited: set[_ObserverNode] = set()
        while queue:
            node = queue.popleft()
            if node in visited:
                continue
            visited.add(node)
            if isinstance(node, _EffectNode):
                if node._disposed:
                    continue
                if node._state == _CLEAN:
                    self._set_state(node, _CHECK)
                if node not in self._pending_set:
                    self._pending_effects.append(node)
                    self._pending_set.add(node)
            else:
                # Never downgrade _DIRTY to _CHECK.
                if node._state == _CLEAN:
                    self._set_state(node, _CHECK)
                if node._subscribers:
                    queue.extend(node._subscribers.keys())

    def _deps_changed(self, node: _ObserverNode) -> bool:
        for dep, (saved_ver, saved_val) in node._deps.items():
            if isinstance(dep, Computed):
                if dep._evaluating:
                    raise CycleError("Cycle detected in computed dependency graph")
                self._ensure_fresh(dep)
            if dep._version != saved_ver and not _strict_equal(dep._value, saved_val):
                return True
        return False

    def _ensure_fresh(self, comp: Computed) -> None:
        if comp._evaluating:
            raise CycleError("Cycle detected in computed dependency graph")
        if comp._state == _CLEAN and comp._has_value:
            return
        if comp._state == _CHECK and comp._has_value:
            if not self._deps_changed(comp):
                self._set_state(comp, _CLEAN)
                return
        self._evaluate_computed(comp)

    def _evaluate_computed(self, comp: Computed) -> None:
        prev_graph = self._current_graph
        prev_deps = self._current_deps
        new_deps: dict[_DepSource, tuple[int, Any]] = {}
        self._current_graph = self
        self._current_deps = new_deps
        comp._evaluating = True
        try:
            new_value = comp._fn()
        except BaseException:
            # Keep dependencies read before the error so changing an upstream
            # condition (e.g. breaking a dynamic cycle) triggers recovery.
            if new_deps:
                self._set_deps(comp, new_deps)
            self._set_state(comp, _DIRTY)
            raise
        finally:
            comp._evaluating = False
            self._current_graph = prev_graph
            self._current_deps = prev_deps

        self._set_deps(comp, new_deps)
        if not comp._has_value or not _strict_equal(comp._value, new_value):
            self._log(
                (_UNDO_COMPUTED_VAL, comp, comp._value, comp._has_value, comp._version)
            )
            comp._value = new_value
            comp._has_value = True
            comp._version += 1
        self._set_state(comp, _CLEAN)

    # ------------------------------------------------------------------
    # Effect execution & flushing
    # ------------------------------------------------------------------

    def _execute_effect_body(self, eff: _EffectNode, *, is_initial: bool = False) -> None:
        if eff._disposed:
            return

        if not is_initial:
            cleanup = eff._cleanup
            eff._cleanup = None
            if cleanup is not None:
                self._run_untracked(cleanup)
            if eff._disposed:
                return

        prev_graph = self._current_graph
        prev_deps = self._current_deps
        new_deps: dict[_DepSource, tuple[int, Any]] = {}
        self._current_graph = self
        self._current_deps = new_deps
        try:
            ret = eff._fn()
        except BaseException:
            if not eff._disposed and new_deps:
                self._set_deps(eff, new_deps, record_undo=False)
            self._set_state(eff, _DIRTY)
            raise
        finally:
            self._current_graph = prev_graph
            self._current_deps = prev_deps

        if eff._disposed:
            if callable(ret):
                self._run_untracked(ret)
            return

        self._set_deps(eff, new_deps, record_undo=False)
        eff._cleanup = ret if callable(ret) else None
        eff._state = _CLEAN

        # If the effect mutated one of its own dependencies during this run,
        # queue it for re-check/re-run inside the flush loop.
        for dep, (saved_ver, saved_val) in new_deps.items():
            if isinstance(dep, Computed):
                if dep._state != _CLEAN:
                    eff._state = _CHECK
                    if eff not in self._pending_set:
                        self._pending_effects.append(eff)
                        self._pending_set.add(eff)
                    break
            if dep._version != saved_ver and not _strict_equal(dep._value, saved_val):
                eff._state = _CHECK
                if eff not in self._pending_set:
                    self._pending_effects.append(eff)
                    self._pending_set.add(eff)
                break

    def _flush_effects(self) -> None:
        self._flushing = True
        try:
            self._drain_pending_effects()
        finally:
            self._finish_flush()

    def _drain_pending_effects(self) -> None:
        queue = deque(self._pending_effects)
        self._pending_effects.clear()
        while queue or self._pending_effects:
            if self._pending_effects:
                queue.extend(self._pending_effects)
                self._pending_effects.clear()
            eff = queue.popleft()
            self._pending_set.discard(eff)
            if eff._disposed:
                continue
            if eff._state == _CHECK:
                if not self._deps_changed(eff):
                    eff._state = _CLEAN
                    continue
            elif eff._state == _CLEAN:
                continue

            runs = self._effect_run_counts.get(eff, 0) + 1
            if runs > _MAX_EFFECT_ITERATIONS:
                raise CycleError("Infinite reactive effect loop detected")
            self._effect_run_counts[eff] = runs
            self._execute_effect_body(eff)

    def _finish_flush(self) -> None:
        self._pending_effects.clear()
        self._pending_set.clear()
        self._effect_run_counts.clear()
        self._flushing = False
