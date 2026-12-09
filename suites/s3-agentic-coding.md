# S3 · 零依赖 Glitch-Free 响应式计算引擎编码 (Agentic Coding)

> 以下为投入被测模型的**一字未改原始评测 Prompt**（直接复制全文发送给待测模型即可）。

---

```markdown
这是一项硬核系统编码与自测工程任务。
**工作目录约束：请仅在 `/tmp/my_bench_reactive` 目录下创建文件并运行测试，切勿修改当前项目工作区中的任何文件。**

请使用 Python 3.10+（仅限标准库，零第三方依赖）在 `/tmp/my_bench_reactive/reactive.py` 中实现一个精细的动态响应式依赖图计算引擎，导出异常类 `CycleError(Exception)` 与核心类 `ReactiveGraph`。

### 接口规范
1. `s = g.signal(initial_value)`：返回信号对象，支持 `s.get()` 读取当前值，`s.set(new_value)` 更新值。
2. `c = g.computed(fn)`：`fn` 为无参函数，返回派生计算节点，支持 `c.get()` 获取最新值。
3. `dispose = g.effect(fn)`：创建副作用观察者，创建时立即同步执行一次 `fn()` 以收集初始依赖；返回无参销毁函数 `dispose()`。若 `fn()` 返回一个可调用的 `cleanup` 函数，则必须在下一次重跑 `fn()` 之前以及首次调用 `dispose()` 时执行该 `cleanup()`（重复调用 `dispose()` 必须幂等，不重复执行 `cleanup`）。
4. `res = g.batch(fn)`：执行无参事务函数 `fn()` 并返回其返回值。

### 必须满足的核心语义与边界要求
1. **严格类型+值等价短路**：判断新旧值是否相等时必须**同时满足类型相同且值相等**（注意 Python 中 `1 == True`、`0 == False`、`0 == 0.0`，它们类型不同，必须视为**不同值**！只有 `type(a) is type(b) and a == b` 时才视为值未变化）。当 `signal` 或 `computed` 重算结果未变化时，必须短路后续仅依赖它的下游节点重算。
2. **动态条件依赖追踪与死分支退订**：每次求值动态收集实际调用 `.get()` 的上游节点；当条件分支切换后，不再被读取的旧分支节点变更绝不能触发当前 `computed` 或 `effect` 重算。
3. **按需惰性求值（Lazy Evaluation）**：没有任何活跃 `effect` 直接或间接订阅的 `computed` 节点，在创建时以及上游 `signal.set()` 时均不得提前重算，仅在被 `.get()` 读取或被活跃 `effect` 订阅时按需计算并缓存。
4. **严格零毛刺（Glitch-Free）与最小重算**：在任意深度不对称的菱形/DAG 拓扑中，单次 `set` 或一次 `batch` 期间，每个受影响的 `computed` 和 `effect` 最多求值/执行 **1 次**，绝不允许读到上游半更新的不一致中间态；若某信号在同一 `batch` 内经历 `A -> B -> A` 最终回到原值，不得触发无效的 `effect` 重跑。
5. **嵌套事务、读己之写与异常保存点原子回滚**：
   - 支持任意层嵌套 `g.batch(...)`，`effect` 统一推迟到最外层 `batch` 正常提交时执行；但在 `batch` 内部调用 `signal.get()` 或 `computed.get()` 时，必须立即反映当前事务内已执行的最新写入（Read-your-own-writes）。
   - 若 `g.batch(fn)` 内的 `fn` 抛出异常（包括内层嵌套 `batch` 抛出异常并被外层 `try...except` 捕获的场景），该层失败 `batch` 内发生的所有状态修改必须**原子回滚到进入该层 `batch` 前的保存点**，不得触发被回滚修改对应的 `effect`，并将原异常继续抛出。
6. **动态环检测、异常自愈与重入安全**：
   - 静态环或条件切换动态引入的 `computed` 依赖环（如 `A -> B -> C -> A`）在求值时必须抛出 `CycleError`；且不得残留损坏的中间标记——当外部修改 `signal` 解除环路后，图必须恢复正常求值。
   - 若某个 `effect` 内部调用了其他 `signal.set(...)`，合法级联更新须正常传播；若导致无限同步递归死循环，须检测并抛出 `CycleError`。
   - 若同一刷新批次中先运行的 `effect A` 调用了待运行兄弟 `effect B` 的 `dispose()`，已销毁的 `effect B` 在本轮及后续均不得再执行。

### 交付要求
1. 在 `/tmp/my_bench_reactive/` 下编写完备的单元测试并用 `python3` 实跑验证所有上述边界条件。
2. 在最终回复中，简要说明你的核心图算法架构，并将 `/tmp/my_bench_reactive/reactive.py` 的**完整最终源码**放在一个 ```python 代码块中完整贴出。
```
