# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, EpicDeck Contributors

"""Steam non-Steam-game shortcut integration.

`shortcuts.vdf` lives in `~/.local/share/Steam/userdata/<userid>/config/` and
uses Valve's KeyValues **binary** format, which looks like this:

    \\x00 "shortcuts" \\x00
        \\x00 "0" \\x00
            \\x02 "appid"   \\x00 <int32>
            \\x01 "AppName" \\x00 <utf8> \\x00
            \\x01 "Exe"     \\x00 <utf8> \\x00
            ...
            \\x00 "tags" \\x00 \\x01 "0" \\x00 <utf8> \\x00 \\x08
        \\x08                     # end of entry block
    \\x08                         # end of root

An earlier version of this module wrote a hand-rolled "null-terminated
strings in a row" layout instead. Steam cannot parse that, treats the whole
file as corrupt and drops *every* non-Steam shortcut the user had. This
implementation therefore:

  * parses the real format into a nested dict and keeps fields it does not
    understand, so nothing is lost on a round trip;
  * refuses to write when the existing file cannot be parsed (fail closed
    rather than clobber it);
  * keeps a timestamped backup before every write;
  * re-parses its own output and compares entry counts before swapping the
    file in with an atomic rename.
"""

import functools
import os
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import zlib

TYPE_BLOCK = 0x00
TYPE_STRING = 0x01
TYPE_INT32 = 0x02
TYPE_FLOAT32 = 0x03
TYPE_UINT64 = 0x07
TYPE_END = 0x08

MAX_BACKUPS = 8


#: `shortcuts.vdf` is read-modify-written from two places: the event loop
#: (install finished → add shortcut) and a thread pool (`set_setting` →
#: `_sync_launcher_scripts` → icon backfill). Without a lock they interleave,
#: share one temp file and lose entries — 8 concurrent writers left 1 entry in
#: the audit's repro (3.6). The lock serialises the whole read→modify→save.
_VDF_LOCK = threading.RLock()


def _serialized(fn):
    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        with _VDF_LOCK:
            return fn(self, *args, **kwargs)

    return wrapper


class SteamError(Exception):
    pass


class VdfError(SteamError):
    pass


# ---------------------------------------------------------------- vdf codec

def vdf_loads(raw: bytes) -> dict:
    """Parse KeyValues binary data into a nested dict."""
    pos = 0
    n = len(raw)

    def read_cstr():
        nonlocal pos
        end = raw.find(b"\x00", pos)
        if end < 0:
            raise VdfError("字符串未终止 (offset %d)" % pos)
        # surrogateescape keeps bytes that are not valid UTF-8 (older tools /
        # Windows-era entries wrote GBK): they survive the round-trip instead of
        # being flattened to U+FFFD by "replace".
        value = raw[pos:end].decode("utf-8", "surrogateescape")
        pos = end + 1
        return value

    def parse_block(depth: int = 0) -> dict:
        nonlocal pos
        if depth > 32:
            raise VdfError("嵌套层级过深")
        out = {}
        while True:
            if pos >= n:
                raise VdfError("文件意外结束 (offset %d)" % pos)
            kind = raw[pos]
            pos += 1
            if kind == TYPE_END:
                return out
            key = read_cstr()
            if kind == TYPE_BLOCK:
                out[key] = parse_block(depth + 1)
            elif kind == TYPE_STRING:
                out[key] = read_cstr()
            elif kind == TYPE_INT32:
                if pos + 4 > n:
                    raise VdfError("int32 越界")
                out[key] = struct.unpack("<i", raw[pos:pos + 4])[0]
                pos += 4
            elif kind == TYPE_UINT64:
                if pos + 8 > n:
                    raise VdfError("uint64 越界")
                out[key] = struct.unpack("<Q", raw[pos:pos + 8])[0]
                pos += 8
            elif kind == TYPE_FLOAT32:
                if pos + 4 > n:
                    raise VdfError("float32 越界")
                out[key] = struct.unpack("<f", raw[pos:pos + 4])[0]
                pos += 4
            else:
                raise VdfError("不支持的字段类型 0x%02x (key=%r)" % (kind, key))

    if not raw:
        return {}
    data = parse_block()
    return data


def vdf_dumps(data: dict) -> bytes:
    """Serialise a nested dict into KeyValues binary data."""
    buf = bytearray()

    def write_block(node, depth: int = 0):
        if depth > 32:
            raise VdfError("嵌套层级过深")
        for key, value in node.items():
            k = str(key).encode("utf-8", "surrogateescape") + b"\x00"
            if isinstance(value, dict):
                buf.extend(bytes([TYPE_BLOCK]) + k)
                write_block(value, depth + 1)
                buf.extend(bytes([TYPE_END]))
            elif isinstance(value, bool):
                buf.extend(bytes([TYPE_INT32]) + k + struct.pack("<i", 1 if value else 0))
            elif isinstance(value, int):
                v = value
                if v < -0x80000000 or v > 0xFFFFFFFF:
                    raise VdfError("整数越界: %r" % value)
                if v > 0x7FFFFFFF:  # store large ids as signed int32
                    v -= 0x100000000
                buf.extend(bytes([TYPE_INT32]) + k + struct.pack("<i", v))
            elif isinstance(value, float):
                buf.extend(bytes([TYPE_FLOAT32]) + k + struct.pack("<f", value))
            else:
                buf.extend(
                    bytes([TYPE_STRING])
                    + k
                    + str(value).encode("utf-8", "surrogateescape")
                    + b"\x00"
                )

    write_block(data)
    buf.extend(bytes([TYPE_END]))
    return bytes(buf)


# ----------------------------------------------------------------- shortcuts

def make_appid(exe: str, app_name: str) -> int:
    """Derive a stable unsigned appid the way Steam does for non-Steam games.

    Steam hashes `<exe><name>` with CRC32 and forces the top bit, which lands
    the value in the 2^31..2^32 range. Only the low 31 bits distinguish
    entries, so collisions are rare enough for a library of a few hundred.
    """
    key = "%s%s" % (exe, app_name)
    crc = zlib.crc32(key.encode("utf-8")) & 0xFFFFFFFF
    return crc | 0x80000000


def appid_for(exe: str, title: str) -> int:
    """The appid Steam derives for a shortcut with this exe and display name.

    Needed before the entry exists: the Proton wrapper is keyed by that appid
    (so the compatdata prefix lines up with the library entry) and it has to be
    written before the shortcut is created.
    """
    return make_appid((exe or "").strip(), (title or "").strip())


def _unquote(value) -> str:
    s = str(value or "").strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        return s[1:-1]
    return s


def _quote(value: str) -> str:
    s = str(value or "").strip()
    if not s:
        return ""
    if s[0] == '"' and s[-1] == '"':
        return s
    return '"%s"' % s


class ShortcutEntry:
    def __init__(self, appid: int, app_name: str, exe: str, start_dir: str,
                 icon: str = "", launch_options: str = "", tags=None):
        self.appid = appid          # unsigned 32-bit, as Steam URLs use it
        self.app_name = app_name
        self.exe = exe
        self.start_dir = start_dir
        self.icon = icon
        self.launch_options = launch_options
        self.tags = list(tags or [])


def _entry_from_dict(node: dict) -> ShortcutEntry:
    tags = node.get("tags")
    tag_list = []
    if isinstance(tags, dict):
        for k in sorted(tags, key=lambda x: str(x)):
            tag_list.append(str(tags[k]))
    return ShortcutEntry(
        appid=int(node.get("appid", 0)) & 0xFFFFFFFF,
        app_name=str(node.get("AppName", "")),
        exe=_unquote(node.get("Exe")),
        start_dir=_unquote(node.get("StartDir")),
        icon=str(node.get("icon", "") or ""),
        launch_options=str(node.get("LaunchOptions", "") or ""),
        tags=tag_list,
    )


class SteamShortcuts:
    def __init__(self):
        self.userdata_root = os.path.expanduser(
            "~/.local/share/Steam/userdata")

    # -- account dir selection -------------------------------------------
    def _config_dir(self):
        """Pick the config dir of the account Steam actually uses.

        `userdata` can contain several numeric ids, including `0` (a stub
        directory for the "no account" case). Choosing the first one blindly
        used to send shortcuts to `userdata/0/config`, where Steam never looks.
        """
        if not os.path.isdir(self.userdata_root):
            return None
        # Steam writes the signed-in account here. The mtime heuristic below
        # can pick the *other* account on a shared Deck, which puts shortcuts
        # where the current user never looks.
        active = self._active_user()
        if active:
            cfg = os.path.join(self.userdata_root, active, "config")
            if os.path.isdir(cfg):
                return cfg
        candidates = []
        try:
            uids = os.listdir(self.userdata_root)
        except OSError:
            return None
        for uid in uids:
            if not uid.isdigit():
                continue
            cfg = os.path.join(self.userdata_root, uid, "config")
            if not os.path.isdir(cfg):
                continue
            score = 0
            if os.path.isfile(os.path.join(cfg, "shortcuts.vdf")):
                score += 10
            if os.path.isfile(os.path.join(cfg, "localconfig.vdf")):
                score += 5
            if uid == "0":
                score -= 100
            try:
                score += min(os.path.getmtime(cfg) / 1e9, 1)
            except OSError:
                pass
            candidates.append((score, cfg))
        if not candidates:
            return None
        candidates.sort(key=lambda c: c[0], reverse=True)
        return candidates[0][1]

    def _active_user(self) -> str:
        """Numeric Steam id of the signed-in account, from registry.vdf."""
        for path in (
            os.path.expanduser("~/.steam/registry.vdf"),
            os.path.expanduser("~/.local/share/Steam/registry.vdf"),
        ):
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read(300000)
            except OSError:
                continue
            match = re.search(r'"ActiveUser"\s+"(\d+)"', text)
            if match:
                return match.group(1)
        return ""

    def _shortcuts_path(self):
        cfg = self._config_dir()
        if not cfg:
            return None
        return os.path.join(cfg, "shortcuts.vdf")

    # -- load / save ------------------------------------------------------
    def _load_tree(self, path: str) -> dict:
        if not os.path.isfile(path):
            return {"shortcuts": {}}
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except OSError as e:
            raise SteamError("读取 shortcuts.vdf 失败: %s" % e)
        if not raw:
            return {"shortcuts": {}}
        try:
            data = vdf_loads(raw)
        except VdfError as e:
            # Fail closed: overwriting an unparseable file would destroy the
            # user's shortcuts for good.
            raise SteamError(
                "shortcuts.vdf 无法解析，已中止写入以免覆盖原有快捷方式（%s）" % e
            )
        if not isinstance(data.get("shortcuts"), dict):
            data["shortcuts"] = {}
        return data

    def _backup(self, path: str):
        if not os.path.isfile(path):
            return
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target = "%s.epicdeck-backup-%s" % (path, stamp)
        try:
            shutil.copy2(path, target)
        except OSError:
            return
        backups = sorted(
            [p for p in os.listdir(os.path.dirname(path))
             if os.path.basename(p).startswith(os.path.basename(path) + ".epicdeck-backup-")]
        )
        for old in backups[:-MAX_BACKUPS]:
            try:
                os.remove(os.path.join(os.path.dirname(path), old))
            except OSError:
                pass

    def _save_tree(self, path: str, data: dict):
        expected = len(data.get("shortcuts") or {})
        try:
            blob = vdf_dumps(data)
        except SteamError:
            raise
        except Exception as e:
            raise SteamError("生成 shortcuts.vdf 失败: %s" % e)

        # Self-check: our own output must parse back with the same entry count
        # before we let it near the real file.
        try:
            check = vdf_loads(blob)
            got = len(check.get("shortcuts") or {})
        except VdfError as e:
            raise SteamError("生成的 shortcuts.vdf 无法回读，已中止: %s" % e)
        if got != expected:
            raise SteamError(
                "生成的 shortcuts.vdf 条目数不一致 (%d != %d)，已中止"
                % (got, expected)
            )

        self._backup(path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        # Unique name: a shared `.epicdeck.tmp` let two writers truncate each
        # other (and `os.replace` then failed because the file had vanished).
        fd, tmp = tempfile.mkstemp(
            prefix=os.path.basename(path) + ".", suffix=".tmp",
            dir=os.path.dirname(path) or ".",
        )
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(blob)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
            tmp = ""
        finally:
            if tmp:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass

    # -- public API -------------------------------------------------------
    @_serialized
    def backfill_icons(self, launcher_dir: str, icon: str) -> int:
        """Give shortcuts written by older versions an icon if they lack one.

        Steam resolves a shortcut icon by extracting it from the target when the
        `icon` field is empty; our targets are shell scripts, so that lookup is
        both wasted work on the non-Steam page and a missing picture. Writing
        the field once fixes both.
        """
        if not icon or not os.path.isfile(icon):
            return 0
        path = self._shortcuts_path()
        if not path:
            return 0
        target = os.path.realpath(launcher_dir)
        data = self._load_tree(path)
        changed = 0
        for node in (data.get("shortcuts") or {}).values():
            if not isinstance(node, dict):
                continue
            exe = _unquote(node.get("Exe"))
            if not exe or os.path.realpath(os.path.dirname(exe)) != target:
                continue
            if str(node.get("icon") or ""):
                continue
            node["icon"] = icon
            changed += 1
        if changed:
            self._save_tree(path, data)
        return changed

    def grid_dir(self) -> str:
        """Steam's artwork folder for this account: ``userdata/<uid>/config/grid``.

        Steam looks for non-Steam artwork there under the shortcut's appid
        (`<appid>p.jpg` portrait, `<appid>.jpg` capsule, `<appid>_hero.jpg`,
        `<appid>_logo.png`, `<appid>_icon.jpg`). It never downloads artwork for
        a shortcut by itself, which is why entries used to show a grey tile.
        """
        cfg = self._config_dir()
        return os.path.join(cfg, "grid") if cfg else ""

    @_serialized
    def set_icons(self, icons: dict) -> int:
        """Point shortcuts' `icon` field at per-game images, in one write.

        `icons` maps appid -> absolute image path. Writing the field saves
        Steam the (fruitless) attempt to extract an icon from our shell
        scripts and gives each entry its own picture instead of the plugin
        logo they all shared.
        """
        if not icons:
            return 0
        path = self._shortcuts_path()
        if not path:
            return 0
        data = self._load_tree(path)
        changed = 0
        for node in (data.get("shortcuts") or {}).values():
            if not isinstance(node, dict):
                continue
            appid = int(node.get("appid", 0)) & 0xFFFFFFFF
            wanted = icons.get(appid)
            if not wanted:
                continue
            if str(node.get("icon") or "") == wanted:
                continue
            node["icon"] = wanted
            changed += 1
        if changed:
            self._save_tree(path, data)
        return changed

    def list_shortcuts(self):
        path = self._shortcuts_path()
        if not path:
            return []
        try:
            data = self._load_tree(path)
        except SteamError:
            return []
        shortcuts = data.get("shortcuts") or {}
        entries = []
        # Numeric order: plain string sorting would put "10" before "2".
        def _idx(key):
            try:
                return (0, int(str(key)))
            except (TypeError, ValueError):
                return (1, str(key))
        for key in sorted(shortcuts, key=_idx):
            node = shortcuts[key]
            if isinstance(node, dict):
                entries.append(_entry_from_dict(node))
        return entries

    @_serialized
    def add_game(self, app_name: str, exe: str, start_dir: str = "",
                 icon: str = "", launch_options: str = "", tags=None,
                 title: str = ""):
        """Add or update a non-Steam game. Returns the unsigned appid.

        `app_name` is Legendary's opaque id (the wrapper script is named after
        it); `title` is what the library should display. Steam derives a
        shortcut's identity from (exe, AppName), so passing the id as the
        display name would put a 32-character hash in the user's library.
        """
        path = self._shortcuts_path()
        if not path:
            raise SteamError(
                "找不到 Steam 用户数据目录。请先启动过 Steam 游戏模式。"
            )
        display = (title or "").strip() or app_name
        data = self._load_tree(path)
        shortcuts = data.setdefault("shortcuts", {})

        exe_q = _quote(exe)
        start_dir_q = _quote(start_dir or os.path.dirname(exe))
        target_exe = _unquote(exe_q)

        # Match on Exe first: the wrapper path comes from app_name and never
        # changes, while AppName follows the localised title and can be edited
        # by the user later.
        target_key = None
        for key, node in shortcuts.items():
            if isinstance(node, dict) and _unquote(node.get("Exe")) == target_exe:
                target_key = key
                break
        if target_key is None:
            for key, node in shortcuts.items():
                if isinstance(node, dict) and str(node.get("AppName", "")) == display:
                    target_key = key
                    break

        if target_key is None:
            numeric = []
            for key in shortcuts:
                try:
                    numeric.append(int(str(key)))
                except (TypeError, ValueError):
                    continue
            target_key = str(max(numeric) + 1 if numeric else 0)
            shortcuts[target_key] = {}

        entry = shortcuts[target_key]
        if not isinstance(entry, dict):
            entry = {}
            shortcuts[target_key] = entry

        # An existing entry owns its appid: it was fixed when the shortcut was
        # first written, and grid art / compatdata are keyed by it. Recomputing
        # from the current display name would renumber the shortcut whenever the
        # title changed (localised name, failed `list-installed`, user rename)
        # and orphan the old prefix + covers. Only a brand-new entry gets a
        # freshly derived appid.
        appid = make_appid(target_exe, display)
        existing_appid = entry.get("appid")
        if isinstance(existing_appid, int) and existing_appid:
            # Stored as signed int32: 4109903615 reads back as a negative number
            # and would otherwise fail a `> 0` test and renumber the shortcut.
            appid = existing_appid & 0xFFFFFFFF

        tag_map = {}
        for i, tag in enumerate(tags or []):
            tag_map[str(i)] = str(tag)

        # Keep whatever Steam or another plugin already stored, only touch the
        # fields we own.
        entry["appid"] = appid
        # Keep a name the user edited in Steam, but do repair our own fallback:
        # when `list-installed` failed the shortcut was named after the 32-char
        # app_name, and that placeholder must be replaced once the real title is
        # known again.
        stored_name = str(entry.get("AppName") or "")
        if not stored_name or stored_name == app_name:
            entry["AppName"] = display
        entry["Exe"] = exe_q
        entry["StartDir"] = start_dir_q
        # An icon we supply must win over the empty placeholder earlier
        # versions wrote, otherwise Steam keeps trying to extract one from the
        # launcher script on every library render.
        if icon:
            entry["icon"] = icon
        else:
            entry.setdefault("icon", "")
        entry.setdefault("ShortcutPath", "")
        # Only write launch options we actually have. Steam lets the user add
        # their own (`MANGOHUD=1 %command%`, gamemoderun, ...) and clobbering
        # them on every sync silently removes their tweaks.
        if launch_options:
            entry["LaunchOptions"] = launch_options
        else:
            entry.setdefault("LaunchOptions", "")
        entry.setdefault("IsHidden", 0)
        entry.setdefault("AllowDesktopConfig", 1)
        entry.setdefault("AllowOverlay", 1)
        entry.setdefault("OpenVR", 0)
        entry.setdefault("Devkit", 0)
        entry.setdefault("DevkitGameID", "")
        entry.setdefault("DevkitOverrideAppID", 0)
        entry.setdefault("LastPlayTime", 0)
        entry.setdefault("FlatpakAppID", "")
        # Steam writes this itself; without it the entry still shows, but the
        # sort key falls back to AppName and the library order can look odd.
        entry.setdefault("sortas", "")
        if tag_map:
            entry["tags"] = tag_map
        else:
            entry.setdefault("tags", {})

        self._save_tree(path, data)
        return appid

    def find_by_exe(self, exe: str):
        """Look a shortcut up by its executable — for us, the wrapper script.

        The wrapper path is derived from Legendary's app_name and is stable,
        which makes it a better key than AppName (the localised title).
        """
        target = os.path.realpath(_unquote(exe)) if exe else ""
        if not target:
            return None
        for entry in self.list_shortcuts():
            if entry.exe and os.path.realpath(entry.exe) == target:
                return entry
        return None

    @_serialized
    def set_launch_options(self, exe: str, options: str) -> bool:
        """Rewrite only the LaunchOptions of the shortcut pointing at `exe`.

        The wrapper path is derived from Legendary's app_name and never
        changes, which makes it a safer key than AppName (localised, renameable).
        Returns False when the shortcut is gone — the caller only needs to know
        whether the value landed somewhere the user can see it.

        Only this one field is touched: Steam itself, cloud sync or the user may
        own every other key in the node, and `add_game` is not safe to call
        here (it would renumber a missing entry).
        """
        path = self._shortcuts_path()
        target = os.path.realpath(_unquote(exe)) if exe else ""
        if not path or not target:
            return False
        data = self._load_tree(path)
        shortcuts = data.get("shortcuts") or {}
        for node in shortcuts.values():
            if not isinstance(node, dict):
                continue
            if os.path.realpath(_unquote(node.get("Exe"))) != target:
                continue
            if str(node.get("LaunchOptions") or "") == options:
                return True
            node["LaunchOptions"] = options
            self._save_tree(path, data)
            return True
        return False

    @_serialized
    def remove_by_exe(self, exe: str) -> bool:
        target = os.path.realpath(_unquote(exe)) if exe else ""
        if not target:
            return False
        path = self._shortcuts_path()
        if not path:
            return False
        data = self._load_tree(path)
        shortcuts = data.setdefault("shortcuts", {})
        keep = []
        removed = False
        for key in sorted(shortcuts, key=lambda k: int(str(k)) if str(k).isdigit() else 0):
            node = shortcuts[key]
            if isinstance(node, dict) and os.path.realpath(_unquote(node.get("Exe"))) == target:
                removed = True
                continue
            keep.append(node)
        if not removed:
            return False
        data["shortcuts"] = {str(i): node for i, node in enumerate(keep)}
        self._save_tree(path, data)
        return True


def open_steam_protocol(uri: str):
    """Open a steam:// URI using the desktop handler (xdg-open on SteamOS)."""
    try:
        subprocess.Popen(["xdg-open", uri],
                         stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        raise SteamError("找不到 xdg-open。请确认运行在 SteamOS 环境。")


def restart_steam():
    """Restart Steam so library/artwork changes take effect.

    ``steam://restart`` via xdg-open does not work from Game Mode: the plugin
    backend runs under `plugin_loader` without the DBus session that xdg-open
    needs, so the URI silently dies. ``steam -shutdown`` talks to the running
    Steam client directly (it just asks the client to quit); Gamescope then
    relaunches Steam automatically, which is exactly the "restart" we want.
    """
    for cmd in (
        ["steam", "-shutdown"],
        ["steam", "shutdown"],
    ):
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except FileNotFoundError:
            continue
    raise SteamError("找不到 steam 命令，无法重启 Steam。")
