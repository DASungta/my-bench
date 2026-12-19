from adapter.orders import normalize


def entries(raw):
    order = normalize(raw)
    if not order["paid"]:
        return []
    names = ["guide"]
    if order["prefill"]:
        names.append("prefill")
    return names


def open_link(raw, name):
    if raw["paid"] and name == "guide":
        return "/guides/" + raw["id"]
    if raw["paid"] and raw["prefill"] and name == "prefill":
        return "/forms/" + raw["id"]
    return "/orders/" + raw["id"]
