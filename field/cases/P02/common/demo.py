import json
from pathlib import Path

from adapter.orders import normalize
from app.labels import LABELS
from app.pages import entries, open_link
from service.guides import on_payment, reconcile

rows = json.loads(Path(__file__).with_name("orders.json").read_text(encoding="utf-8"))
db = {}
for raw in rows:
    on_payment(raw, db)
    print(raw["id"], "线上", normalize(raw)["online"],
          [LABELS[name] for name in entries(raw)], "旧消息", open_link(raw, "guide"))
print("回调后", db)
reconcile(rows, db)
print("补偿后", db)
