const { createInbox } = require("./mobile");
const queue = [];
const inbox = createInbox((env, thread) => new Promise(resolve => {
  queue.push((changeNo, line) => resolve({ changeNo, lines: [line] }));
}));

async function replay() {
  const old = inbox.open("studio", "inbox");
  const current = inbox.open("lab", "inbox");
  queue[1](3, "lab 消息");
  await current;
  queue[0](90, "studio 消息");
  await old;
  console.log("切换后", inbox.snapshot());

  for (const order of [[0, 1], [1, 0]]) {
    const offset = queue.length;
    const pending = [inbox.open("lab", "inbox"), inbox.refresh()];
    for (const i of order) {
      queue[offset + i](i ? 8 : 12, i ? "第二批" : "第一批");
      await pending[i];
      console.log("返回顺序", order, "刚收到", i, inbox.snapshot());
    }
  }
}

replay();
