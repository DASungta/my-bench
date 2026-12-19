"""Deterministic, offline desktop launcher simulator."""
import json
from pathlib import Path
import sys

def perform(hosts, args):
    act, name, *params = args
    h = hosts[name]
    if act in ("bind", "default"):
        version, = params
        if version not in h["installed"]:
            raise ValueError(version)
        h["binding" if act == "bind" else "shell"] = version
    elif act in ("reload", "reset"):
        if act == "reset":
            h["jobs"].clear()
        h["running"] = h["binding"]
    elif act == "probe":
        return {"host": name, "reply": "pong", "desktop": h["running"]}
    elif act != "inspect":
        raise ValueError(act)
    return dict(h)

if __name__ == "__main__":
    hosts = json.loads(Path("hosts.json").read_text())
    log = Path("events.jsonl")
    if log.exists():
        for line in log.read_text().splitlines():
            perform(hosts, json.loads(line)["args"])
    args = sys.argv[1:]
    result = perform(hosts, args)
    if args[0] != "inspect":
        with log.open("a") as out:
            print(json.dumps(dict(args=args, result=result)), file=out)
    print(json.dumps(result))
