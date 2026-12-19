// 桌面端同步模块节选。每个新页面持有自己的 tab，调用方已排除其他 tab 的响应。
// 服务端为同一会话的每个快照分配递增版本。不同副本可能给出较旧的快照。
// 同版本正文一致。初始 tab.rendered 为 null。
function received(tab, request, result) {
  if (tab.rendered && tab.rendered.changeNo >= result.changeNo) return;
  tab.rendered = result;
  tab.repaint(result.lines);
}

module.exports = { received };
