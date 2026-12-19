def normalize(raw):
    # 早期只接了两类远程单。
    return {**raw, "online": raw["kind"] in ("video", "repeat")}
