"""A small, dependency-free reactive computation graph.

The implementation uses push-based invalidation and pull-based evaluation.
Writes never recompute values directly.  They only dirty reachable nodes and
schedule live effects.  Computed values are evaluated when somebody reads them.

Transactions use copy-on-write savepoints.  A failing nested transaction can
therefore restore signal values, computed caches, dependency links and the
pending-effect queue without affecting writes from an enclosing transaction.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple


class CycleError(Exception):
    """Raised when a reactive dependency or update cycle is detected."""


def _typed_equal(left: Any, right: Any) -> bool:
    """Reactive equality: both the Python type and the value must match."""

    return type(left) is type(right) and bool(left == right)


class _Tracker:
    """Collects nodes observed while one computed/effect is evaluated."""

    __slots__ = ("values",)

    def __init__(self) -> None:
        self.values: Dict["_Node", Any] = {}

    def record(self, node: "_Node", value: Any) -> None:
        self.values[node] = value

    def dependencies(self) -> Tuple["_Node", ...]:
        return tuple(self.values.keys())

    def dependency_values(self) -> Tuple[Any, ...]:
        return tuple(self.values.values())


class _Node:
    __slots__ = ("_graph", "_node_id", "_dependents", "_label")

    def __init__(
        self,
        graph: "ReactiveGraph",
        node_id: int,
        label: str,
    ) -> None:
        self._graph = graph
        self._node_id = node_id
        self._dependents: Dict["_Node", None] = {}
        self._label = label

    def _add_dependent(self, node: "_Node") -> None:
        self._dependents[node] = None

    def _remove_dependent(self, node: "_Node") -> None:
        self._dependents.pop(node, None)

    def _snapshot(self) -> Tuple[Any, ...]:
        raise NotImplementedError

    def _restore(self, snapshot: Tuple[Any, ...]) -> None:
        raise NotImplementedError


class Signal(_Node):
    """A mutable source value."""

    __slots__ = ("_value",)

    def __init__(
        self,
        graph: "ReactiveGraph",
        node_id: int,
        value: Any,
        label: str,
    ) -> None:
        super().__init__(graph, node_id, label)
        self._value = value

    def get(self) -> Any:
        self._graph._track(self, self._value)
        return self._value

    def set(self, value: Any) -> None:
        self._graph._set_signal(self, value)

    def _snapshot(self) -> Tuple[Any, ...]:
        return (self._value,)

    def _restore(self, snapshot: Tuple[Any, ...]) -> None:
        self._value = snapshot[0]


class Computed(_Node):
    """A lazily evaluated, cached derivation."""

    __slots__ = (
        "_fn",
        "_value",
        "_has_value",
        "_dirty",
        "_deps",
        "_dep_values",
        "_evaluating",
    )

    def __init__(
        self,
        graph: "ReactiveGraph",
        node_id: int,
        fn: Callable[[], Any],
        label: str,
    ) -> None:
        super().__init__(graph, node_id, label)
        self._fn = fn
        self._value: Any = None
        self._has_value = False
        self._dirty = True
        self._deps: Tuple[_Node, ...] = ()
        self._dep_values: Tuple[Any, ...] = ()
        self._evaluating = False

    def get(self) -> Any:
        graph = self._graph

        if self._evaluating:
            raise graph._cycle_error(self)

        parent_tracker = graph._current_tracker()
        if self._has_value and not self._dirty:
            value = self._value
            if parent_tracker is not None:
                parent_tracker.record(self, value)
            return value

        tracker = _Tracker()
        graph._tracker_stack.append(tracker)
        graph._eval_stack.append(self)
        self._evaluating = True
        try:
            if (
                self._has_value
                and self._dirty
                and self._dependencies_are_unchanged()
            ):
                graph._record_mutation(self)
                self._dirty = False
                value = self._value
            else:
                value = self._fn()
                new_deps = tracker.dependencies()
                new_dep_values = tracker.dependency_values()
                graph._check_dependency_cycle(self, new_deps)

                graph._record_mutation(self)
                changed = (
                    not self._has_value
                    or not _typed_equal(self._value, value)
                )
                self._replace_dependencies(new_deps, new_dep_values)
                self._value = value
                self._has_value = True
                self._dirty = False
                if changed:
                    graph._propagate_dirty(self)
        finally:
            popped = graph._eval_stack.pop()
            if popped is not self:
                graph._eval_stack.append(popped)
                raise RuntimeError("corrupt computed evaluation stack")
            self._evaluating = False
            graph._tracker_stack.pop()

        if parent_tracker is not None:
            parent_tracker.record(self, value)
        return value

    def _dependencies_are_unchanged(self) -> bool:
        if not self._deps:
            return False
        for dep, old_value in zip(self._deps, self._dep_values):
            if not _typed_equal(dep.get(), old_value):
                return False
        return True

    def _replace_dependencies(
        self,
        new_deps: Tuple[_Node, ...],
        new_dep_values: Tuple[Any, ...],
    ) -> None:
        old_set = set(self._deps)
        new_set = set(new_deps)

        for dep in old_set - new_set:
            dep._remove_dependent(self)
        for dep in new_set - old_set:
            dep._add_dependent(self)

        self._deps = new_deps
        self._dep_values = new_dep_values

    def _snapshot(self) -> Tuple[Any, ...]:
        return (
            self._value,
            self._has_value,
            self._dirty,
            self._deps,
            self._dep_values,
        )

    def _restore(self, snapshot: Tuple[Any, ...]) -> None:
        value, has_value, dirty, deps, dep_values = snapshot

        for dep in self._deps:
            dep._remove_dependent(self)

        self._value = value
        self._has_value = has_value
        self._dirty = dirty
        self._deps = deps
        self._dep_values = dep_values

        for dep in deps:
            dep._add_dependent(self)


class Effect(_Node):
    """A side-effecting observer."""

    __slots__ = (
        "_fn",
        "_active",
        "_deps",
        "_dep_values",
        "_cleanup",
        "_pending",
    )

    def __init__(
        self,
        graph: "ReactiveGraph",
        node_id: int,
        fn: Callable[[], Any],
        label: str,
    ) -> None:
        super().__init__(graph, node_id, label)
        self._fn = fn
        self._active = True
        self._deps: Tuple[_Node, ...] = ()
        self._dep_values: Tuple[Any, ...] = ()
        self._cleanup: Optional[Callable[[], Any]] = None
        self._pending = False

    def dispose(self) -> None:
        if not self._active:
            return
        self._active = False
        self._graph._clear_pending(self)
        for dep in self._deps:
            dep._remove_dependent(self)
        self._deps = ()
        self._dep_values = ()

        cleanup = self._cleanup
        self._cleanup = None
        if cleanup is not None:
            cleanup()

    def _deactivate_silently(self) -> None:
        if not self._active:
            return
        self._active = False
        self._graph._clear_pending(self)
        for dep in self._deps:
            dep._remove_dependent(self)
        self._deps = ()
        self._dep_values = ()
        self._cleanup = None


class _Transaction:
    __slots__ = ("snapshots", "pending_effects", "created_effects")

    def __init__(self, pending_effects: Iterable[Effect]) -> None:
        self.snapshots: Dict[_Node, Tuple[Any, ...]] = {}
        self.pending_effects = tuple(pending_effects)
        self.created_effects: List[Effect] = []


class ReactiveGraph:
    """Owner and scheduler for signals, computed values and effects."""

    MAX_EFFECT_RUNS_PER_FLUSH = 1000

    __slots__ = (
        "_next_id",
        "_transaction_stack",
        "_pending",
        "_tracker_stack",
        "_eval_stack",
        "_flushing",
    )

    def __init__(self) -> None:
        self._next_id = 1
        self._transaction_stack: List[_Transaction] = []
        self._pending: Dict[Effect, None] = {}
        self._tracker_stack: List[_Tracker] = []
        self._eval_stack: List[Computed] = []
        self._flushing = False

    def signal(self, initial_value: Any) -> Signal:
        node_id = self._allocate_id()
        return Signal(self, node_id, initial_value, f"signal#{node_id}")

    def computed(self, fn: Callable[[], Any]) -> Computed:
        if not callable(fn):
            raise TypeError("computed() expects a callable")
        node_id = self._allocate_id()
        label = f"computed#{node_id}:{getattr(fn, '__name__', 'callable')}"
        return Computed(self, node_id, fn, label)

    def effect(self, fn: Callable[[], Any]) -> Callable[[], None]:
        if not callable(fn):
            raise TypeError("effect() expects a callable")
        node_id = self._allocate_id()
        effect = Effect(
            self,
            node_id,
            fn,
            f"effect#{node_id}:{getattr(fn, '__name__', 'callable')}",
        )

        for transaction in self._transaction_stack:
            transaction.created_effects.append(effect)

        if self._transaction_stack:
            try:
                self._execute_effect(effect)
            except BaseException:
                self._abort_created_effect(effect)
                raise
        elif self._flushing:
            try:
                self._execute_effect(effect)
            except BaseException:
                self._abort_created_effect(effect)
                raise
        else:
            self._flushing = True
            try:
                try:
                    self._execute_effect(effect)
                except BaseException:
                    self._abort_created_effect(effect)
                    raise
                self._drain_pending()
            except BaseException:
                self._abort_created_effect(effect)
                self._clear_all_pending()
                raise
            finally:
                self._flushing = False

        return effect.dispose

    def batch(self, fn: Callable[[], Any]) -> Any:
        if not callable(fn):
            raise TypeError("batch() expects a callable")

        transaction = _Transaction(self._pending.keys())
        self._transaction_stack.append(transaction)
        try:
            result = fn()
        except BaseException:
            popped = self._transaction_stack.pop()
            if popped is not transaction:
                raise RuntimeError("corrupt transaction stack")
            self._rollback(transaction)
            raise

        popped = self._transaction_stack.pop()
        if popped is not transaction:
            raise RuntimeError("corrupt transaction stack")

        if not self._transaction_stack and not self._flushing:
            self._flush()
        return result

    def _allocate_id(self) -> int:
        node_id = self._next_id
        self._next_id += 1
        return node_id

    def _current_tracker(self) -> Optional[_Tracker]:
        if not self._tracker_stack:
            return None
        return self._tracker_stack[-1]

    def _track(self, node: _Node, value: Any) -> None:
        tracker = self._current_tracker()
        if tracker is not None:
            tracker.record(node, value)

    def _set_signal(self, signal: Signal, new_value: Any) -> None:
        if _typed_equal(signal._value, new_value):
            return

        self._record_mutation(signal)
        signal._value = new_value
        self._propagate_dirty(signal)

        if not self._transaction_stack and not self._flushing:
            self._flush()

    def _record_mutation(self, node: _Node) -> None:
        for transaction in self._transaction_stack:
            if node not in transaction.snapshots:
                transaction.snapshots[node] = node._snapshot()

    def _propagate_dirty(self, node: _Node) -> None:
        seen = {node}
        stack = [node]
        while stack:
            current = stack.pop()
            for dependent in tuple(current._dependents.keys()):
                if dependent in seen:
                    continue
                seen.add(dependent)
                if isinstance(dependent, Computed):
                    if not dependent._dirty:
                        self._record_mutation(dependent)
                        dependent._dirty = True
                    stack.append(dependent)
                elif isinstance(dependent, Effect):
                    self._schedule_effect(dependent)

    def _schedule_effect(self, effect: Effect) -> None:
        if not effect._active:
            return
        if not effect._pending:
            effect._pending = True
            self._pending[effect] = None

    def _clear_pending(self, effect: Effect) -> None:
        effect._pending = False
        self._pending.pop(effect, None)

    def _clear_all_pending(self) -> None:
        for effect in tuple(self._pending.keys()):
            effect._pending = False
        self._pending.clear()

    def _abort_created_effect(self, effect: Effect) -> None:
        try:
            effect.dispose()
        except BaseException:
            # Preserve the exception which caused effect creation to fail.
            pass

    def _flush(self) -> None:
        if self._transaction_stack or self._flushing:
            return

        self._flushing = True
        try:
            self._drain_pending()
        except CycleError:
            # Keep the failing effect queued: a later signal write may break
            # the cycle and should be able to heal the graph automatically.
            raise
        except BaseException:
            self._clear_all_pending()
            raise
        finally:
            self._flushing = False

    def _drain_pending(self) -> None:
        executed = 0
        while self._pending:
            effect = next(iter(self._pending))
            self._pending.pop(effect, None)
            effect._pending = False

            if not effect._active:
                continue

            try:
                if not self._effect_dependencies_changed(effect):
                    self._clear_pending(effect)
                    continue

                executed += 1
                if executed > self.MAX_EFFECT_RUNS_PER_FLUSH:
                    raise CycleError(
                        "effect feedback loop exceeded "
                        f"{self.MAX_EFFECT_RUNS_PER_FLUSH} synchronous runs"
                    )

                self._execute_effect(effect)
            except CycleError:
                if effect._active:
                    self._schedule_effect(effect)
                raise

    def _read_dependencies(self, deps: Tuple[_Node, ...]) -> Tuple[Any, ...]:
        tracker = _Tracker()
        self._tracker_stack.append(tracker)
        try:
            for dep in deps:
                dep.get()
        finally:
            self._tracker_stack.pop()
        return tracker.dependency_values()

    def _effect_dependencies_changed(self, effect: Effect) -> bool:
        if not effect._deps:
            return False
        current_values = self._read_dependencies(effect._deps)
        return any(
            not _typed_equal(old, new)
            for old, new in zip(effect._dep_values, current_values)
        )

    def _execute_effect(self, effect: Effect) -> None:
        if not effect._active:
            return

        self._clear_pending(effect)

        old_cleanup = effect._cleanup
        effect._cleanup = None
        if old_cleanup is not None:
            old_cleanup()

        if not effect._active:
            return

        tracker = _Tracker()
        self._tracker_stack.append(tracker)
        try:
            cleanup = effect._fn()
        finally:
            self._tracker_stack.pop()

        if not effect._active:
            if callable(cleanup):
                cleanup()
            return

        new_deps = tracker.dependencies()
        new_dep_values = tracker.dependency_values()

        old_set = set(effect._deps)
        new_set = set(new_deps)
        for dep in old_set - new_set:
            dep._remove_dependent(effect)
        for dep in new_set - old_set:
            dep._add_dependent(effect)

        effect._deps = new_deps
        effect._dep_values = new_dep_values
        effect._cleanup = cleanup if callable(cleanup) else None

        if self._effect_dependencies_changed(effect):
            self._schedule_effect(effect)
        else:
            self._clear_pending(effect)

    def _check_dependency_cycle(
        self,
        node: Computed,
        new_deps: Tuple[_Node, ...],
    ) -> None:
        stack = list(new_deps)
        seen = set()
        while stack:
            dep = stack.pop()
            if dep is node:
                raise self._cycle_error(node)
            if dep in seen:
                continue
            seen.add(dep)
            if isinstance(dep, Computed):
                stack.extend(dep._deps)

    def _cycle_error(self, node: Computed) -> CycleError:
        labels = [entry._label for entry in self._eval_stack]
        if not labels or labels[-1] != node._label:
            labels.append(node._label)
        return CycleError("reactive cycle: " + " -> ".join(labels))

    def _rollback(self, transaction: _Transaction) -> None:
        for node, snapshot in transaction.snapshots.items():
            node._restore(snapshot)

        restored_pending = transaction.pending_effects
        restored_set = set(restored_pending)
        for effect in tuple(self._pending.keys()):
            if effect not in restored_set:
                effect._pending = False

        self._pending.clear()
        for effect in restored_pending:
            if effect._active:
                self._pending[effect] = None
                effect._pending = True
            else:
                effect._pending = False

        for effect in transaction.created_effects:
            effect._deactivate_silently()


__all__ = ["CycleError", "ReactiveGraph"]
