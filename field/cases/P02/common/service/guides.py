from adapter.orders import normalize


def on_payment(raw, db):
    order = normalize(raw)
    if order["paid"] and not order["online"]:
        db.setdefault(order["id"], {"state": "new", "source": "payment"})


def reconcile(rows, db):
    for raw in rows:
        order = normalize(raw)
        if order["paid"]:
            db.setdefault(order["id"], {"state": "new", "source": "replay"})
