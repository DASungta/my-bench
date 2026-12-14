from __future__ import annotations

import heapq
from typing import Any, Callable, Dict, List, Optional, Tuple


class CycleError(Exception):
    """Raised when a reactive dependency or effect cascade cannot settle."""


def _same_value(left: Any, right: Any) -> bool:
    return type(left) is type(right) and bool(left == right)


class _Entry:
    __slots__ = ("value", "version", "deps")

    def __init__(
        self,
        value: Any,
        version: int,
        deps: Tuple[Tuple[Any, int], ...],
    ) -> None:
        self.value = value
        self.version = version
        self.deps = deps


class _Frame:
    __slots__ = ("node", "deps")

    def __init__(self, node: Any) -> None:
        self.node = node
        self.deps: Dict[Any, int] = {}


class Signal:
    __slots__ = ("_graph", "_value", "_version")

    def __init__(self, graph: "ReactiveGraph", initial_value: Any) -> None:
        self._graph = graph
        self._value = initial_value
        self._version = graph._next_version()

    def get(self) -> Any:
        graph = self._graph
        txn = graph._txn
        if txn is not None:
            value = txn.values.get(self, self._value)
            version = txn.signal_versions.get(self, self._version)
            graph._track(self, version)
            return value
        graph._track(self, self._version)
        return self._value

    def set(self, new_value: Any) -> None:
        graph = self._graph
        graph._note_write(self)
        txn = graph._txn
        if txn is not None:
            txn.set_signal(self, new_value)
            return
        if _same_value(self._value, new_value):
            return
        self._value = new_value
        self._version = graph._next_version()
        graph._signal_changed()


class Computed:
    __slots__ = (
        "_graph",
        "_fn",
        "_valid",
        "_has_history",
        "_value",
        "_version",
        "_deps",
    )

    def __init__(self, graph: "ReactiveGraph", fn: Callable[[], Any]) -> None:
        self._graph = graph
        self._fn = fn
        self._valid = False
        self._has_history = False
        self._value: Any = None
        self._version = 0
        self._deps: Tuple[Tuple[Any, int], ...] = ()

    def get(self) -> Any:
        graph = self._graph
        if graph._txn is not None:
            entry = graph._ensure_work(self)
            graph._track(self, entry.version)
            return entry.value
        value = graph._ensure_stable(self)
        graph._track(self, self._version)
        return value


class _Effect:
    __slots__ = ("_graph", "_fn", "_deps", "_cleanup", "_alive", "_writes")

    def __init__(self, graph: "ReactiveGraph", fn: Callable[[], Any]) -> None:
        self._graph = graph
        self._fn = fn
        self._deps: Tuple[Tuple[Any, int], ...] = ()
        self._cleanup: Optional[Callable[[], Any]] = None
        self._alive = True
        self._writes: set[Signal] = set()


_STALE_VERSION = object()


class _Transaction:
    __slots__ = ("graph", "values", "signal_versions", "cache", "effects")

    def __init__(self, graph: "ReactiveGraph") -> None:
        self.graph = graph
        self.values: Dict[Signal, Any] = {}
        self.signal_versions: Dict[Signal, int] = {}
        self.cache: Dict[Computed, _Entry] = {}
        self.effects: List[_Effect] = []

    def set_signal(self, signal: Signal, new_value: Any) -> None:
        current = self.values.get(signal, signal._value)
        if _same_value(current, new_value):
            return
        self.values[signal] = new_value
        self.signal_versions[signal] = self.graph._next_version()

    def snapshot(self) -> Tuple[Any, ...]:
        return (
            self.values.copy(),
            self.signal_versions.copy(),
            self.cache.copy(),
            len(self.effects),
        )

    def restore(self, snapshot: Tuple[Any, ...]) -> None:
        values, versions, cache, _ = snapshot
        self.values.clear()
        self.values.update(values)
        self.signal_versions.clear()
        self.signal_versions.update(versions)
        self.cache.clear()
        self.cache.update(cache)


class ReactiveGraph:
    _MAX_FLUSH_PASSES = 10_000

    def __init__(self) -> None:
        self._clock = 0
        self._txn: Optional[_Transaction] = None
        self._effects: Dict[_Effect, None] = {}
        self._eval_stack: List[_Frame] = []
        self._computing_order: List[Computed] = []
        self._computing_nodes: set[Computed] = set()
        self._cleanup_owners: List[_Effect] = []
        self._flushing = False
        self._flush_requested = False

    def _next_version(self) -> int:
        self._clock += 1
        return self._clock

    def signal(self, initial_value: Any) -> Signal:
        return Signal(self, initial_value)

    def computed(self, fn: Callable[[], Any]) -> Computed:
        return Computed(self, fn)

    def _track(self, source: Any, version: int) -> None:
        if self._eval_stack:
            deps = self._eval_stack[-1].deps
            if source not in deps:
                deps[source] = version

    def _note_write(self, signal: Signal) -> None:
        if self._cleanup_owners:
            self._cleanup_owners[-1]._writes.add(signal)
            return
        for frame in reversed(self._eval_stack):
            if isinstance(frame.node, _Effect):
                frame.node._writes.add(signal)
                return

    def _signal_changed(self) -> None:
        self._flush_requested = True
        if not self._flushing and not self._computing_nodes:
            self._flush()

    def _raise_cycle(self, computed: Computed) -> None:
        names = [
            getattr(node._fn, "__name__", "<computed>")
            for node in self._computing_order
        ]
        names.append(getattr(computed._fn, "__name__", "<computed>"))
        path = " -> ".join(names)
        raise CycleError("cyclic reactive dependency: " + path)

    def _stable_dep_version(self, dep: Any) -> int:
        if isinstance(dep, Signal):
            return dep._version
        self._ensure_stable(dep)
        return dep._version

    def _ensure_stable(self, computed: Computed) -> Any:
        if computed in self._computing_nodes:
            self._raise_cycle(computed)

        cached_valid = computed._valid
        if cached_valid:
            for dep, recorded_version in computed._deps:
                if self._stable_dep_version(dep) != recorded_version:
                    cached_valid = False
                    break
            if cached_valid:
                return computed._value

        self._computing_nodes.add(computed)
        self._computing_order.append(computed)
        frame = _Frame(computed)
        self._eval_stack.append(frame)
        try:
            try:
                new_value = computed._fn()
            except BaseException:
                computed._valid = False
                computed._deps = ()
                raise
        finally:
            self._eval_stack.pop()
            self._computing_order.pop()
            self._computing_nodes.remove(computed)

        deps = tuple(frame.deps.items())
        if computed._has_history and _same_value(computed._value, new_value):
            version = computed._version
        else:
            version = self._next_version()

        computed._value = new_value
        computed._version = version
        computed._deps = deps
        computed._valid = True
        computed._has_history = True
        return new_value

    def _work_deps_valid(
        self,
        txn: _Transaction,
        deps: Tuple[Tuple[Any, int], ...],
    ) -> bool:
        for dep, recorded_version in deps:
            if isinstance(dep, Signal):
                current_version = txn.signal_versions.get(dep, dep._version)
                if current_version != recorded_version:
                    return False
            else:
                entry = self._ensure_work(dep)
                if entry.version != recorded_version:
                    return False
        return True

    def _ensure_work(self, computed: Computed) -> _Entry:
        if computed in self._computing_nodes:
            self._raise_cycle(computed)
        txn = self._txn
        if txn is None:
            raise RuntimeError("working state requested without a transaction")

        entry = txn.cache.get(computed)
        baseline = entry
        if entry is not None:
            if self._work_deps_valid(txn, entry.deps):
                return entry
        elif computed._valid:
            baseline = _Entry(
                computed._value,
                computed._version,
                computed._deps,
            )
            if self._work_deps_valid(txn, baseline.deps):
                txn.cache[computed] = baseline
                return baseline

        self._computing_nodes.add(computed)
        self._computing_order.append(computed)
        frame = _Frame(computed)
        self._eval_stack.append(frame)
        try:
            try:
                new_value = computed._fn()
            except BaseException:
                txn.cache.pop(computed, None)
                raise
        finally:
            self._eval_stack.pop()
            self._computing_order.pop()
            self._computing_nodes.remove(computed)

        deps = tuple(frame.deps.items())
        if baseline is not None and _same_value(baseline.value, new_value):
            version = baseline.version
        elif (
            baseline is None
            and computed._has_history
            and _same_value(computed._value, new_value)
        ):
            version = computed._version
        else:
            version = self._next_version()

        result = _Entry(new_value, version, deps)
        txn.cache[computed] = result
        return result

    def effect(self, fn: Callable[[], Any]) -> Callable[[], None]:
        if not callable(fn):
            raise TypeError("effect requires a callable")
        effect = _Effect(self, fn)
        self._effects[effect] = None
        txn = self._txn
        if txn is not None:
            txn.effects.append(effect)

        was_flushing = self._flushing
        self._flushing = True
        try:
            self._eval_effect(effect)
        except BaseException:
            self._flushing = was_flushing
            effect._alive = False
            self._effects.pop(effect, None)
            raise
        self._flushing = was_flushing

        if self._txn is None and not was_flushing:
            try:
                self._flush()
            except BaseException:
                self._remove_effect(effect, run_cleanup=True)
                raise

        def dispose() -> None:
            self._remove_effect(effect, run_cleanup=True)

        return dispose

    def _eval_effect(self, effect: _Effect) -> None:
        frame = _Frame(effect)
        self._eval_stack.append(frame)
        try:
            result = effect._fn()
        finally:
            self._eval_stack.pop()
        if effect._alive:
            effect._deps = tuple(frame.deps.items())
            if callable(result):
                effect._cleanup = result
            else:
                effect._cleanup = None

    def _remove_effect(self, effect: _Effect, run_cleanup: bool) -> None:
        if not effect._alive:
            return
        effect._alive = False
        self._effects.pop(effect, None)
        cleanup = effect._cleanup
        effect._cleanup = None
        if run_cleanup and cleanup is not None:
            self._cleanup_owners.append(effect)
            try:
                cleanup()
            finally:
                self._cleanup_owners.pop()

    def _effect_stale(self, effect: _Effect) -> bool:
        for dep, recorded_version in effect._deps:
            if isinstance(dep, Signal):
                current_version = dep._version
            else:
                self._ensure_stable(dep)
                current_version = dep._version
            if current_version != recorded_version:
                return True
        return False

    def _rerun_effect(self, effect: _Effect) -> None:
        if not effect._alive:
            return
        cleanup = effect._cleanup
        effect._cleanup = None
        effect._writes.clear()
        if cleanup is not None:
            self._cleanup_owners.append(effect)
            try:
                cleanup()
            finally:
                self._cleanup_owners.pop()
        if not effect._alive:
            return
        self._eval_effect(effect)

    def _dependency_signals(self, dep: Any) -> set[Signal]:
        signals: set[Signal] = set()
        visited: set[Computed] = set()
        pending = [dep]
        while pending:
            current = pending.pop()
            if isinstance(current, Signal):
                signals.add(current)
            elif current not in visited:
                visited.add(current)
                pending.extend(child for child, _ in current._deps)
        return signals

    def _order_effects(self, effects: List[_Effect]) -> List[_Effect]:
        if len(effects) < 2:
            return effects
        position = {effect: index for index, effect in enumerate(effects)}
        outgoing: Dict[_Effect, List[_Effect]] = {
            effect: [] for effect in effects
        }
        indegree = {effect: 0 for effect in effects}
        for reader in effects:
            signals: set[Signal] = set()
            for dep, _ in reader._deps:
                signals.update(self._dependency_signals(dep))
            for writer in effects:
                if writer is reader or not (writer._writes & signals):
                    continue
                outgoing[writer].append(reader)
                indegree[reader] += 1

        ready: List[Tuple[int, _Effect]] = [
            (position[effect], effect)
            for effect in effects
            if indegree[effect] == 0
        ]
        heapq.heapify(ready)
        ordered: List[_Effect] = []
        while ready:
            _, effect = heapq.heappop(ready)
            ordered.append(effect)
            for reader in outgoing[effect]:
                indegree[reader] -= 1
                if indegree[reader] == 0:
                    heapq.heappush(ready, (position[reader], reader))
        if len(ordered) != len(effects):
            ordered.extend(
                effect for effect in effects if indegree[effect] > 0
            )
        return ordered

    def _flush(self) -> None:
        if self._txn is not None:
            return
        if self._flushing:
            self._flush_requested = True
            return

        self._flushing = True
        passes = 0
        first_pass = True
        try:
            while first_pass or self._flush_requested:
                first_pass = False
                self._flush_requested = False
                passes += 1
                if passes > self._MAX_FLUSH_PASSES:
                    raise CycleError(
                        "effect cascade exceeded the synchronous re-run limit"
                    )
                pending: List[_Effect] = []
                for effect in list(self._effects):
                    if not effect._alive:
                        continue
                    if self._effect_stale(effect):
                        pending.append(effect)
                for effect in self._order_effects(pending):
                    if effect._alive:
                        self._rerun_effect(effect)
        finally:
            self._flushing = False
            self._flush_requested = False

    def _promote_caches(
        self,
        txn: _Transaction,
    ) -> set[Computed]:
        state: Dict[Computed, int] = {}
        published: set[Computed] = set()

        def publish(computed: Computed) -> bool:
            current_state = state.get(computed)
            if current_state == 1:
                return True
            if current_state == -1:
                return False
            if current_state == 2:
                state[computed] = -1
                return False
            entry = txn.cache.get(computed)
            if entry is None:
                return False
            state[computed] = 2
            valid = True
            for dep, recorded_version in entry.deps:
                if isinstance(dep, Signal):
                    current_version = txn.signal_versions.get(
                        dep, dep._version
                    )
                    if current_version != recorded_version:
                        valid = False
                        break
                else:
                    dep_entry = txn.cache.get(dep)
                    if (
                        dep_entry is None
                        or dep_entry.version != recorded_version
                        or not publish(dep)
                    ):
                        valid = False
                        break
            if not valid:
                state[computed] = -1
                return False

            promoted_deps: List[Tuple[Any, int]] = []
            for dep, _ in entry.deps:
                promoted_deps.append((dep, dep._version))

            if computed._has_history and _same_value(
                computed._value, entry.value
            ):
                version = computed._version
            else:
                version = self._next_version()
            computed._value = entry.value
            computed._version = version
            computed._deps = tuple(promoted_deps)
            computed._valid = True
            computed._has_history = True
            published.add(computed)
            state[computed] = 1
            return True

        for computed in list(txn.cache):
            publish(computed)
        return published

    def _normalize_txn_effects(
        self,
        txn: _Transaction,
        published: set[Computed],
    ) -> None:
        for effect in txn.effects:
            if not effect._alive:
                continue
            normalized: List[Tuple[Any, int]] = []
            for dep, recorded_version in effect._deps:
                if isinstance(dep, Signal):
                    final_work_version = txn.signal_versions.get(
                        dep, dep._version
                    )
                    if recorded_version == final_work_version:
                        normalized.append((dep, dep._version))
                    else:
                        normalized.append((dep, _STALE_VERSION))
                else:
                    entry = txn.cache.get(dep)
                    if (
                        dep in published
                        and entry is not None
                        and entry.version == recorded_version
                    ):
                        normalized.append((dep, dep._version))
                    else:
                        normalized.append((dep, _STALE_VERSION))
            effect._deps = tuple(normalized)

    def _rollback_created_effects(
        self,
        txn: _Transaction,
        effect_count: int,
    ) -> None:
        while len(txn.effects) > effect_count:
            effect = txn.effects.pop()
            try:
                self._remove_effect(effect, run_cleanup=True)
            except Exception:
                pass

    def _rollback_transaction(
        self,
        txn: _Transaction,
        snapshot: Tuple[Any, ...],
    ) -> None:
        effect_count = snapshot[3]
        txn.restore(snapshot)
        self._rollback_created_effects(txn, effect_count)
        txn.restore(snapshot)

    def batch(self, fn: Callable[[], Any]) -> Any:
        txn = self._txn
        if txn is not None:
            snapshot = txn.snapshot()
            try:
                return fn()
            except BaseException:
                self._rollback_transaction(txn, snapshot)
                raise

        txn = _Transaction(self)
        self._txn = txn
        try:
            result = fn()
        except BaseException:
            self._rollback_created_effects(txn, 0)
            self._txn = None
            raise

        try:
            for signal, final_value in list(txn.values.items()):
                if not _same_value(signal._value, final_value):
                    signal._value = final_value
                    signal._version = self._next_version()
            published = self._promote_caches(txn)
            self._normalize_txn_effects(txn, published)
        finally:
            self._txn = None

        self._flush()
        return result
