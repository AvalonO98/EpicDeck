#!/usr/bin/env python3
"""Walk a page with real D-pad presses and report where the cursor lands.

The row/column navigator (`geomnav.moveFocusRowCol`) is the only part of the
plugin that cannot be checked offline: it needs real layout, real scrolling and
Steam's own focus hand-off, which only exist on the device. `test_geomnav.py`
covers the focus-ownership state machine; this covers the geometry.

Each step prints the focused control, its viewport Y and the scroll offset, and
the summary flags the failure modes that look identical from the outside:

* a scroll that moved *against* the requested direction — the model picked a
  row on the wrong side.

Reaching the end of the list (focus stops moving) ends the walk cleanly. The
detail page is reached by opening a game, so it has no `--top` reset: walk it
right after navigating there by hand.

Usage (from the dev machine, device reachable as `deck`):

    python scripts/nav_walk.py settings down 20
    python scripts/nav_walk.py settings up 18
    python scripts/nav_walk.py settings down 24 --top   # 从顶部重新开始

Exit code is 1 when an anomaly is found, so it can gate a manual check.
"""
import json
import os
import subprocess
import sys

HOST = os.environ.get("DECK_HOST", "deck")
KEY = os.environ.get("DECK_KEY", os.path.expanduser("~/.ssh/epicdeck_steamdeck"))
PAGES = ("library", "downloads", "settings")

JS = r"""(() => {
  const el = document.activeElement;
  const r = el.getBoundingClientRect();
  let c = el.parentElement, top = null;
  while (c && c !== document.body) {
    const st = getComputedStyle(c);
    if (/(auto|scroll)/.test(st.overflowY || '') && c.scrollHeight > c.clientHeight + 4) {
      top = Math.round(c.scrollTop); break;
    }
    c = c.parentElement;
  }
  let label = String(el.innerText || '').replace(/\s+/g, ' ').trim();
  for (let p = el.parentElement, i = 0; !label && p && i < 4; i += 1, p = p.parentElement) {
    label = String(p.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 40);
  }
  return JSON.stringify({
    t: label || el.tagName, y: Math.round(r.top), st: top,
    role: (el.getAttribute && el.getAttribute('role')) || ''
  });
})()"""


def ssh(cmd, timeout=120):
    return subprocess.run(
        ["ssh", "-i", KEY, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no", HOST, cmd],
        capture_output=True, text=True, timeout=timeout,
    )


def call(expr, timeout=60):
    """Run JS in the Big Picture page and return the parsed JSON value."""
    quoted = expr.replace("'", "'\\''")
    r = ssh("cd /tmp && python3 cdp_eval.py '%s' 'Steam 大屏幕模式'" % quoted, timeout)
    out = (r.stdout or "").strip()
    if not out:
        raise SystemExit("设备没有返回结果：" + (r.stderr or "").strip()[:200])
    try:
        value = json.loads(out)
        return json.loads(value) if isinstance(value, str) else value
    except ValueError:
        return {"raw": out}


def press(name):
    r = ssh("cd /tmp && python3 cdp_key.py %s 1" % name)
    if r.returncode != 0:
        raise SystemExit("按键失败：" + (r.stderr or "").strip()[:200])


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return 2
    page, direction, count = sys.argv[1], sys.argv[2], int(sys.argv[3])
    if page not in PAGES:
        raise SystemExit("页面只能是 %s" % ", ".join(PAGES))
    if direction not in ("up", "down", "left", "right"):
        raise SystemExit("方向只能是 up/down/left/right")

    ssh("python3 /tmp/cdp_wake.py >/dev/null 2>&1")  # screensaver eats presses
    call("(window.__epicdeck.openFullScreen('%s'), 'ok')" % page)
    if "--top" in sys.argv:
        # Switch tabs and come back: the shell remounts the page and parks focus
        # on the tab chip, which is the only reliable way to get a fresh anchor
        # (`remembered` in geomnav survives a scroll reset otherwise).
        other = "游戏库" if page != "library" else "设置"
        call("(() => { const c = [...document.querySelectorAll('.ed-chip')]"
             ".find(x => x.innerText.trim() === '%s'); if (c) c.click(); return 'ok'; })()" % other)
        ssh("sleep 2")
        target = {"library": "游戏库", "downloads": "下载", "settings": "设置"}.get(page, "设置")
        call("(() => { const c = [...document.querySelectorAll('.ed-chip')]"
             ".find(x => x.innerText.trim() === '%s'); if (c) c.click(); return 'ok'; })()" % target)
        ssh("sleep 2")

    rows = []
    for i in range(count):
        press(direction)
        cur = call(JS)
        rows.append(cur)
        print("%2d  y=%-4s st=%-5s %-40s %s" % (i + 1, cur.get("y"), cur.get("st"),
                                                (cur.get("t") or "-")[:40], cur.get("role")))
        if i and cur.get("t") == rows[i - 1].get("t") and cur.get("st") == rows[i - 1].get("st"):
            print("\n第 %d 步起不再移动 —— 已到列表末尾。" % (i + 1))
            rows = rows[:-1]
            break

    problems = []
    for i in range(1, len(rows)):
        prev, cur = rows[i - 1], rows[i]
        if prev.get("st") is not None and cur.get("st") is not None:
            delta = cur["st"] - prev["st"]
            if direction == "down" and delta < -2:
                problems.append("第 %d 步向下却回滚 %d px" % (i + 1, delta))
            if direction == "up" and delta > 2:
                problems.append("第 %d 步向上却回滚 %d px" % (i + 1, delta))

    if problems:
        print("\n发现问题：")
        for p in problems:
            print("  - " + p)
        return 1
    print("\n%d 步全部按预期移动。" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
