# 收件箱移动端

这是移动端状态模块的最小复现。运行 `node replay.js`，本地 Promise 模拟两台机器的网络返回，无需安装依赖。桌面上游片段在 `upstream.js`，它决定一次打开期间哪些成功响应可以替换正文。移动包独立发布，只会带走 `mobile.js`。这里没有 UI、构建工程和真机。

## 固定接口

- `createInbox(load)` 创建独立实例。每次 `open(env, thread)` 或 `refresh()` 都要立即调用一次 `load(env, thread)`，并返回一个 Promise，在**本次**请求结算且处理完毕时正常完成，失败也不向调用方抛出。请求不能串行等待。load 返回 Promise，成功值为 `{changeNo, lines}`，失败值是 Error。changeNo 是非负安全整数，lines 是字符串数组，表示完整正文。
- 会话由两个不透明字符串 env 和 thread 共同标识。每次 open 都是新页面，即便打开相同会话也要立即清空正文、草稿和错误，隔离之前页面的一切迟到结果。refresh 只用于已打开的页面，保留正文和草稿。每次打开后都要独立计算上游的正文取舍规则。
- `edit(text)` 直接更新当前页草稿。任何网络回调都不能覆盖草稿。
- `snapshot()` 返回可独立修改的普通对象 `{env, thread, lines, draft, loading, error}`。页面的 loading 和 error 只跟随**该页最后发起的请求**，与正文取舍独立。发起时 loading 为 true 且 error 置空字符串，最后发起的请求结束时 loading 为 false，成功则 error 为空字符串，失败则为 Error.message。任何失败都不清空已显示的正文。错误回调不参与正文比较。
