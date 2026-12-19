// 桌面端同步模块节选。每个新页面持有自己的 tab，调用方已排除其他 tab 的响应。
// 不同连接各自生成 changeNo，重连后可重置。tab.latest 在请求发出时即更新，
// 结算后仍保留最后一个请求对象，失败不会重新启用前一次请求。
function received(tab, request, result) {
  if (request !== tab.latest) return;
  tab.rendered = result;
  tab.repaint(result.lines);
}

module.exports = { received };
