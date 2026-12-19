function createInbox(load) {
  let page;

  async function refresh() {
    page.loading = true;
    page.error = "";
    try {
      const data = await load(page.env, page.thread);
      page.lines = data.lines;
    } catch (err) {
      page.error = err.message;
    } finally {
      page.loading = false;
    }
  }

  function open(env, thread) {
    page = { env, thread, lines: [], draft: "", loading: false, error: "" };
    return refresh();
  }

  return {
    open,
    refresh,
    edit(text) { page.draft = text; },
    snapshot() { return { ...page, lines: [...page.lines] }; },
  };
}

module.exports = { createInbox };
