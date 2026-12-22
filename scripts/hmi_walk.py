#!/usr/bin/env python3
"""Drive the plugin with real D-pad keys and report focus-ring state per step.

Usage:
    python scripts/hmi_walk.py library d d r r u l
    python scripts/hmi_walk.py settings --open d d d

Each letter is a key: u/d/l/r = direction, a = Enter, b = Escape, [ = L1, ] = R1.
`--open` opens the given page first (library/downloads/settings); `--click`
clicks the first element matching a CSS selector before walking (for getting
into a detail page).

Output is one JSON object per step; `--rings` additionally prints a table.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST = os.environ.get("DECK_HOST", "deck")
KEY = os.environ.get("DECK_KEY", os.path.expanduser("~/.ssh/epicdeck_steamdeck"))
KEYMAP = {"u": "up", "d": "down", "l": "left", "r": "right", "a": "enter", "b": "escape", "[": "l1", "]": "r1"}
PAGE_KEY = {"library": "library", "downloads": "downloads", "settings": "settings"}


def ssh(cmd, timeout=120):
    return subprocess.run(
        ["ssh", "-i", KEY, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no", HOST, cmd],
        capture_output=True, text=True, timeout=timeout,
    )


def upload_probe():
    # `scp deck:...` fails on this setup while `ssh deck` works (the alias comes
    # from ~/.ssh/config, which scp's argument parser does not accept here), so
    # spell the host out for the copy.
    dest = "deck@steamdeck.local" if HOST == "deck" else HOST
    r = subprocess.run(
        ["scp", "-q", "-i", KEY, "-o", "StrictHostKeyChecking=no",
         os.path.join(ROOT, "scripts", "hmi_probe.js"), "%s:/tmp/hmi_probe.js" % dest],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        raise SystemExit("upload probe failed: " + r.stderr[:200])


def eval_js(expr, page="Steam 大屏幕模式"):
    quoted = expr.replace("'", "'\\''")
    r = ssh("cd /tmp && python3 cdp_eval.py '%s' '%s'" % (quoted, page))
    out = (r.stdout or "").strip()
    if not out:
        raise SystemExit("no output: " + (r.stderr or "")[:200])
    try:
        val = json.loads(out)
        return json.loads(val) if isinstance(val, str) else val
    except ValueError:
        return {"raw": out}


def snap():
    r = ssh("cd /tmp && python3 cdp_eval.py @/tmp/hmi_probe.js 'Steam 大屏幕模式'")
    out = (r.stdout or "").strip()
    if not out:
        raise SystemExit("no probe output: " + (r.stderr or "")[:200])
    try:
        return json.loads(json.loads(out))
    except ValueError:
        return {"raw": out}


def press(key):
    r = ssh("cd /tmp && python3 cdp_key.py %s" % key)
    if r.returncode != 0:
        raise SystemExit("key failed: " + (r.stderr or "")[:200])


def main():
    argv = sys.argv[1:]
    if not argv:
        print(__doc__)
        return 2
    page = argv[0]
    keys = [k for k in argv[1:] if not k.startswith("--")]
    if "--open" in argv and page in PAGE_KEY:
        ssh("python3 /tmp/cdp_wake.py >/dev/null 2>&1")
        upload_probe()
        eval_js("(window.__epicdeck.openFullScreen('%s'), 'ok')" % PAGE_KEY[page], "SharedJSContext")
        ssh("sleep 2")
    else:
        ssh("python3 /tmp/cdp_wake.py >/dev/null 2>&1")
        upload_probe()

    rows = []
    for k in keys:
        press(KEYMAP.get(k, k))
        s = snap()
        rows.append((k, s))
        act = s.get("active") or {}
        ring = act.get("ring") or {}
        rc = act.get("rect") or {}
        print("%-2s %-28s rings=%s %s clip=%s view=%s x=%s y=%s" % (
            k, (act.get("label") or "?")[:28], s.get("ringCount"),
            "".join(n[0] for n, v in ring.items() if n != "ok" and v),
            act.get("clipped"), act.get("inView"), rc.get("x"), rc.get("y")))
    print(json.dumps(rows, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
