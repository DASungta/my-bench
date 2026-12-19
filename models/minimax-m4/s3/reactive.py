"""A fine-grained dynamic reactive dependency graph engine.

Standard library only.  Public API::

    CycleError            raised on dependency cycles / runaway cascades
    ReactiveGraph.signal(initial_value) -> Signal   (.get() / .set())
    ReactiveGraph.computed(fn)          -> Computed (.get(), lazy + cached)
    ReactiveGraph.effect(fn)            -> dispose()
    ReactiveGraph.batch(fn)             -> fn() result

Architecture (push invalidation + pull evaluation):

* every write synchronously *pushes* invalidation through the downstream
  sub-graph (computed nodes are only flagged dirty, never evaluated);
* evaluation is *pulled* on demand by ``.get()`` or by an effect that is about
  to run, so a node is evaluated at most once per change wave and can never
  observe a half-updated upstream;
* a node is re-evaluated only if one of the dependencies it actually read
  changed (per-dependency version stamps), so an unchanged intermediate
  computed short-circuits everything downstream of it;
* effects are deferred to the outermost ``batch`` commit; every batch level
  keeps a savepoint log so a failing level rolls back atomically;
* cycles are detected while a computed is being refreshed and never leave
  partial state behind; a cascade that never settles raises ``CycleError``;
* very deep graphs recurse, so the interpreter recursion limit is grown on
  demand during a refresh and restored when the outermost one finishes.
"""

import sys
from collections import deque

__all__ = ["CycleError", "ReactiveGraph", "Signal", "Computed"]


class CycleError(Exception):
    """Dependency cycle, or a synchronous update cascade that never settles."""


def _same(a, b):
    """Strict type + value equality: ``1``/``True`` and ``0``/``0.0`` differ."""
    if type(a) is not type(b):
        return False
    try:
        return bool(a == b)
    except Exception:  # exotic __eq__ (arrays, ...): treat as changed
        return False


def _frame_depth():
    """Current Python call depth (cheap: sys._getframe(n) is O(1))."""
    lo, hi = 0, 1024
    while True:
        try:
            sys._getframe(hi)
        except ValueError:
            break
        lo, hi = hi, hi * 2
    while hi - lo > 1:
        mid = (lo + hi) // 2
        try:
            sys._getframe(mid)
        except ValueError:
            hi = mid
        else:
            lo = mid
    return lo


class _Tracker:
    """Collects the nodes a single evaluation actually read."""

    __slots__ = ("deps",)

    def __init__(self):
        self.deps = {}  # dep -> version seen while reading (insertion ordered)


class _Node:
    __slots__ = ("_g", "_observers", "_version")

    def __init__(self, g):
        self._g = g
        self._observers = {}  # ordered set of dependent nodes
        self._version = 0  # bumped on every real (type+value) change

    def _ensure(self):
        return self._version


class Signal(_Node):
    __slots__ = ("_value",)

    def __init__(self, g, value):
        super().__init__(g)
        self._value = value

    def get(self):
        self._g._track(self)
        return self._value

    def set(self, new_value):
        self._g._write(self, new_value)


class Computed(_Node):
    __slots__ = ("_fn", "_value", "_has_value", "_dirty", "_deps")

    def __init__(self, g, fn):
        super().__init__(g)
        self._fn = fn
        self._value = None
        self._has_value = False
        self._dirty = True
        self._deps = {}  # dep -> version recorded at the last evaluation

    def get(self):
        if self._dirty:
            self._refresh()
        self._g._track(self)
        return self._value

    def _ensure(self):
        if self._dirty:
            self._refresh()
        return self._version

    def _deps_changed(self):
        for dep, version in self._deps.items():
            if dep._ensure() != version:
                return True
        return False

    def _refresh(self):
        g = self._g
        if self in g._evaluating:
            raise CycleError("dependency cycle through computed node")
        if len(g._evaluating) >= g._soft:
            g._deepen()  # deep graphs: grow the interpreter limit on demand
        g._evaluating.add(self)
        try:
            if self._has_value and not self._deps_changed():
                self._dirty = False  # short-circuit: nothing it read changed
                return
            tracker = _Tracker()
            g._trackers.append(tracker)
            epoch = g._epoch
            try:
                value = self._fn()
            finally:
                g._trackers.pop()
                g._evaluating.discard(self)
            self._rebind(tracker.deps)
            if not self._has_value or not _same(self._value, value):
                self._version += 1
            self._value = value
            self._has_value = True
            self._dirty = False
            if g._epoch != epoch and self._deps_changed():
                # a dependency was written while fn() ran: stay stale
                self._dirty = True
        finally:
            g._evaluating.discard(self)
            if not g._evaluating:
                g._restore_limit()

    def _rebind(self, new_deps):
        old = self._deps
        for dep in old:
            if dep not in new_deps:
                dep._observers.pop(self, None)
        for dep in new_deps:
            if dep not in old:
                dep._observers[self] = None
        self._deps = new_deps


class _Effect:
    __slots__ = ("_g", "_fn", "_deps", "_cleanup", "_disposed", "_queued")

    def __init__(self, g, fn):
        self._g = g
        self._fn = fn
        self._deps = {}  # dep -> version recorded at the last run
        self._cleanup = None
        self._disposed = False
        self._queued = False

    def _should_update(self):
        for dep, version in self._deps.items():
            if dep._ensure() != version:
                return True
        return False

    def _run(self):
        g = self._g
        if self._disposed:
            return
        g._running += 1
        try:
            cleanup = self._cleanup
            self._cleanup = None
            if cleanup is not None:
                cleanup()  # before every re-run
            tracker = _Tracker()
            g._trackers.append(tracker)
            try:
                result = self._fn()
            finally:
                g._trackers.pop()
        except BaseException:
            raise  # keep the previous dependency set: nothing was rebound
        else:
            if self._disposed:  # disposed itself while running
                return
            old = self._deps
            new = tracker.deps
            for dep in old:
                if dep not in new:
                    dep._observers.pop(self, None)
            for dep in new:
                if dep not in old:
                    dep._observers[self] = None
            self._deps = new
            if callable(result):
                self._cleanup = result
            if self._should_update():
                # a dependency was written while fn() ran (possibly before it
                # became a subscriber): the observer is inconsistent, re-queue
                g._enqueue(self)
        finally:
            g._running -= 1

    def _dispose(self):
        if self._disposed:
            return
        self._disposed = True
        g = self._g
        g._effects.pop(self, None)
        for dep in self._deps:
            dep._observers.pop(self, None)
        self._deps = {}
        cleanup = self._cleanup
        self._cleanup = None
        if cleanup is not None:
            cleanup()


class ReactiveGraph:
    def __init__(self):
        self._trackers = []  # stack of active dependency collectors
        self._evaluating = set()  # computeds being refreshed: cycle detection
        self._soft = 200  # engine depth that triggers a recursion-limit check
        self._saved_limit = 0
        self._effects = {}
        self._queue = deque()
        self._flushing = False
        self._running = 0  # effects currently executing
        self._runs = 0  # effect runs in the current cascade
        self._depth = 0  # batch nesting
        self._logs = []  # per batch level: [entries, seen ids]
        self._epoch = 0  # bumped on every effective write

    # ---- public API -------------------------------------------------

    def signal(self, initial_value):
        return Signal(self, initial_value)

    def computed(self, fn):
        return Computed(self, fn)

    def effect(self, fn):
        e = _Effect(self, fn)
        self._effects[e] = None
        try:
            self._execute(e)
        except BaseException:
            e._dispose()
            raise
        self._maybe_flush()
        return e._dispose

    def batch(self, fn):
        depth = self._depth
        log = ([], set())
        self._logs.append(log)
        self._depth = depth + 1
        try:
            result = fn()
        except BaseException:
            self._depth = depth
            self._logs.pop()
            self._rollback(log[0])
            raise
        self._depth = depth
        self._logs.pop()
        if depth:  # inner level committed: fold its savepoint into the parent
            parent = self._logs[-1]
            for sig, old in log[0]:
                key = id(sig)
                if key not in parent[1]:
                    parent[1].add(key)
                    parent[0].append((sig, old))
            return result
        for sig, old in log[0]:
            if not _same(sig._value, old):  # A -> B -> A schedules nothing
                self._schedule(sig)
        self._maybe_flush()
        return result

    # ---- internals --------------------------------------------------

    def _deepen(self):
        """Deep graphs recurse; grow the interpreter limit as depth grows."""
        depth = len(self._evaluating)
        limit = sys.getrecursionlimit()
        need = _frame_depth() + depth * 8 + 2000
        if need > limit:
            if not self._saved_limit:
                self._saved_limit = limit
            sys.setrecursionlimit(need)
        self._soft = depth + 200

    def _restore_limit(self):
        limit, self._saved_limit = self._saved_limit, 0
        self._soft = 200
        if not limit:
            return
        try:
            sys._getframe(limit)
        except ValueError:
            # caller's own stack is shallower than the old limit: safe to restore
            try:
                sys.setrecursionlimit(limit)
            except RecursionError:
                pass

    def _track(self, node):
        if self._trackers:
            self._trackers[-1].deps[node] = node._version

    def _write(self, sig, value):
        if _same(sig._value, value):
            return
        if self._depth:
            log = self._logs[-1]
            key = id(sig)
            if key not in log[1]:
                log[1].add(key)
                log[0].append((sig, sig._value))
        sig._value = value
        sig._version += 1
        self._epoch += 1
        self._invalidate(sig)
        if not self._depth:
            self._schedule(sig)
            self._maybe_flush()

    def _rollback(self, entries):
        for sig, old in reversed(entries):
            if not _same(sig._value, old):
                sig._value = old
                sig._version += 1
                self._epoch += 1
                self._invalidate(sig)  # no effect may run for a rollback

    def _invalidate(self, node):
        """Flag downstream computeds dirty (no evaluation, no effect runs)."""
        stack = [node]
        while stack:
            for o in stack.pop()._observers:
                if type(o) is Computed and not o._dirty:
                    o._dirty = True
                    stack.append(o)

    def _schedule(self, node):
        """Collect every effect downstream of ``node`` (full traversal)."""
        seen = set()
        stack = [node]
        while stack:
            for o in stack.pop()._observers:
                key = id(o)
                if key in seen:
                    continue
                seen.add(key)
                if type(o) is _Effect:
                    self._enqueue(o)
                else:
                    o._dirty = True
                    stack.append(o)

    def _enqueue(self, e):
        if not e._queued and not e._disposed:
            e._queued = True
            self._queue.append(e)

    @property
    def _limit(self):
        """Effect runs allowed in one cascade before it counts as a loop."""
        return max(1000, 20 * len(self._effects))

    def _execute(self, e):
        self._runs += 1
        if self._runs > self._limit:
            raise CycleError("effect cascade did not settle (infinite loop?)")
        e._run()

    def _maybe_flush(self):
        if self._depth or self._flushing or self._running:
            return
        self._flush()

    def _flush(self):
        self._flushing = True
        error = None
        try:
            while self._queue:
                e = self._queue.popleft()
                e._queued = False
                if e._disposed:  # disposed by an earlier sibling this wave
                    continue
                try:
                    if e._should_update():
                        self._execute(e)
                except BaseException as exc:
                    if error is None:
                        error = exc
                    if self._runs > self._limit:
                        break
        finally:
            self._flushing = False
            for e in self._queue:
                e._queued = False
            self._queue.clear()
            self._runs = 0
        if error is not None:
            raise error
