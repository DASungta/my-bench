def on_complete(db, event):
    with db.transaction():
        ok = db.claim(event.tenant, event.request, event.delivery)
        if not ok:
            return "duplicate"
        db.debit(event.tenant, event.amount)
    return "ok"
