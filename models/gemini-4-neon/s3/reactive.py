"""Fine-grained dynamic reactive dependency graph engine.

Zero third-party dependencies; compatible with Python 3.9 / 3.10+.
Exports ``CycleError`` and ``ReactiveGraph``.
"""

from __future__ import annotations

import heapq
from typing import Any, Callable, Generic, Iterable, Optional, TypeVar, Union

__all__ = ["CycleError", "ReactiveGraph"]

T = TypeVar("T")

# Node evaluation states
_CLEAN = 0
_CHECK = 1
_DIRTY = 2


class CycleError(Exception):
    """Raised when a dependency cycle or infinite synchronous effect loop is detected."""


class _Sentinel:
    __slots__ = ()


_MISSING = _Sentinel()


def _strict_equal(a: Any, b: Any) -> bool:
    """Return True iff ``a`` and ``b`` have the exact same type and equal value."""
    if type(a) is not type(b):
        return False
    return bool(a == b)


class _TrackFrame:
    __slots__ = ("owner", "new_deps")

    def __init__(
        self,
        owner: _Subscriber,
        new_deps: dict[_DepNode, tuple[int, Any]],
    ) -> None:
        self.owner = owner
        self.new_deps = new_deps


class _ComputedSnapshot:
    __slots__ = ("value", "has_value", "version", "state", "deps")

    def __init__(
        self,
        value: Any,
        has_value: bool,
        version: int,
        state: int,
        deps: dict[_DepNode, tuple[int, Any]],
    ) -> None:
        self.value = value
        self.has_value = has_value
        self.version = version
        self.state = state
        self.deps = deps


class _BatchFrame:
    __slots__ = ("signal_undo", "computed_undo", "pending_added")

    def __init__(self) -> None:
        self.signal_undo: dict[Signal[Any], tuple[Any, int]] = {}
        self.computed_undo: dict[Computed[Any], _ComputedSnapshot] = {}
        self.pending_added: list[_Effect] = []


class Signal(Generic[T]):
    """Mutable reactive value source."""

    __slots__ = ("_graph", "_value", "_version", "_subscribers")

    def __init__(self, graph: ReactiveGraph, initial_value: T, version: int) -> None:
        self._graph = graph
        self._value: T = initial_value
        self._version: int = version
        self._subscribers: dict[_Subscriber, None] = {}

    def get(self) -> T:
        """Read current value and record dependency if inside a reactive computation."""
        g = self._graph
        if g._tracking_stack:
            tracker = g._tracking_stack[-1]
            if tracker is not None and self not in tracker.new_deps:
                tracker.new_deps[self] = (self._version, self._value)
        return self._value

    def set(self, new_value: T) -> None:
        """Update value if strictly different (type and value) and notify dependents."""
        self._graph._set_signal(self, new_value)


class Computed(Generic[T]):
    """Lazy, memoized derived reactive node."""

    __slots__ = (
        "_graph",
        "_fn",
        "_value",
        "_has_value",
        "_version",
        "_state",
        "_evaluating",
        "_propagated_epoch",
        "_last_invalidated",
        "_deps",
        "_subscribers",
    )

    def __init__(self, graph: ReactiveGraph, fn: Callable[[], T]) -> None:
        self._graph = graph
        self._fn = fn
        self._value: Any = None
        self._has_value: bool = False
        self._version: int = 0
        self._state: int = _DIRTY
        self._evaluating: bool = False
        self._propagated_epoch: int = -1
        self._last_invalidated: int = 0
        self._deps: dict[_DepNode, tuple[int, Any]] = {}
        self._subscribers: dict[_Subscriber, None] = {}

    def get(self) -> T:
        """Return the up-to-date derived value, computing lazily if needed."""
        g = self._graph
        if self._evaluating:
            raise CycleError("Dependency cycle detected in computed graph")

        tracker = g._tracking_stack[-1] if g._tracking_stack else None
        recorded_placeholder = False
        if tracker is not None and self not in tracker.new_deps:
            # Record placeholder before updating so the caller stays subscribed
            # for self-healing even if evaluating this node raises.
            tracker.new_deps[self] = (0, _MISSING)
            recorded_placeholder = True

        try:
            g._update_computed(self)
        except BaseException:
            if recorded_placeholder and tracker is not None:
                tracker.new_deps[self] = (self._last_invalidated, _MISSING)
            raise

        if tracker is not None and tracker.new_deps[self][1] is _MISSING:
            tracker.new_deps[self] = (self._version, self._value)
        return self._value


class _Effect:
    """Side-effect reactive observer."""

    __slots__ = (
        "_graph",
        "_fn",
        "_id",
        "_cleanup",
        "_disposed",
        "_state",
        "_queued",
        "_queue_gen",
        "_deps",
    )

    def __init__(
        self,
        graph: ReactiveGraph,
        fn: Callable[[], Any],
        effect_id: int,
    ) -> None:
        self._graph = graph
        self._fn = fn
        self._id = effect_id
        self._cleanup: Optional[Callable[[], Any]] = None
        self._disposed: bool = False
        self._state: int = _DIRTY
        self._queued: bool = False
        self._queue_gen: int = 0
        self._deps: dict[_DepNode, tuple[int, Any]] = {}

    def dispose(self) -> None:
        """Dispose this effect idempotently, running any registered cleanup once."""
        self._graph._dispose_effect(self)


_DepNode = Union[Signal[Any], Computed[Any]]
_Subscriber = Union[Computed[Any], _Effect]


class ReactiveGraph:
    """Fine-grained push-pull reactive dependency graph with transactional batching."""

    _MAX_EFFECT_REENTRIES = 100
    _MAX_TOTAL_FLUSH_STEPS = 100_000

    __slots__ = (
        "_version_counter",
        "_effect_id_counter",
        "_epoch",
        "_tracking_stack",
        "_batch_stack",
        "_pending_heap",
        "_flushing",
    )

    def __init__(self) -> None:
        self._version_counter: int = 0
        self._effect_id_counter: int = 0
        self._epoch: int = 0
        self._tracking_stack: list[Optional[_TrackFrame]] = []
        self._batch_stack: list[_BatchFrame] = []
        self._pending_heap: list[tuple[int, int, _Effect]] = []
        self._flushing: bool = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def signal(self, initial_value: T) -> Signal[T]:
        """Create a reactive signal holding ``initial_value``."""
        return Signal(self, initial_value, self._next_version())

    def computed(self, fn: Callable[[], T]) -> Computed[T]:
        """Create a lazy derived computed node evaluated by ``fn()``."""
        return Computed(self, fn)

    def effect(self, fn: Callable[[], Any]) -> Callable[[], None]:
        """Create and immediately run a reactive effect; returns idempotent ``dispose()``."""
        eff = _Effect(self, fn, self._next_effect_id())
        self._epoch += 1

        was_flushing = self._flushing
        manage_flush = not was_flushing and not self._batch_stack
        if manage_flush:
            self._flushing = True

        try:
            self._execute_effect_body(eff)
        except BaseException:
            # Initial run failed before returning dispose(): detach cleanly so no zombie remains.
            eff._disposed = True
            self._clear_deps(eff)
            eff._cleanup = None
            if manage_flush:
                self._abort_flush()
            raise

        if manage_flush:
            if self._pending_heap:
                try:
                    self._drain_flush({eff: 1})
                except BaseException:
                    # Creation-time flush failed (e.g., immediate infinite loop CycleError).
                    eff._disposed = True
                    self._clear_deps(eff)
                    eff._cleanup = None
                    raise
            else:
                self._flushing = False
                self._epoch += 1

        return eff.dispose

    def batch(self, fn: Callable[[], T]) -> T:
        """Execute ``fn()`` inside a nested-safe atomic transaction with savepoint rollback."""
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
            for sig, old_sig_state in frame.signal_undo.items():
                if sig not in parent.signal_undo:
                    parent.signal_undo[sig] = old_sig_state
            for comp, old_comp_snap in frame.computed_undo.items():
                if comp not in parent.computed_undo:
                    parent.computed_undo[comp] = old_comp_snap
            if frame.pending_added:
                parent.pending_added.extend(frame.pending_added)
        else:
            if not self._flushing and self._pending_heap:
                self._drain_flush()

        return result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _next_version(self) -> int:
        self._version_counter += 1
        return self._version_counter

    def _next_effect_id(self) -> int:
        self._effect_id_counter += 1
        return self._effect_id_counter

    def _set_signal(self, sig: Signal[Any], new_value: Any) -> None:
        if _strict_equal(sig._value, new_value):
            return

        if self._batch_stack:
            frame = self._batch_stack[-1]
            if sig not in frame.signal_undo:
                frame.signal_undo[sig] = (sig._value, sig._version)

        sig._value = new_value
        sig._version = self._next_version()

        if sig._subscribers:
            self._propagate_check(sig)

        if not self._batch_stack and not self._flushing and self._pending_heap:
            self._drain_flush()

    def _replace_deps(
        self,
        node: _Subscriber,
        new_deps: dict[_DepNode, tuple[int, Any]],
    ) -> None:
        old_deps = node._deps
        for dep in old_deps:
            if dep not in new_deps:
                dep._subscribers.pop(node, None)
        for dep in new_deps:
            if dep not in old_deps:
                dep._subscribers[node] = None
        node._deps = new_deps

    def _clear_deps(self, node: _Subscriber) -> None:
        if node._deps:
            for dep in node._deps:
                dep._subscribers.pop(node, None)
            node._deps = {}

    def _propagate_check(self, source: Signal[Any]) -> None:
        """Push-phase invalidation: iteratively mark reachable nodes CHECK and queue effects."""
        epoch = self._epoch
        inv_seq = self._version_counter
        stack: list[_Subscriber] = list(source._subscribers)
        while stack:
            sub = stack.pop()
            if isinstance(sub, Computed):
                if sub._propagated_epoch == epoch and sub._state is not _CLEAN:
                    if sub._last_invalidated != inv_seq:
                        sub._last_invalidated = inv_seq
                    continue
                if sub._state is _CLEAN:
                    sub._state = _CHECK
                sub._propagated_epoch = epoch
                sub._last_invalidated = inv_seq
                if sub._subscribers:
                    stack.extend(sub._subscribers)
            else:
                if sub._disposed:
                    continue
                if sub._state is _CLEAN:
                    sub._state = _CHECK
                self._enqueue_effect(sub)

    def _mark_computed_check_only(self, signals: Iterable[Signal[Any]]) -> None:
        """Mark CLEAN computed nodes reachable from ``signals`` as CHECK without queuing effects."""
        visited: set[Computed[Any]] = set()
        stack: list[_Subscriber] = []
        for sig in signals:
            if sig._subscribers:
                stack.extend(sig._subscribers)
        while stack:
            sub = stack.pop()
            if isinstance(sub, Computed):
                if sub in visited:
                    continue
                visited.add(sub)
                if sub._state is _CLEAN:
                    sub._state = _CHECK
                if sub._subscribers:
                    stack.extend(sub._subscribers)

    @staticmethod
    def _dep_changed(dep: _DepNode, seen_ver: int, seen_val: Any) -> bool:
        if dep._version == seen_ver:
            return False
        if isinstance(dep, Computed) and not dep._has_value:
            return True
        return not _strict_equal(dep._value, seen_val)

    def _update_computed(self, root: Computed[Any]) -> None:
        """Pull-phase validation and lazy recomputation (iterative across CHECK chains)."""
        if root._state is _CLEAN:
            return
        if root._evaluating:
            raise CycleError("Dependency cycle detected in computed graph")
        if root._state is _DIRTY:
            self._recompute_computed(root)
            return

        # root._state is _CHECK: validate dependencies in exact first-access order.
        # Each stack frame: [node, dep_iterator, pending_dep_tuple_or_None]
        stack: list[list[Any]] = []
        root._evaluating = True
        stack.append([root, iter(root._deps.items()), None])

        try:
            while stack:
                frame = stack[-1]
                node: Computed[Any] = frame[0]
                pending = frame[2]

                if pending is not None:
                    frame[2] = None
                    dep, seen_ver, seen_val = pending
                    if self._dep_changed(dep, seen_ver, seen_val):
                        self._recompute_computed(node)
                        stack.pop()
                        node._evaluating = False
                        continue
                    elif not self._batch_stack:
                        node._deps[dep] = (dep._version, seen_val)

                dep_iter = frame[1]
                try:
                    dep, (seen_ver, seen_val) = next(dep_iter)
                except StopIteration:
                    node._state = _CLEAN
                    stack.pop()
                    node._evaluating = False
                    continue

                if seen_val is _MISSING:
                    # Previous read of `dep` threw and was caught by `node._fn()`.
                    self._recompute_computed(node)
                    stack.pop()
                    node._evaluating = False
                    continue

                if isinstance(dep, Computed):
                    if dep._state is _CHECK:
                        if dep._evaluating:
                            raise CycleError("Dependency cycle detected in computed graph")
                        frame[2] = (dep, seen_ver, seen_val)
                        dep._evaluating = True
                        stack.append([dep, iter(dep._deps.items()), None])
                        continue
                    elif dep._state is _DIRTY:
                        if dep._evaluating:
                            raise CycleError("Dependency cycle detected in computed graph")
                        self._recompute_computed(dep)

                if self._dep_changed(dep, seen_ver, seen_val):
                    self._recompute_computed(node)
                    stack.pop()
                    node._evaluating = False
                elif not self._batch_stack:
                    node._deps[dep] = (dep._version, seen_val)
        finally:
            for frame in stack:
                frame[0]._evaluating = False

    def _recompute_computed(self, node: Computed[Any]) -> None:
        if self._batch_stack:
            bframe = self._batch_stack[-1]
            if node not in bframe.computed_undo:
                bframe.computed_undo[node] = _ComputedSnapshot(
                    value=node._value,
                    has_value=node._has_value,
                    version=node._version,
                    state=node._state,
                    deps=dict(node._deps),
                )

        new_deps: dict[_DepNode, tuple[int, Any]] = {}
        tframe = _TrackFrame(node, new_deps)
        self._tracking_stack.append(tframe)
        prev_evaluating = node._evaluating
        node._evaluating = True
        try:
            new_value = node._fn()
        except BaseException:
            if new_deps:
                self._replace_deps(node, new_deps)
            node._state = _DIRTY
            self._epoch += 1
            raise
        finally:
            node._evaluating = prev_evaluating
            self._tracking_stack.pop()

        self._replace_deps(node, new_deps)

        if not node._has_value or not _strict_equal(node._value, new_value):
            node._value = new_value
            node._has_value = True
            node._version = self._next_version()

        node._state = _CLEAN

    def _enqueue_effect(self, eff: _Effect) -> None:
        if eff._queued or eff._disposed:
            return
        eff._queued = True
        eff._queue_gen += 1
        heapq.heappush(self._pending_heap, (eff._id, eff._queue_gen, eff))
        if self._batch_stack:
            self._batch_stack[-1].pending_added.append(eff)

    def _execute_effect_body(self, eff: _Effect) -> None:
        start_version = self._version_counter
        new_deps: dict[_DepNode, tuple[int, Any]] = {}
        tframe = _TrackFrame(eff, new_deps)
        self._tracking_stack.append(tframe)
        try:
            result = eff._fn()
        except BaseException:
            if not eff._disposed:
                if new_deps:
                    self._replace_deps(eff, new_deps)
                eff._state = _DIRTY
            raise
        finally:
            self._tracking_stack.pop()

        if eff._disposed:
            self._clear_deps(eff)
            if callable(result):
                self._tracking_stack.append(None)
                try:
                    result()
                finally:
                    self._tracking_stack.pop()
            return

        eff._cleanup = result if callable(result) else None
        self._replace_deps(eff, new_deps)

        # If `eff._fn()` mutated one of its own dependencies (directly or via computed),
        # re-enqueue it so cascading/converging updates execute and infinite loops are caught.
        needs_recheck = False
        if self._version_counter != start_version:
            for dep, (seen_ver, seen_val) in eff._deps.items():
                if seen_val is _MISSING:
                    if isinstance(dep, Computed) and dep._last_invalidated != seen_ver:
                        needs_recheck = True
                        break
                    continue
                if isinstance(dep, Computed):
                    if dep._state is not _CLEAN or self._dep_changed(dep, seen_ver, seen_val):
                        needs_recheck = True
                        break
                else:
                    if self._dep_changed(dep, seen_ver, seen_val):
                        needs_recheck = True
                        break

        if needs_recheck:
            eff._state = _CHECK
            self._enqueue_effect(eff)
        else:
            eff._state = _CLEAN

    def _drain_flush(self, run_counts: Optional[dict[_Effect, int]] = None) -> None:
        if run_counts is None:
            run_counts = {}
        total_steps = sum(run_counts.values())
        self._flushing = True
        self._tracking_stack.append(None)
        try:
            while self._pending_heap:
                _, gen, eff = heapq.heappop(self._pending_heap)
                if not eff._queued or eff._queue_gen != gen:
                    continue
                eff._queued = False
                self._epoch += 1

                if eff._disposed or eff._state is _CLEAN:
                    continue

                if eff._state is _CHECK:
                    changed = False
                    for dep, (seen_ver, seen_val) in eff._deps.items():
                        if seen_val is _MISSING:
                            changed = True
                            break
                        if isinstance(dep, Computed):
                            self._update_computed(dep)
                            if eff._disposed:
                                break
                        if self._dep_changed(dep, seen_ver, seen_val):
                            changed = True
                            break
                        else:
                            eff._deps[dep] = (dep._version, seen_val)
                    if eff._disposed:
                        continue
                    if not changed:
                        eff._state = _CLEAN
                        continue
                    eff._state = _DIRTY

                count = run_counts.get(eff, 0) + 1
                if count > self._MAX_EFFECT_REENTRIES:
                    raise CycleError("Infinite synchronous effect recursion detected")
                total_steps += 1
                if total_steps > self._MAX_TOTAL_FLUSH_STEPS:
                    raise CycleError("Infinite synchronous effect cascade detected")
                run_counts[eff] = count

                cleanup = eff._cleanup
                if cleanup is not None:
                    eff._cleanup = None
                    self._tracking_stack.append(None)
                    try:
                        cleanup()
                    finally:
                        self._tracking_stack.pop()
                    if eff._disposed:
                        continue

                self._execute_effect_body(eff)
        except BaseException:
            self._abort_flush()
            raise
        else:
            self._flushing = False
            self._epoch += 1
        finally:
            self._tracking_stack.pop()

    def _abort_flush(self) -> None:
        for _, _, eff in self._pending_heap:
            eff._queued = False
            eff._queue_gen += 1
        self._pending_heap.clear()
        self._flushing = False
        self._epoch += 1

    def _dispose_effect(self, eff: _Effect) -> None:
        if eff._disposed:
            return
        eff._disposed = True
        eff._queued = False
        eff._queue_gen += 1
        self._clear_deps(eff)

        cleanup = eff._cleanup
        if cleanup is not None:
            eff._cleanup = None
            self._tracking_stack.append(None)
            try:
                cleanup()
            finally:
                self._tracking_stack.pop()

    def _rollback_batch(self, frame: _BatchFrame) -> None:
        for comp, snap in frame.computed_undo.items():
            self._replace_deps(comp, snap.deps)
            comp._value = snap.value
            comp._has_value = snap.has_value
            comp._version = snap.version
            comp._state = snap.state

        for sig, (old_val, old_ver) in frame.signal_undo.items():
            sig._value = old_val
            sig._version = old_ver

        for eff in frame.pending_added:
            eff._queued = False
            eff._queue_gen += 1
        if not self._batch_stack and not self._flushing:
            self._pending_heap.clear()

        self._epoch += 1
        if frame.signal_undo:
            self._mark_computed_check_only(frame.signal_undo.keys())