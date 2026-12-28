"""Flow Launcher plugin `Vikunja`: open tasks of a Vikunja instance (keyword `vk`).
`vk` lists open tasks by due date, `vk words` searches them; the `filter` setting holds the default
Vikunja filter, `vk @name words` uses a named filter of the `filters` setting. Enter opens the task; context menu
(Shift+Enter): mark done, copy link. URL from the plugin settings or the VIKUNJA_URL environment
variable; API token from VIKUNJA_API_TOKEN. Standard library only: Flow runs
`main.py <JSON-RPC request>` and reads the JSON answer on stdout. Self-check: `python main.py --selftest`."""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

import cache

ICON = "icon.png"
KEYWORD = "vk"  # autocompletion writes the whole query, keyword included
DEFAULT_FILTER = "done = false"
LIMIT = 15
TIMEOUT = 5


def base_url(settings):
    """Instance URL without trailing slash nor `/api/v1`."""
    url = ((settings.get("base_url") or "").strip() or os.environ.get("VIKUNJA_URL", "")).rstrip("/")
    return url[:-len("/api/v1")] if url.endswith("/api/v1") else url


def api(base, path, body=None):
    request = urllib.request.Request(
        base + "/api/v1" + path, method="GET" if body is None else "POST",
        data=None if body is None else json.dumps(body).encode("utf-8"),
        headers={"Authorization": "Bearer " + os.environ.get("VIKUNJA_API_TOKEN", ""),
                 "Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return json.load(response)


def message(title, subtitle=""):
    return [{"Title": title, "SubTitle": subtitle, "IcoPath": ICON}]


def subtitle(task):
    due = (task.get("due_date") or "")[:10]
    parts = ["Due " + due if due and not due.startswith("0001") else "No due date"]
    if task.get("priority"):
        parts.append(f"priority {task['priority']}")
    return " · ".join(parts)


def named_filters(settings):
    """{name: Vikunja filter} from the `filters` setting, one `name: filter` per line."""
    found = {}
    for line in (settings.get("filters") or "").splitlines():
        name, sep, expression = line.partition(":")
        if sep and name.strip() and expression.strip():
            found[name.strip().lower()] = expression.strip()
    return found


def query(text, settings):
    base = base_url(settings)
    if not base:
        return message("Vikunja: set the Vikunja URL in the plugin settings or VIKUNJA_URL", "Flow settings > Plugins > Vikunja")
    if not os.environ.get("VIKUNJA_API_TOKEN"):
        return message("Vikunja: set the VIKUNJA_API_TOKEN environment variable", "Then restart Flow Launcher")
    expression = (settings.get("filter") or "").strip() or DEFAULT_FILTER
    text = text.lstrip()  # keep a trailing space: it ends a `@name`
    if text.startswith("@"):  # `vk @name words`: named filter from the settings
        name, space, text = text[1:].partition(" ")
        filters = named_filters(settings)
        if name.lower() not in filters or not space:  # still typing the name: suggest the matching filters
            return [{"Title": "@" + n, "SubTitle": f, "IcoPath": ICON, "Score": 100,
                     "AutoCompleteText": f"{KEYWORD} @{n} ",
                     "JsonRPCAction": {"method": "Flow.Launcher.ChangeQuery",
                                       "parameters": [f"{KEYWORD} @{n} ", False], "dontHideAfterAction": True}}
                    for n, f in filters.items() if n.startswith(name.lower())] or message(
                "Vikunja: no filter @" + name, "Add `name: filter` lines in Flow settings > Plugins > Vikunja")
        expression, text = filters[name.lower()], text.strip()
    params = {"filter": expression, "sort_by": "due_date", "order_by": "asc", "per_page": LIMIT}
    if text.strip():
        params["s"] = text.strip()
    try:
        path = "/tasks?" + urllib.parse.urlencode(params)
        tasks = cache.cached("Vikunja", base + path, lambda: api(base, path), ttl=60) or []
    except urllib.error.HTTPError as exc:
        return message(f"Vikunja: HTTP {exc.code}", "Check VIKUNJA_API_TOKEN (expired?) and the Vikunja URL")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return message("Vikunja: unreachable", str(exc))
    results = []
    for rank, task in enumerate(tasks[:LIMIT]):
        link = f"{base}/tasks/{task['id']}"
        results.append({"Title": task.get("title") or "Untitled", "SubTitle": subtitle(task), "IcoPath": ICON,
                        "Score": LIMIT - rank, "JsonRPCAction": {"method": "open", "parameters": [link]},
                        "ContextData": [task["id"], link]})
    return results


def context_menu(task_id, link):
    return [
        {"Title": "Mark done", "SubTitle": link, "IcoPath": ICON,
         "JsonRPCAction": {"method": "done", "parameters": [task_id]}},
        {"Title": "Copy link", "SubTitle": link, "IcoPath": ICON,
         "JsonRPCAction": {"method": "copy", "parameters": [link]}},
    ]


def done(task_id, settings):
    """Vikunja's update replaces every field: send the whole task back with done set."""
    base = base_url(settings)
    task = api(base, f"/tasks/{int(task_id)}")
    task["done"] = True
    api(base, f"/tasks/{int(task_id)}", task)
    cache.clear("Vikunja")  # the task must leave the list now, not in a minute


def selftest():
    cache.ROOT = None  # tests never touch the real cache
    global api
    assert base_url({"base_url": "https://vk.example/api/v1/"}) == "https://vk.example"
    assert base_url({"base_url": "https://vk.example/"}) == "https://vk.example"
    assert subtitle({"due_date": "0001-01-01T00:00:00Z", "priority": 0}) == "No due date"
    assert subtitle({"due_date": "2026-12-30T00:00:00+01:00", "priority": 3}) == "Due 2026-12-30 · priority 3"
    calls = []

    def fake(base, path, body=None):
        calls.append((path, body))
        return {"id": 7, "title": "t", "done": False} if path == "/tasks/7" else [{"id": 7, "title": "t"}]

    api, real = fake, api
    os.environ.setdefault("VIKUNJA_API_TOKEN", "x")
    try:
        found = query("ged", {"base_url": "https://vk.example"})
        assert found[0]["JsonRPCAction"]["parameters"] == ["https://vk.example/tasks/7"], found
        assert "s=ged" in calls[0][0] and "done+%3D+false" in calls[0][0], calls
        done(7, {"base_url": "https://vk.example"})
        assert calls[-1] == ("/tasks/7", {"id": 7, "title": "t", "done": True}), calls
        named = {"base_url": "https://vk.example", "filter": "done = false && priority >= 3",
                 "filters": "moi: done = false && assignees in 'me@x'\nbad line\nurgent: priority >= 4"}
        query("", named)
        assert "priority+%3E%3D+3" in calls[-1][0], calls
        query("@moi audit", named)
        assert "assignees+in+%27me%40x%27" in calls[-1][0] and "s=audit" in calls[-1][0], calls
        suggestions = query("@u", named)
        assert [r["AutoCompleteText"] for r in suggestions] == ["vk @urgent "], suggestions
        assert query("@nope ", named)[0]["Title"] == "Vikunja: no filter @nope"
        query("@urgent ", named)  # Flow keeps the trailing space of a completed name
        assert "priority+%3E%3D+4" in calls[-1][0] and "s=" not in calls[-1][0], calls
    finally:
        api = real
    print("selftest ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
        sys.exit()
    request = json.loads(sys.argv[1])
    method, params = request.get("method"), request.get("parameters") or []
    settings = request.get("settings") or {}
    if method in ("query", "context_menu"):
        answer = query(params[0], settings) if method == "query" else context_menu(*params[0])
        sys.stdout.buffer.write(json.dumps({"result": answer}).encode("utf-8"))
    elif method == "open":
        os.startfile(params[0])
    elif method == "done":
        try:  # an exception here reaches Flow as a fatal error that closes its window
            done(params[0], settings)
        except (urllib.error.URLError, OSError) as exc:
            reason = f"HTTP {exc.code}" if isinstance(exc, urllib.error.HTTPError) else "unreachable"
            sys.stdout.buffer.write(json.dumps({"method": "Flow.Launcher.ShowMsg", "parameters": [
                "Vikunja: task not marked done", reason + " · check VIKUNJA_API_TOKEN", ""]}).encode("utf-8"))
    elif method == "copy":
        subprocess.run(["clip"], input=params[0].encode("utf-16"), creationflags=subprocess.CREATE_NO_WINDOW, check=False)
