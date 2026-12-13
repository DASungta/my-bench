"""Synchronous, dynamically tracked signals, computed values and effects."""

from heapq import heapify, heappop, heappush
from sys import getrecursionlimit, setrecursionlimit
from weakref import WeakSet

__all__ = ["CycleError", "ReactiveGraph"]


class CycleError(Exception):
    """A computed cycle or a non-converging synchronous effect."""


def _same(a, b):
    return type(a) is type(b) and a == b


class _Sample:
    """A distinct publication, even when a non-reflexive value is reused."""

    def __init__(self, value):
        self.value = value

    def differs(self, old):
        return old is None or (self is not old and not _same(self.value, old.value))


class _Source:
    _dirty = False

    def __init__(self, graph, sample):
        self._g = graph
        self._sample = sample
        self._users = WeakSet()

    def _refresh(self):
        pass

    def get(self):
        reads = self._g._reads
        try:
            self._refresh()
        except BaseException:
            if reads is not None:
                reads.setdefault(self, None)  # Keep a retry edge on failure.
            raise
        if reads is not None:
            reads.setdefault(self, self._sample)
        return self._sample.value


class _Signal(_Source):
    def set(self, value):
        if _same(value, self._sample.value):
            return
        self._g._save(self)
        self._sample = _Sample(value)
        self._g._invalidate(self)
        self._g._flush()

    def _snapshot(self):
        return self._sample

    def _restore(self, state):
        self._sample = state


class _Observer:
    def __init__(self, graph, fn):
        self._g = graph
        self._fn = fn
        self._deps = {}

    def _bind(self, reads):
        for dep in self._deps.keys() - reads.keys():
            dep._users.discard(self)
        for dep in reads.keys() - self._deps.keys():
            dep._users.add(self)
        self._deps = reads

    def _evaluate(self):
        reads = {}
        try:
            return self._g._call(self._fn, reads)
        finally:
            if not isinstance(self, _Effect) or self in self._g._live:
                self._bind(reads)


def _changed(deps):
    # Stop at the first change. Later reads may belong to a dead branch.
    for dep, seen in deps.items():
        dep._refresh()
        if dep._sample.differs(seen):
            return True
    return False


class _Computed(_Source, _Observer):
    def __init__(self, graph, fn):
        _Source.__init__(self, graph, None)
        _Observer.__init__(self, graph, fn)
        self._busy = False

    def _refresh(self):
        if not self._dirty and self._sample is not None:
            return
        if self._busy:
            raise CycleError("cyclic computed dependency")
        g = self._g
        g._save(self)
        limit = g._enter()
        self._busy = True
        try:
            if self._sample is None or _changed(self._deps):
                # A speculative read may have replaced a still valid cache.
                journal = g._txn if g._txn is not None else g._committing
                prior = journal.get(self)
                if prior is not None:
                    sample, _, deps = prior
                    if sample is not None and deps is not self._deps and not _changed(deps):
                        self._restore(prior)
                        return
                value = self._evaluate()
                if self._sample is None or not _same(value, self._sample.value):
                    self._sample = _Sample(value)
        except BaseException:
            self._sample = None
            raise
        finally:
            self._busy = self._dirty = False
            g._leave(limit)

    def _snapshot(self):
        return self._sample, self._dirty, self._deps

    def _restore(self, state):
        self._sample, self._dirty, deps = state
        self._bind(deps)


class _Effect(_Observer):
    def __init__(self, graph, fn, order):
        super().__init__(graph, fn)
        self._order = order
        self._cleanup = None

    def _clean(self):
        cleanup, self._cleanup = self._cleanup, None
        if cleanup is not None:
            self._g._call(cleanup, None)

    def _run(self):
        g = self._g
        self._clean()
        if self not in g._live:
            return
        result = self._evaluate()
        if callable(result):
            self._cleanup = result
        if self not in g._live:
            self._clean()
        elif any(d._sample is not s or d._dirty for d, s in self._deps.items()):
            # Initial/new subscriptions may have been written during fn().
            g._schedule(self)

    def dispose(self):
        g = self._g
        if self not in g._live:
            return
        g._save(self)
        g._live.remove(self)
        g._pending.discard(self)
        self._bind({})
        self._clean()
        g._flush()

    def _snapshot(self):
        return self in self._g._live, self._deps, self._cleanup

    def _restore(self, state):
        active, deps, self._cleanup = state
        if active:
            self._g._live.add(self)
        else:
            self._g._live.discard(self)
        self._bind(deps)


class ReactiveGraph:
    """A single-threaded graph. Computed callbacks should be pure."""

    _MAX_RUNS = 1000  # Per effect per flush, independent of graph size.

    def __init__(self):
        self._live = set()
        self._pending = set()
        self._queue = []
        self._serial = 0
        self._reads = None
        self._txn = None
        self._committing = {}
        self._depth = 0

    def signal(self, initial_value):
        return _Signal(self, _Sample(initial_value))

    def computed(self, fn):
        return _Computed(self, fn)

    def effect(self, fn):
        """Run immediately and return an idempotent disposer."""
        self._serial += 1
        observer = _Effect(self, fn, self._serial)
        self._save(observer)
        self._live.add(observer)
        try:
            observer._run()
            self._flush()
        except BaseException:
            observer.dispose()
            raise
        return observer.dispose

    def _enter(self):
        # Cold chains and nested batches recurse through user callbacks.
        limit = getrecursionlimit()
        if self._depth * 8 + 128 >= limit:
            setrecursionlimit(limit * 2)
        else:
            limit = None
        self._depth += 1
        return limit

    def _leave(self, limit):
        self._depth -= 1
        if limit is not None:
            setrecursionlimit(limit)

    def _call(self, fn, reads):
        limit = self._enter()
        previous, self._reads = self._reads, reads
        try:
            return fn()
        finally:
            self._reads = previous
            self._leave(limit)

    def _invalidate(self, source):
        stack = [source]
        while stack:
            for user in stack.pop()._users:
                if isinstance(user, _Effect):
                    self._schedule(user)
                elif not user._dirty:
                    self._save(user)
                    user._dirty = True
                    stack.append(user)

    def _schedule(self, observer):
        if observer not in self._pending:
            self._pending.add(observer)
            heappush(self._queue, (observer._order, observer))

    def _flush(self, journal=None):
        if self._depth or self._txn is not None:
            return
        self._depth += 1
        self._committing = journal or {}
        runs = {}
        try:
            while self._queue:
                _, observer = heappop(self._queue)
                if observer not in self._pending:
                    continue
                self._pending.remove(observer)
                if not _changed(observer._deps):
                    continue
                runs[observer] = runs.get(observer, 0) + 1
                if runs[observer] > self._MAX_RUNS:
                    raise CycleError("effects did not converge")
                observer._run()
        finally:
            self._committing = {}
            self._depth -= 1

    def _save(self, node):
        if self._txn is not None and node not in self._txn:
            self._txn[node] = node._snapshot()

    def batch(self, fn):
        """Defer reruns and roll back graph state if fn raises."""
        parent, pending = self._txn, self._pending.copy()
        changes = self._txn = {}
        reads = self._reads
        mark = len(reads) if reads is not None else 0
        try:
            result = self._call(fn, reads)
        except BaseException:
            # get() only appends first reads, so this restores the collector.
            if reads is not None:
                while len(reads) > mark:
                    reads.popitem()
            # Release effects created here while writes are still journaled.
            for node, state in reversed(list(changes.items())):
                if isinstance(node, _Effect) and not state[0]:
                    try:
                        node._clean()
                    except BaseException:
                        pass  # Preserve the original transaction failure.
            self._txn = parent
            for node, state in changes.items():
                node._restore(state)
            self._pending = pending
            self._queue = [(e._order, e) for e in pending]
            heapify(self._queue)
            raise
        self._txn = parent
        if parent is not None:
            for node, state in changes.items():
                parent.setdefault(node, state)
        else:
            self._flush(changes)
        return result
