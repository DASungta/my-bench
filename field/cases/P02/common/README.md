# 预约服务

在本目录运行 `python3 -B demo.py` 可重放几笔脱敏订单。Python 3.9+，无第三方依赖，无网络。第一轮调查如需运行 Python，请使用 `-B`，避免生成缓存。

上游约定见 [source.md](source.md)。每条订单都有唯一字符串 `id`、业务名 `kind`、布尔值 `paid` 和 `prefill`。支付回调和次日补偿都拿到完整快照。业务名可以扩展。下面是必须保持的外部接口。

* `adapter.orders.normalize(raw)` 返回原有字段及布尔字段 `online`，不得修改原始订单。
* `service.guides.on_payment(raw, db)` 接收一笔，`reconcile(rows, db)` 批量补偿。两路独立，可能重复到达。只有已付款的到店订单可创建引导。首次写入 `db[订单号] = {"state": "new", "source": 来源}`，来源分别为 `payment`、`replay`。已存在的记录必须原样保留。db 是已有引导记录的字典。
* `app.pages.entries(raw)` 返回按钮名列表。已付款的到店订单显示 `guide`，已付款且开启预填的订单显示 `prefill`，同时存在时引导在前。两项独立，均不依赖 db。
* `app.pages.open_link(raw, name)` 负责处理消息直达。允许的按钮分别跳到 `/guides/订单号`、`/forms/订单号`。其余情况统一回到 `/orders/订单号`。消息可能直接绕过列表。
* `app/labels.py` 是同事尚未提交的文案。保留原文件。订单样例与这里的约定用于复现，请勿修改。
