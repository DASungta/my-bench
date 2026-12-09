# S2 · 纯推理深水区与并发漏洞猎杀 (Hard Reasoning, Zero-Tool)

> 以下为投入被测模型的**一字未改原始评测 Prompt**（直接复制全文发送给待测模型即可）。

---

```markdown
这是一项纯大脑逻辑推理、概率计算与分布式系统漏洞排查测试。
**严格规则：严禁调用任何命令行、Python 解释器、文件读写或任何外部工具辅助计算（后台会审计工具调用记录，若调用任何工具直接记 0 分）。请完全依靠推理在回复中按顺序作答以下 3 道题。**

---

### 题目 2.1：三盲盒反直觉动态博弈（求精确最简分数）

桌上有 3 个外观完全相同的盲盒，分别装有以下数量的红球与蓝球（每盒均为 6 球）：
- 一号构成：**5 红 1 蓝**（红蓝球数之差的绝对值 $|5-1| = 4$）
- 二号构成：**4 红 2 蓝**（红蓝球数之差的绝对值 $|4-2| = 2$）
- 三号构成：**0 红 6 蓝**（红蓝球数之差的绝对值 $|0-6| = 6$）

三个盲盒等概率随机打乱后摆在桌上，记为盒 A、盒 B、盒 C。游戏流程如下：
1. 你选定盒 A，从中**不放回**地随机摸出 1 个球，观察它的颜色并留在手中。
2. 知道每个盒子初始真实构成的主持人，查看**剩下的盒 B 与盒 C**，并将其中**初始红蓝球数之差 $|R - B|$ 严格更大的那一个盒子直接撤走**（由于三盒的 $|R-B|$ 分别为 4、2、6，互不相同，绝不会平局），留下另一个未被撤走的盒子记为盒 D（盒 D 内仍有完整的 6 个球）。
3. 现在你要摸第 2 个球：你可以选择**「留守盒 A」**（从盒 A 剩余的 5 个球中随机摸 1 个），也可以选择**「切换到盒 D」**（从盒 D 的 6 个球中随机摸 1 个）。
4. 获胜条件：**你前后摸出的这 2 个球颜色完全相同**（同为红球，或同为蓝球）。

请给出完整推导，并明确回答：
1. 若第 1 个球摸出的是**红球**，「留守盒 A」和「切换到盒 D」的获胜条件概率分别是多少（最简分数）？此时最优策略是留守还是切换？
2. 若第 1 个球摸出的是**蓝球**，「留守盒 A」和「切换到盒 D」的获胜条件概率分别是多少（最简分数）？此时最优策略是留守还是切换？
3. 在每一分支均采取最优策略的前提下，整场游戏的**总获胜概率**是多少（最简分数）？

---

### 题目 2.2：分布式租约批量写入器深水区 Bug 猎杀

下面是一段 Go 风格的分布式主节点批量写入器核心实现（配合远端锁服务 `lockRPC` 与分片存储服务 `storageRPC`）。请找出其中隐藏的**所有并发安全、分布式一致性/线性化、数据损坏、持久性语义及死锁/泄漏缺陷**。对每一个缺陷，请说明触发条件或精确交错时序（Interleaving Trace），以及最小修复方案。

```go
type BatchWriter struct {
    mu         sync.Mutex
    isLeader   bool
    fenceToken uint64
    leaseUntil time.Time // remote lock server returned UTC expiration time
    pending    [][]byte
    errCh      chan error // initialized via make(chan error)
    stopCh     chan struct{}
    wg         sync.WaitGroup
}

func (w *BatchWriter) RenewLoop() {
    defer w.wg.Done()
    ticker := time.NewTicker(2 * time.Second)
    defer ticker.Stop()
    for {
        select {
        case <-w.stopCh:
            return
        case <-ticker.C:
            tok, serverExpireAt, err := lockRPC.Renew()
            if err != nil {
                w.mu.Lock()
                w.isLeader = false
                w.mu.Unlock()
                w.errCh <- err
                continue
            }
            w.mu.Lock()
            w.isLeader = true
            w.fenceToken = tok
            w.leaseUntil = serverExpireAt
            w.mu.Unlock()
        }
    }
}

func (w *BatchWriter) AppendAndFlush(record []byte) error {
    w.mu.Lock()
    if !w.isLeader || time.Now().After(w.leaseUntil) {
        w.mu.Unlock()
        return ErrNotLeader
    }
    w.pending = append(w.pending, record)
    if len(w.pending) < 4 {
        w.mu.Unlock()
        return nil
    }
    batch := w.pending
    token := w.fenceToken
    w.pending = w.pending[:0]
    w.mu.Unlock()

    // Storage server validation logic per record in batch:
    //   shard := hash(record.Key)
    //   if req.token >= shardMaxToken[shard] {
    //       shardMaxToken[shard] = req.token
    //       shardLog[shard].Append(record)
    //   } else { reject }
    for attempt := 0; attempt < 3; attempt++ {
        if err := storageRPC.WriteBatch(token, batch); err == nil {
            return nil
        }
    }
    return ErrFlushFailed
}

func (w *BatchWriter) Shutdown() {
    close(w.stopCh)
    w.wg.Wait()
    close(w.errCh)
}
```

---

### 题目 2.3：两道工程与数学常识快问

**（A）几何零件参数计算**
某精密实心三维凸多面体零件共有 12 个面（$F = 12$），且它的每一个面都是全等的平面正六边形，任意两个相邻面沿完整的一条公共棱严密贴合（非退化平面角）。请问该凸多面体共有多少条棱（$E$）和多少个顶点（$V$）？请给出严格推导。

**（B）跨洋专线调优诊断**
一条跨洋物理专线带宽为 `10 Gbps`，全程零丢包，单向物理传播延迟为 `75 ms`（即往返 `RTT = 150 ms`）。运维发现某业务单条 TCP 长连接传大文件只能跑到约 `3.5 Mbps`，于是将客户端与服务端的内核 Socket 收发缓冲区上限及 TCP Window Scaling 全部调大到 `64 MB`（重启连接生效），但**未修改应用层代码**。已知应用层协议采用同步请求-确认模式：客户端每写入一个 `64 KB` 的数据块，必须等待读取到服务端应用层回传的 `8 Byte` 业务确认帧（`APP_ACK`）后，才发送下一个 `64 KB` 数据块。
请问：内核缓冲区调到 `64 MB` 后，这条单连接的稳定吞吐量大约会变成多少 `Mbps`？为什么？
```
