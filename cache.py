"""JSON cache shared by malys' Flow Launcher plugins (same file in each plugin repository).
Keeps results between queries and Flow restarts, in
%APPDATA%\\FlowLauncher\\Cache\\Plugins\\<plugin>. Self-check: `python cache.py`.

SPDX-License-Identifier: GPL-3.0-or-later"""
import hashlib
import json
import os
import tempfile
import threading
import time

ROOT = os.path.join(os.environ.get("APPDATA", ""), "FlowLauncher", "Cache", "Plugins")  # None: no cache (tests)
KEEP = 86400  # entries unused for a day are deleted


def folder(plugin):
    return os.path.join(ROOT, plugin)


def cached(plugin, key, compute, ttl=None, files=()):
    """compute(), reused while younger than `ttl` seconds (None: no age limit) and while every
    path of `files` keeps its modification time. The value must be JSON (tuples come back as lists)."""
    if ROOT is None:
        return compute()
    stamp = [[f, os.path.getmtime(f)] for f in files if os.path.exists(f)]
    path = os.path.join(folder(plugin), hashlib.sha1(key.encode("utf-8")).hexdigest() + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            entry = json.load(f)
        if entry["stamp"] == stamp and (ttl is None or time.time() - entry["time"] < ttl):
            return entry["value"]
    except (OSError, ValueError, KeyError):
        pass
    value = compute()
    os.makedirs(folder(plugin), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"  # queries run in parallel threads: write aside, then swap
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"time": time.time(), "stamp": stamp, "value": value}, f)
    os.replace(tmp, path)
    prune(plugin)
    return value


def prune(plugin):
    with os.scandir(folder(plugin)) as entries:
        for e in entries:
            if time.time() - e.stat().st_mtime > KEEP:
                try:
                    os.remove(e.path)
                except OSError:
                    pass


def clear(plugin):
    """Forget every entry, e.g. after a change made through the plugin."""
    if ROOT is not None and os.path.isdir(folder(plugin)):
        for name in os.listdir(folder(plugin)):
            os.remove(os.path.join(folder(plugin), name))


if __name__ == "__main__":
    ROOT = tempfile.mkdtemp()
    calls = []
    compute = lambda: calls.append(1) or ["v", len(calls)]  # noqa: E731
    assert cached("t", "k", compute, ttl=60) == ["v", 1] and cached("t", "k", compute, ttl=60) == ["v", 1]
    assert cached("t", "other", compute, ttl=60) == ["v", 2]
    assert cached("t", "k", compute, ttl=0) == ["v", 3]  # expired
    source = os.path.join(ROOT, "source.txt")
    open(source, "w").close()
    assert cached("t", "f", compute, files=[source]) == ["v", 4] and cached("t", "f", compute, files=[source]) == ["v", 4]
    os.utime(source, (1, 1))
    assert cached("t", "f", compute, files=[source]) == ["v", 5]  # file changed
    clear("t")
    assert cached("t", "f", compute, files=[source]) == ["v", 6]
    ROOT = None
    assert cached("t", "f", compute) == ["v", 7] and cached("t", "f", compute) == ["v", 8]
    print("selftest ok")
