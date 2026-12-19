#!/usr/bin/env python3
"""31-case Adversarial Test Harness + Microbenchmark for Suite 3: ReactiveGraph."""
from __future__ import annotations

import importlib.util
import json
import math
import signal
import sys
import time
import uuid


def load_module(path: str):
    mod_name = f"reactive_mod_{uuid.uuid4().hex[:8]}"
    spec = importlib.util.spec_from_file_location(mod_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load Python module from {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def run_tests(path: str) -> dict:
    mod = load_module(path)
    ReactiveGraph = mod.ReactiveGraph
    CycleError = mod.CycleError
    results = []

    has_sigalrm = hasattr(signal, "SIGALRM")

    def _run_with_timeout(seconds: int, fn):
        if not has_sigalrm:
            return fn()
        prev_handler = signal.getsignal(signal.SIGALRM)
        def _on_timeout(_signum, _frame):
            raise TimeoutError(f"Exceeded {seconds}s time budget (exponential DAG traversal or infinite loop)")
        signal.signal(signal.SIGALRM, _on_timeout)
        signal.alarm(seconds)
        try:
            return fn()
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, prev_handler)

    def case(name: str, tier: str, fn):
        try:
            _run_with_timeout(3, fn)
            results.append({"name": name, "tier": tier, "passed": True, "error": None})
        except BaseException as e:
            results.append({
                "name": name,
                "tier": tier,
                "passed": False,
                "error": f"{type(e).__name__}: {e}",
            })

    # ==================== TIER 1: 20 CORE CONTRACT ADVERSARIAL TESTS ====================

    def t01():
        g = ReactiveGraph()
        a = g.signal(2)
        b = g.computed(lambda: a.get() * 10)
        assert b.get() == 20
        a.set(5)
        assert b.get() == 50
    case("01_basic_signal_computed", "core", t01)

    def t02():
        g = ReactiveGraph()
        runs = 0
        a = g.signal(1)
        def fn():
            nonlocal runs
            runs += 1
            return a.get() + 1
        c = g.computed(fn)
        assert runs == 0
        a.set(2)
        a.set(3)
        assert runs == 0
        assert c.get() == 4 and runs == 1
        assert c.get() == 4 and runs == 1
    case("02_lazy_unobserved_computed", "core", t02)

    def t03():
        g = ReactiveGraph()
        a = g.signal(1)
        b = g.computed(lambda: a.get() * 2)
        c = g.computed(lambda: a.get() * 3)
        d_runs = 0
        def d_fn():
            nonlocal d_runs
            d_runs += 1
            return b.get() + c.get()
        d = g.computed(d_fn)
        seen = []
        g.effect(lambda: seen.append(d.get()))
        assert seen == [5]
        d_runs = 0
        a.set(10)
        assert seen == [5, 50]
        assert d_runs == 1
    case("03_diamond_glitch_free", "core", t03)

    def t04():
        g = ReactiveGraph()
        s = g.signal(1)
        n1 = g.computed(lambda: s.get() + 1)
        n2 = g.computed(lambda: n1.get() + 1)
        n3 = g.computed(lambda: n2.get() + 1)
        n4 = g.computed(lambda: n3.get() + 1)
        join_runs = 0
        def join_fn():
            nonlocal join_runs
            join_runs += 1
            diff = n4.get() - s.get()
            assert diff == 4, f"Glitch observed! diff={diff}"
            return diff + s.get()
        j = g.computed(join_fn)
        eff_seen = []
        g.effect(lambda: eff_seen.append(j.get()))
        assert eff_seen == [5]
        join_runs = 0
        s.set(100)
        assert eff_seen == [5, 104] and join_runs == 1
    case("04_asymmetric_deep_diamond", "core", t04)

    def t05():
        g = ReactiveGraph()
        cond = g.signal(True)
        left = g.signal(10)
        right = g.signal(20)
        runs = 0
        def mux():
            nonlocal runs
            runs += 1
            return left.get() if cond.get() else right.get()
        c = g.computed(mux)
        log = []
        g.effect(lambda: log.append(c.get()))
        assert log == [10] and runs == 1
        right.set(999)
        assert runs == 1 and log == [10]
        cond.set(False)
        assert log == [10, 999] and runs == 2
        left.set(777)
        assert runs == 2
        right.set(888)
        assert log == [10, 999, 888] and runs == 3
    case("05_dynamic_branch_pruning", "core", t05)

    def t06():
        g = ReactiveGraph()
        s = g.signal(1)
        seen = []
        g.effect(lambda: seen.append((type(s.get()).__name__, s.get())))
        assert seen == [("int", 1)]
        s.set(1)
        assert len(seen) == 1
        s.set(True)
        assert seen == [("int", 1), ("bool", True)]
        s.set(0)
        s.set(False)
        s.set(0.0)
        assert seen == [
            ("int", 1), ("bool", True), ("int", 0), ("bool", False), ("float", 0.0)
        ]
    case("06_strict_type_value_equality", "core", t06)

    def t07():
        g = ReactiveGraph()
        s = g.signal(2)
        p = g.computed(lambda: s.get() % 2)
        dr = 0
        def df():
            nonlocal dr
            dr += 1
            return p.get() * 100
        d = g.computed(df)
        log = []
        g.effect(lambda: log.append(d.get()))
        assert log == [0] and dr == 1
        s.set(4)
        assert dr == 1 and log == [0]
        s.set(5)
        assert dr == 2 and log == [0, 100]
    case("07_computed_equality_short_circuit", "core", t07)

    def t08():
        g = ReactiveGraph()
        mode = g.signal("int")
        c = g.computed(lambda: 1 if mode.get() == "int" else True)
        seen = []
        g.effect(lambda: seen.append((type(c.get()).__name__, c.get())))
        mode.set("bool")
        assert seen == [("int", 1), ("bool", True)]
    case("08_computed_strict_type_equality", "core", t08)

    def t09():
        g = ReactiveGraph()
        s = g.signal("a")
        events = []
        def eff():
            val = s.get()
            events.append(f"run:{val}")
            return lambda: events.append(f"clean:{val}")
        dispose = g.effect(eff)
        assert events == ["run:a"]
        s.set("b")
        assert events == ["run:a", "clean:a", "run:b"]
        dispose()
        assert events == ["run:a", "clean:a", "run:b", "clean:b"]
        dispose()
        s.set("c")
        assert events == ["run:a", "clean:a", "run:b", "clean:b"]
    case("09_effect_cleanup_and_dispose", "core", t09)

    def t10():
        g = ReactiveGraph()
        a = g.signal(1)
        b = g.signal(2)
        seen = []
        g.effect(lambda: seen.append(a.get() + b.get()))
        assert seen == [3]
        ret = g.batch(lambda: (a.set(10), b.set(20), a.set(30), "ok")[-1])
        assert ret == "ok" and seen == [3, 50]
    case("10_batch_coalescing_and_retval", "core", t10)

    def t11():
        g = ReactiveGraph()
        a = g.signal(1)
        c = g.computed(lambda: a.get() * 10)
        eff_seen = []
        g.effect(lambda: eff_seen.append(c.get()))
        in_batch_reads = []
        def work():
            a.set(5)
            in_batch_reads.append(c.get())
            assert eff_seen == [10]
            a.set(7)
            in_batch_reads.append(c.get())
        g.batch(work)
        assert in_batch_reads == [50, 70] and eff_seen == [10, 70]
    case("11_batch_read_your_own_writes", "core", t11)

    def t12():
        g = ReactiveGraph()
        x = g.signal(0)
        seen = []
        g.effect(lambda: seen.append(x.get()))
        def outer():
            x.set(1)
            g.batch(lambda: (x.set(2), x.set(3)))
            assert seen == [0]
            x.set(4)
        g.batch(outer)
        assert seen == [0, 4]
    case("12_nested_batch_flush_outermost", "core", t12)

    def t13():
        g = ReactiveGraph()
        a = g.signal(10)
        b = g.signal(20)
        c = g.computed(lambda: a.get() + b.get())
        seen = []
        g.effect(lambda: seen.append(c.get()))
        assert seen == [30]
        try:
            def bad():
                a.set(100)
                assert c.get() == 120
                b.set(200)
                raise RuntimeError("boom")
            g.batch(bad)
        except RuntimeError:
            pass
        assert a.get() == 10 and b.get() == 20 and c.get() == 30 and seen == [30]
    case("13_batch_exception_atomic_rollback", "core", t13)

    def t14():
        g = ReactiveGraph()
        a = g.signal(1)
        b = g.signal(2)
        seen = []
        g.effect(lambda: seen.append((a.get(), b.get())))
        def outer():
            a.set(10)
            try:
                def inner():
                    a.set(999)
                    b.set(888)
                    raise ValueError("inner fail")
                g.batch(inner)
            except ValueError:
                pass
            assert a.get() == 10 and b.get() == 2
        g.batch(outer)
        assert seen == [(1, 2), (10, 2)]
    case("14_nested_batch_savepoint_rollback", "core", t14)

    def t15():
        g = ReactiveGraph()
        box = {}
        box["a"] = g.computed(lambda: box["b"].get() + 1)
        box["b"] = g.computed(lambda: box["c"].get() + 1)
        box["c"] = g.computed(lambda: box["a"].get() + 1)
        raised = False
        try:
            box["a"].get()
        except CycleError:
            raised = True
        assert raised
    case("15_three_node_cycle_detection", "core", t15)

    def t16():
        g = ReactiveGraph()
        flag = g.signal(False)
        base = g.signal(42)
        box = {}
        box["a"] = g.computed(lambda: box["b"].get() if flag.get() else base.get())
        box["b"] = g.computed(lambda: box["a"].get() + 1)
        assert box["b"].get() == 43
        flag.set(True)
        raised = False
        try:
            box["b"].get()
        except CycleError:
            raised = True
        assert raised
        flag.set(False)
        assert box["b"].get() == 43
        base.set(100)
        assert box["b"].get() == 101
    case("16_dynamic_cycle_and_recovery", "core", t16)

    def t17():
        g = ReactiveGraph()
        s = g.signal(5)
        runs = 0
        def eff():
            nonlocal runs
            runs += 1
            s.get()
        g.effect(eff)
        assert runs == 1
        g.batch(lambda: (s.set(99), s.set(5)))
        assert runs == 1
    case("17_batch_ab_bounce_noop", "core", t17)

    def t18():
        g = ReactiveGraph()
        src = g.signal(1)
        derived_sig = g.signal(0)
        g.effect(lambda: derived_sig.set(src.get() * 10))
        log = []
        g.effect(lambda: log.append(derived_sig.get()))
        assert derived_sig.get() == 10 and log[-1] == 10
        src.set(3)
        assert derived_sig.get() == 30 and log[-1] == 30
    case("18_effect_chains_signal_write", "core", t18)

    def t19():
        g = ReactiveGraph()
        s = g.signal(0)
        raised = False
        try:
            g.effect(lambda: s.set(s.get() + 1))
        except CycleError:
            raised = True
        assert raised
    case("19_infinite_effect_loop_cycle_error", "core", t19)

    def t20():
        g = ReactiveGraph()
        s = g.signal(0)
        b_runs = 0
        handles = {}
        def eff_a():
            v = s.get()
            if v == 1 and "b" in handles:
                handles["b"]()
        def eff_b():
            nonlocal b_runs
            s.get()
            b_runs += 1
        g.effect(eff_a)
        handles["b"] = g.effect(eff_b)
        assert b_runs == 1
        s.set(1)
        assert b_runs == 1
    case("20_effect_disposes_sibling_mid_flush", "core", t20)

    # ==================== TIER 2: 11 EXTREME UNSPECIFIED EDGE TESTS ====================

    def t21():
        g = ReactiveGraph()
        s = g.signal(1)
        leaked_runs = []
        try:
            def bad():
                s.set(2)
                g.effect(lambda: leaked_runs.append(s.get()))
                raise RuntimeError("abort")
            g.batch(bad)
        except RuntimeError:
            pass
        before = len(leaked_runs)
        s.set(99)
        assert len(leaked_runs) == before, f"Effect created in aborted batch leaked: {leaked_runs}"
    case("21_effect_spawned_in_aborted_batch_no_leak", "extreme", t21)

    def t22():
        g = ReactiveGraph()
        s = g.signal(1)
        runs = []
        disp = g.effect(lambda: runs.append(s.get()))
        assert runs == [1]
        try:
            def bad():
                disp()
                s.set(2)
                raise RuntimeError("abort")
            g.batch(bad)
        except RuntimeError:
            pass
        assert s.get() == 1
        s.set(3)
    case("22_dispose_inside_aborted_batch_safe", "extreme", t22)

    def t23():
        g = ReactiveGraph()
        s = g.signal(float("nan"))
        c = g.computed(lambda: s.get())
        runs = 0
        def eff():
            nonlocal runs
            runs += 1
            c.get()
        g.effect(eff)
        assert runs == 1 and math.isnan(c.get())
    case("23_nan_stability", "extreme", t23)

    def t24():
        g = ReactiveGraph()
        s = g.signal(0)
        cur = s
        for _ in range(2500):
            prev = cur
            cur = g.computed(lambda p=prev: p.get() + 1)
        seen = []
        g.effect(lambda: seen.append(cur.get()))
        assert seen == [2500]
        s.set(10)
        assert seen == [2500, 2510]
    case("24_cold_2500_deep_chain_stack_safe", "extreme", t24)

    def t25():
        g = ReactiveGraph()
        s = g.signal(1)
        evals = 0
        cur = s
        for _ in range(25):
            p = cur
            def left(x=p):
                nonlocal evals; evals += 1; return x.get() + 1
            def right(x=p):
                nonlocal evals; evals += 1; return x.get() + 2
            l = g.computed(left)
            r = g.computed(right)
            def join(a=l, b=r):
                nonlocal evals; evals += 1; return (a.get() + b.get()) // 2
            cur = g.computed(join)
        t0 = time.perf_counter()
        cur.get()
        evals = 0
        s.set(5)
        cur.get()
        dt = time.perf_counter() - t0
        assert dt < 0.5, f"Too slow: {dt:.3f}s"
        assert evals <= 75, f"Exponential evals: {evals}"
    case("25_stacked_25_diamonds_linear_time", "extreme", t25)

    def t26():
        g = ReactiveGraph()
        s = g.signal(2)
        c = g.computed(lambda: 100 // s.get())
        assert c.get() == 50
        s.set(0)
        for _ in range(2):
            ok = False
            try:
                c.get()
            except ZeroDivisionError:
                ok = True
            assert ok
        s.set(4)
        assert c.get() == 25
    case("26_computed_error_and_recovery", "extreme", t26)

    def t27():
        g = ReactiveGraph()
        s = g.signal(1)
        c = g.computed(lambda: s.get() * 10)
        seen = []
        g.effect(lambda: seen.append(c.get()))
        try:
            def outer():
                s.set(10)
                assert c.get() == 100
                g.batch(lambda: (s.set(20), assert_eq(c.get(), 200)))
                assert s.get() == 20 and c.get() == 200
                raise RuntimeError("outer boom")
            def assert_eq(x, y):
                assert x == y
            g.batch(outer)
        except RuntimeError:
            pass
        assert s.get() == 1 and c.get() == 10 and seen == [10]
    case("27_nested_inner_commit_outer_abort_rollback", "extreme", t27)

    def t28():
        g = ReactiveGraph()
        s = g.signal(1)
        c = g.computed(lambda: s.get() * 2)
        eff_runs = 0
        def eff():
            nonlocal eff_runs
            eff_runs += 1
            c.get()
        g.effect(eff)
        def work():
            s.set(5)
            assert c.get() == 10
            s.set(1)
            assert c.get() == 2
        g.batch(work)
        assert eff_runs == 1
    case("28_batch_forced_read_bounce_no_spurious_effect", "extreme", t28)

    def t29():
        g = ReactiveGraph()
        s = g.signal({"a": [1, 2]})
        c = g.computed(lambda: {"copy": list(s.get()["a"])})
        runs = 0
        def eff():
            nonlocal runs
            runs += 1
            c.get()
        g.effect(eff)
        s.set({"a": [1, 2]})
        assert runs == 1
        s.set({"a": [1, 3]})
        assert runs == 2
    case("29_unhashable_dict_list_values", "extreme", t29)

    def t30():
        g = ReactiveGraph()
        a = g.signal(1)
        untracked_sig = g.signal(100)
        runs = 0
        def eff():
            nonlocal runs
            runs += 1
            a.get()
            return lambda: untracked_sig.get()
        g.effect(eff)
        assert runs == 1
        a.set(2)
        assert runs == 2
        untracked_sig.set(999)
        assert runs == 2, f"Signal read inside cleanup leaked subscription: runs={runs}"
    case("30_cleanup_read_no_dependency_leak", "extreme", t30)

    def t31():
        g = ReactiveGraph()
        s = g.signal(1)
        nodes = [g.computed(lambda: s.get() * 0)]
        for _ in range(1, 2500):
            p = nodes[-1]
            nodes.append(g.computed(lambda x=p: x.get() + 1))
        for n in nodes:
            n.get()
        s.set(2)
        assert nodes[-1].get() == 2499
    case("31_warm_2500_deep_check_propagation_stack_safe", "extreme", t31)

    # Microbenchmark: 20-layer diamond x 1500 updates
    bench_ms = None
    try:
        def _bench():
            g2 = ReactiveGraph()
            sig = g2.signal(0)
            cur = sig
            for _ in range(20):
                p = cur
                l = g2.computed(lambda x=p: x.get() + 1)
                r = g2.computed(lambda x=p: x.get() + 2)
                cur = g2.computed(lambda a=l, b=r: (a.get() + b.get()) >> 1)
            g2.effect(lambda: (cur.get(), None)[1])
            t0 = time.perf_counter()
            acc = 0
            for i in range(1, 1501):
                sig.set(i)
                acc += cur.get()
            assert acc == 1155750
            return round((time.perf_counter() - t0) * 1000, 2)
        bench_ms = _run_with_timeout(3, _bench)
    except BaseException:
        bench_ms = None

    core_passed = sum(1 for r in results if r["tier"] == "core" and r["passed"])
    core_total = sum(1 for r in results if r["tier"] == "core")
    ext_passed = sum(1 for r in results if r["tier"] == "extreme" and r["passed"])
    ext_total = sum(1 for r in results if r["tier"] == "extreme")
    passed = core_passed + ext_passed
    return {
        "passed": passed,
        "total": len(results),
        "core_passed": core_passed,
        "core_total": core_total,
        "extreme_passed": ext_passed,
        "extreme_total": ext_total,
        "diamond20_1500_updates_ms": bench_ms,
        "results": results,
    }


if __name__ == "__main__":
    print(json.dumps(run_tests(sys.argv[1]), indent=2))
