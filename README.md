# Flow.Launcher.Plugin.Vikunja

Search the open tasks of a [Vikunja](https://vikunja.io) instance from Flow Launcher, through the Vikunja API.

Action keyword: `vk`.

## Usage

- `vk` lists the open tasks by due date; `vk words` searches the open tasks.
- `vk @name words` uses a named filter; `vk @` lists them, Tab completes the name.
- Enter opens the task in the default browser. Context menu (Shift+Enter): mark done, copy link.

## Settings

- URL: Flow Launcher settings > Plugins > Vikunja > `Vikunja URL`, or the `VIKUNJA_URL` environment variable (a trailing `/api/v1` is accepted).
- API token: create one in Vikunja (Settings > API Tokens) with the `tasks` read and update permissions, store it in the `VIKUNJA_API_TOKEN` user environment variable, then restart Flow Launcher. The token is never stored in the plugin settings.

- `Default filter`: [Vikunja filter](https://vikunja.io/docs/filters) applied to every query, for example `done = false && assignees in 'me@example.com'` (default `done = false`).
- `Named filters`: one `name: filter` line each, for example `urgent: done = false && priority >= 4`.

## Install

Requires Flow Launcher with Python 3.8+ (Flow can download its own Python). Standard library only, no `pip install`.

```powershell
git clone https://github.com/malys/Flow.Launcher.Plugin.Vikunja "$env:APPDATA\FlowLauncher\Plugins\Vikunja"
```

Then restart Flow Launcher. An application firewall must allow `python.exe` to reach the Vikunja server.

## Update

Run `git pull` in the plugin folder, then restart Flow Launcher: Flow keeps the plugin running and loads new code only at startup.
Do not use Flow's "Reload Plugin Data": in Flow 2.1.4 it stops the plugins of this type until the next restart.

## Check

```powershell
python main.py --selftest
```

## License

[GPL-3.0-or-later](LICENSE).
