"""JSON-RPC v2 loop shared by malys' Flow Launcher plugins (same file in each plugin repository).
Flow starts the plugin once ("Language": "python_v2") and writes one JSON-RPC 2.0 message per line on
its stdin. Each request runs in its own thread, so a slow query never blocks the next one.
Child processes must not inherit stdin nor stdout: they are Flow's channel. Self-check: `python rpc.py`.

SPDX-License-Identifier: GPL-3.0-or-later"""
import json
import sys
import threading

settings = {}  # plugin settings of the last query: Flow sends them with queries only
_lock = threading.Lock()


def send(message):
    data = json.dumps({"jsonrpc": "2.0", **message}).encode("ascii") + b"\n"
    with _lock:
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()


def flow(method, *params):
    """Call a method of Flow's public API, e.g. flow("ShowMsg", title, subtitle, "")."""
    send({"method": method, "params": params})


def rows(found):
    """Flow fails on a result without action: give it one that does nothing."""
    return {"result": [{"JsonRPCAction": {"method": "nothing", "parameters": []}, **row} for row in found]}


def call(handlers, method, params):
    """Result of a request. `query` gets (text, settings), `context_menu` the ContextData of the
    result, any other handler the `parameters` of its JsonRPCAction."""
    global settings
    if method == "query":
        settings = params[1] or {}
        return rows(handlers["query"](params[0]["search"], settings))
    if method == "context_menu":
        known = method in handlers and params[0] is not None
        return rows(handlers[method](params[0]) if known else [])
    if method in ("initialize", "reload_data", "close"):
        return {}
    if method == "nothing":
        return {"hide": False}
    arguments = (params[0] if params else None) or []
    if method.startswith("Flow.Launcher."):
        name = method[len("Flow.Launcher."):]
        flow(name, *arguments)
        return {"hide": name != "ChangeQuery"}
    try:
        handlers[method](*arguments)
    except Exception as exc:  # an error answer would reach Flow as a fatal error
        flow("ShowMsg", f"{method} failed", f"{type(exc).__name__}: {exc}", "")
    return {"hide": True}


def serve(handlers, lines=None):
    """Answer Flow until it closes stdin."""
    waiting = set()  # ids of unanswered requests

    def answer(number, body):
        with _lock:
            if number not in waiting:
                return  # cancelled meanwhile
            waiting.remove(number)
        send({"id": number, **body})

    def run(number, method, params):
        try:
            answer(number, {"result": call(handlers, method, params)})
        except Exception as exc:
            answer(number, {"error": {"code": -32000, "message": f"{type(exc).__name__}: {exc}"}})

    for line in lines or sys.stdin.buffer:
        message = json.loads(line)
        method, number, params = message.get("method"), message.get("id"), message.get("params") or []
        if method == "$/cancelRequest":  # the user typed on: free Flow now, the thread ends by itself
            answer(params["id"], {"error": {"code": -32800, "message": "cancelled"}})
        elif method and number is not None:
            with _lock:
                waiting.add(number)
            threading.Thread(target=run, args=(number, method, params), daemon=True).start()


if __name__ == "__main__":
    import queue

    sent, inbox, release = queue.Queue(), queue.Queue(), threading.Event()
    send = sent.put
    done = []

    def slow_or_echo(text, given):
        if text == "slow":
            release.wait(5)
        return [{"Title": text + given.get("mark", "")}]

    def request(number, method, *params):
        inbox.put(json.dumps({"id": number, "method": method, "params": params}))
        return sent.get(timeout=5)

    threading.Thread(target=serve, daemon=True, args=(
        {"query": slow_or_echo, "open": done.append, "fail": lambda: 1 / 0}, iter(inbox.get, None))).start()
    assert request(1, "initialize", {}) == {"id": 1, "result": {}}
    inbox.put(json.dumps({"id": 2, "method": "query", "params": [{"search": "slow"}, {}]}))
    row = request(3, "query", {"search": "é"}, {"mark": "!"})  # not blocked by the slow query
    assert row["id"] == 3 and row["result"]["result"][0]["Title"] == "é!", row
    assert settings == {"mark": "!"}
    inbox.put(json.dumps({"method": "$/cancelRequest", "params": {"id": 2}}))
    assert sent.get(timeout=5)["error"]["code"] == -32800
    release.set()  # the late answer of a cancelled query is dropped: the next message is the next answer
    assert request(4, "open", ["x"]) == {"id": 4, "result": {"hide": True}} and done == ["x"]
    assert request(5, "context_menu", None) == {"id": 5, "result": {"result": []}}
    assert request(6, "nothing", []) == {"id": 6, "result": {"hide": False}}
    assert request(7, "Flow.Launcher.ChangeQuery", ["vk ", False]) == {"method": "ChangeQuery", "params": ("vk ", False)}
    assert sent.get(timeout=5) == {"id": 7, "result": {"hide": False}}
    assert request(8, "fail", [])["method"] == "ShowMsg" and sent.get(timeout=5)["result"] == {"hide": True}
    print("selftest ok")
