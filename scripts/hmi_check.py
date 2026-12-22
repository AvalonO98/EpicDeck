#!/usr/bin/env python3
"""HMI regression: walk every page with real D-pad presses and check the ring.

Per step it asserts what a player would notice:
  * exactly one *painted* ring, and it is on the focused element;
  * the ring is visible (outline / shadow / border / scale) and not clipped
    by an overflow ancestor nor off-screen;
  * how many stale `gpfocus` classes are left behind (reported, not failed:
    some are invisible class leaks from Steam's native controls).

It records the focused control per step, so a dead key or a jump is visible in
the trace.

Usage:
    python scripts/hmi_check.py                  # full pass
    python scripts/hmi_check.py --json out.json
"""
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST = os.environ.get("DECK_HOST", "deck")
KEY = os.environ.get("DECK_KEY", os.path.expanduser("~/.ssh/epicdeck_steamdeck"))
SCP_HOST = "deck@steamdeck.local" if HOST == "deck" else HOST
KEYS = {"u": "up", "d": "down", "l": "left", "r": "right", "a": "enter", "b": "escape"}
TAB_CHIP = {"library": "游戏库", "downloads": "下载", "settings": "设置"}
HEADER = ("返回", "游戏库", "下载", "设置", "刷新")


def ssh(cmd, timeout=200):
    return subprocess.run(
        ["ssh", "-i", KEY, "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no", HOST, cmd],
        capture_output=True, text=True, timeout=timeout,
    )


def upload():
    for name in ("hmi_probe.js", "cdp_eval.py", "cdp_key.py", "cdp_wake.py"):
        subprocess.run(["scp", "-q", "-i", KEY, "-o", "StrictHostKeyChecking=no",
                        os.path.join(ROOT, "scripts", name), "%s:/tmp/%s" % (SCP_HOST, name)],
                       capture_output=True)


def js(expr, page="Steam 大屏幕模式"):
    quoted = expr.replace("'", "'\\''")
    r = ssh("cd /tmp && python3 cdp_eval.py '%s' '%s'" % (quoted, page))
    out = (r.stdout or "").strip()
    if not out:
        return {"err": (r.stderr or "")[:120]}
    try:
        val = json.loads(out)
    except ValueError:
        return {"raw": out}
    if isinstance(val, str):
        # cdp_eval JSON-encodes the result: a string result comes back as a
        # JSON string inside JSON. Only unwrap it when it really is JSON,
        # otherwise a plain text result ("...启动参数...") would throw and be
        # handed back as {"raw": ...} -- which is what made wait_detail fail.
        try:
            return json.loads(val)
        except ValueError:
            return val
    return val


def snap():
    r = ssh("cd /tmp && python3 cdp_eval.py @/tmp/hmi_probe.js 'Steam 大屏幕模式'")
    try:
        return json.loads(json.loads((r.stdout or "").strip()))
    except ValueError:
        return {"err": "snap", "raw": (r.stdout or "")[:160]}


def press(ch):
    r = ssh("cd /tmp && python3 cdp_key.py %s" % KEYS[ch])
    if r.returncode != 0:
        raise SystemExit("key failed: " + (r.stderr or "")[:160])
    time.sleep(0.28)


def surface():
    return bool(js("!!document.querySelector('.ed-surface')"))


def goto(tab):
    if not surface():
        js("(window.__epicdeck.openFullScreen('%s'), 'ok')" % tab, "SharedJSContext")
        time.sleep(2.2)
    else:
        js("(() => { const c = [...document.querySelectorAll('.ed-chip')].find(x => x.innerText.trim() === '%s'); if (c) c.click(); return 'ok'; })()" % TAB_CHIP[tab])
        time.sleep(1.2)


def chip_click(text):
    js("(() => { const c = [...document.querySelectorAll('.ed-chip')].find(x => x.innerText.trim().startsWith('%s')); if (c) c.click(); return 'ok'; })()" % text)
    time.sleep(1.0)


class Run:
    def __init__(self):
        self.rows = []
        self.issues = []
        self.leaks = 0

    def step(self, case, ch, note=""):
        press(ch)
        s = snap()
        act = s.get("active") or {}
        if act.get("clipped"):
            # A scroll that is still settling 0.28s after the press can read as
            # "clipped" for a frame (seen once on the detail page while async
            # content shifted the row). Look again once before calling it a bug;
            # a real clip stays clipped.
            time.sleep(0.25)
            s2 = snap()
            if not (s2.get("active") or {}).get("clipped"):
                s = s2
                act = s.get("active") or {}
        painted = s.get("paintedRings") or []
        row = {
            "case": case, "key": ch, "label": (act.get("label") or "")[:30],
            "cls": act.get("cls") or "",
            "painted": len(painted), "ringSame": bool(painted and painted[0].get("same")),
            "leaked": len(s.get("leaked") or []),
            "clipped": act.get("clipped"), "inView": act.get("inView"),
            "rect": act.get("rect"), "note": note,
        }
        prev = self.rows[-1] if self.rows else None
        row["moved"] = not (prev and prev["case"] == case and prev["label"] == row["label"]
                            and prev["rect"] == row["rect"])
        self.rows.append(row)
        self.leaks += row["leaked"]
        problems = []
        if row["painted"] != 1:
            problems.append("painted=%d" % row["painted"])
        if not row["ringSame"]:
            problems.append("ring not on focused element")
        if row["clipped"]:
            problems.append("clipped " + row["clipped"])
        if row["inView"] is False:
            problems.append("off-screen")
        if problems:
            self.issues.append({"case": case, "key": ch, "label": row["label"], "problems": problems})
        return row

    def walk(self, case, seq, note=""):
        for ch in seq.replace(" ", ""):
            self.step(case, ch, note)
        return self.rows[-1] if self.rows else None

    def check(self, case, ch, expect, note="", stay=False):
        """Press a key and assert where the focus ends up.

        `stay=True` marks a move that is *expected* to leave focus in place
        (typing in a text box), so the summary does not list it as a dead key.
        """
        row = self.step(case, ch, note)
        if stay:
            row["expectedStay"] = True
        if not expect(row):
            self.issues.append({"case": case, "key": ch, "label": row["label"],
                                "problems": ["expected: " + note]})
        return row

    def recover(self):
        """Nudge the page back from a lost-focus state (activeElement = body)."""
        for _ in range(3):
            a = snap().get("active")
            if a and (a.get("label") or "").strip() and a.get("inSurface"):
                return
            press("d")
            time.sleep(0.3)

    def to_header(self):
        self.recover()
        for _ in range(6):
            if (snap().get("active") or {}).get("label", "").strip() in HEADER:
                return
            self.step("nav.toHeader", "u")

    def to_tile(self, limit=8):
        self.recover()
        for _ in range(limit):
            s = snap()
            if "ed-tile" in ((s.get("active") or {}).get("cls") or ""):
                return True
            self.step("nav.toTile", "d")
        return False


def wait_detail():
    for _ in range(12):
        page = js("document.querySelector('.ed-surface').innerText.replace(/\\s+/g,' ').slice(0, 400)")
        if "启动参数" in (page if isinstance(page, str) else ""):
            return True
        time.sleep(0.4)
    return False


def main():
    upload()
    # A lit screensaver swallows every injected key, which looks exactly like
    # "the whole UI stopped responding" (199 empty steps on a sleeping Deck).
    ssh("python3 /tmp/cdp_wake.py >/dev/null 2>&1")
    time.sleep(0.8)
    run = Run()
    out_json = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None

    # -- A. header -------------------------------------------------------
    goto("library")
    chip_click("全部")
    run.to_header()
    run.walk("A.header", "rrrrr", "right across top tabs (wrap)")
    run.walk("A.header", "lllll", "left across top tabs (wrap)")

    # -- B. toolbar + filters + search ------------------------------------
    goto("library")
    chip_click("全部")
    run.to_header()
    run.walk("B.toolbar", "d", "down into filter row")
    run.walk("B.toolbar", "llll", "left across filters")
    run.walk("B.toolbar", "rrrrr", "right across filters/search/sort")

    # -- C. grid ---------------------------------------------------------
    goto("library")
    chip_click("全部")
    run.to_header()
    for _ in range(4):
        if run.to_tile():
            break
    run.walk("C.grid", "rrrrrr", "right across a row (wrap)")
    run.walk("C.grid", "ll", "left across a row")
    run.walk("C.grid", "d", "down one row")
    run.walk("C.grid", "dd", "down to last row")
    run.walk("C.grid", "uuu", "back up through grid/toolbar")

    # -- D. filter chips activate ----------------------------------------
    goto("library")
    chip_click("全部")
    run.to_header()
    run.walk("D.filter", "d", "to toolbar")
    # Find a filter chip by name: where `d` lands depends on which header tab was
    # last focused, and once the search box stopped trapping the cursor, two
    # lefts from the pager can stop at the search box instead of a chip. Guessing
    # a fixed count had the test press A on the sort dropdown and open its menu.
    for _ in range(6):
        if (snap().get("active") or {}).get("label", "").startswith("全部"):
            break
        run.step("D.filter", "l", "toward the first chip")
    run.step("D.filter", "a", "activate focused chip")
    time.sleep(0.8)
    run.step("D.filter", "r", "move to next chip")
    run.step("D.filter", "a", "activate")
    time.sleep(0.8)
    chip_click("全部")

    # -- E. open detail with A, walk it, B back --------------------------
    goto("library")
    chip_click("已安装")
    run.to_header()
    for _ in range(3):
        s = snap()
        if "ed-tile" in ((s.get("active") or {}).get("cls") or ""):
            break
        run.step("E.open", "d")
    run.step("E.open", "a", "activate tile -> detail")
    ok = wait_detail()
    run.rows.append({"case": "E.open", "key": "wait", "label": "detail:%s" % ok,
                     "cls": "", "painted": 1, "ringSame": True, "leaked": 0,
                     "clipped": None, "inView": True, "rect": None,
                     "note": "detail opened", "moved": True})
    if ok:
        run.walk("E.detail", "rr", "across the action row (danger button)")
        run.walk("E.detail", "ll", "back to the primary button")
        run.walk("E.detail", "uuuu", "up inside detail")
        run.walk("E.detail", "dddddddddddd", "down through detail")
        run.walk("E.detail", "uuuuuuuuuu", "back up")
        run.step("E.back", "b", "B leaves detail")
        time.sleep(1.0)
        s = snap()
        run.rows.append({"case": "E.back", "key": "check",
                         "label": (s.get("active") or {}).get("label", "")[:30], "cls": "",
                         "painted": s.get("ringCount"), "ringSame": True,
                         "leaked": len(s.get("leaked") or []), "clipped": None, "inView": True,
                         "rect": None, "note": "focus after back", "moved": True})

    # -- F. downloads ----------------------------------------------------
    goto("downloads")
    time.sleep(0.8)
    run.walk("F.downloads", "ddu", "toolbar/empty state")

    # -- G. settings -----------------------------------------------------
    goto("settings")
    time.sleep(0.8)
    run.walk("G.settings", "dddddddddddddddddddd", "down the whole settings page")
    run.walk("G.settings", "uuuuuu", "back up")

    # -- H. L1/R1 via the same callbacks the gamepad fires ----------------
    goto("settings")
    js("(() => { window.__epicdeckTab && window.__epicdeckTab(1); return 'ok'; })()")
    time.sleep(1.0)
    s = snap()
    run.rows.append({"case": "H.bumper", "key": "R1", "label": (s.get("active") or {}).get("label", "")[:30],
                     "cls": "", "painted": s.get("ringCount"), "ringSame": True,
                     "leaked": len(s.get("leaked") or []), "clipped": None, "inView": True, "rect": None,
                     "note": "tab switch", "moved": True})
    js("(() => { window.__epicdeckTab && window.__epicdeckTab(-1); return 'ok'; })()")
    time.sleep(0.8)
    goto("library")
    chip_click("全部")
    run.to_header()
    for _ in range(4):
        if run.to_tile():
            break
    js("(() => { window.__epicdeckBump && window.__epicdeckBump(1); return 'ok'; })()")
    time.sleep(1.0)
    s = snap()
    run.rows.append({"case": "H.bumper", "key": "R1", "label": (s.get("active") or {}).get("label", "")[:30],
                     "cls": "", "painted": s.get("ringCount"), "ringSame": True,
                     "leaked": len(s.get("leaked") or []), "clipped": None, "inView": True, "rect": None,
                     "note": "page flip", "moved": True})

    # -- I. search box is not a focus trap (HMI D4) ------------------------
    goto("library")
    chip_click("全部")
    run.to_header()
    run.walk("I.search", "d", "down into the toolbar")
    for _ in range(4):
        if (snap().get("active") or {}).get("tag") == "INPUT":
            break
        run.step("I.search", "r", "toward the search box")
    run.check("I.search", "l", lambda r: "未安装" in r["label"],
              "empty box: left leaves to 未安装")
    run.check("I.search", "r", lambda r: r["label"] == "input",
              "right returns to the search box")
    run.check("I.search", "r", lambda r: "字母" in r["label"],
              "empty box: right leaves to 排序")
    run.check("I.search", "l", lambda r: r["label"] == "input",
              "left returns to the search box")

    # Text in the box: arrows still belong to the caret, except at its edges.
    js("(() => { const i = document.querySelector('.ed-surface input'); if (!i) return 'no'; "
       "const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set; "
       "set.call(i, 'abc'); i.dispatchEvent(new Event('input', { bubbles: true })); "
       "i.focus(); i.setSelectionRange(2, 2); return 'ok'; })()")
    time.sleep(0.4)
    run.check("I.search", "l", lambda r: r["label"] == "input",
              "caret mid-text: left stays in the box", stay=True)
    js("(() => { const i = document.querySelector('.ed-surface input'); i.focus(); i.setSelectionRange(0, 0); return 'ok'; })()")
    time.sleep(0.2)
    run.check("I.search", "l", lambda r: "未安装" in r["label"],
              "caret at start: left leaves")
    run.check("I.search", "r", lambda r: r["label"] == "input",
              "back to the search box")
    js("(() => { const i = document.querySelector('.ed-surface input'); i.focus(); i.setSelectionRange(3, 3); return 'ok'; })()")
    time.sleep(0.2)
    run.check("I.search", "r", lambda r: "字母" in r["label"],
              "caret at end: right leaves")
    # Put the library back the way we found it (empty query).
    js("(() => { const i = document.querySelector('.ed-surface input'); if (!i) return 'no'; "
       "i.focus(); const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set; "
       "set.call(i, ''); i.dispatchEvent(new Event('input', { bubbles: true })); return 'ok'; })()")
    time.sleep(0.6)

    # -- summary ----------------------------------------------------------
    dead = [r for r in run.rows
            if not r.get("moved") and r["key"] not in ("check", "R1")
            and not r.get("expectedStay")]
    print("steps=%d issues=%d dead=%d leaked_classes=%d" % (len(run.rows), len(run.issues), len(dead), run.leaks))
    for b in run.issues:
        print("  !! %-12s %s  %-28s %s" % (b["case"], b["key"], b["label"][:28], "; ".join(b["problems"])))
    if dead:
        print("dead keys:")
        for r in dead:
            print("  -- %-12s %s  %-28s (%s)" % (r["case"], r["key"], r["label"][:28], r["note"]))
    if out_json:
        with open(out_json, "w", encoding="utf-8") as fh:
            json.dump({"rows": run.rows, "issues": run.issues}, fh, ensure_ascii=False, indent=1)
    return 1 if run.issues else 0


if __name__ == "__main__":
    sys.exit(main())
