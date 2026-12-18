import re
import time
import shutil
import subprocess
import threading
from selectors import DefaultSelector, EVENT_READ

import evdev
from evdev import ecodes
import uinput
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QCursor

KEY_MAP = {
    name.replace("KEY_", ""): getattr(uinput, name)
    for name in dir(uinput) if name.startswith("KEY_")
}
MOUSE_MAP = {
    "LEFT": uinput.BTN_LEFT,
    "RIGHT": uinput.BTN_RIGHT,
    "MIDDLE": uinput.BTN_MIDDLE,
}

def get_cursor_pos() -> tuple[int, int] | None:
    """Universal multi-distro cursor reader (KDE Wayland, Hyprland, X11, Qt)."""
    if shutil.which("kdotool"):
        try:
            out = subprocess.check_output(["kdotool", "getmouselocation"], text=True, timeout=0.15)
            m = re.search(r"x:(-?\d+)\s+y:(-?\d+)", out)
            if m:
                return int(m.group(1)), int(m.group(2))
        except Exception:
            pass
    if shutil.which("hyprctl"):
        try:
            out = subprocess.check_output(["hyprctl", "cursorpos"], text=True, timeout=0.15)
            x, y = out.strip().split(",")
            return int(x.strip()), int(y.strip())
        except Exception:
            pass
    if shutil.which("xdotool"):
        try:
            out = subprocess.check_output(["xdotool", "getmouselocation"], text=True, timeout=0.15)
            m = re.search(r"x:(-?\d+)\s+y:(-?\d+)", out)
            if m:
                return int(m.group(1)), int(m.group(2))
        except Exception:
            pass
    pos = QCursor.pos()
    if pos.x() != 0 or pos.y() != 0:
        return pos.x(), pos.y()
    return None

def get_virtual_desktop_bounds() -> tuple[int, int, int, int]:
    screens = QApplication.screens()
    if not screens:
        return 0, 0, 1920, 1080
    min_x = min(s.geometry().left() for s in screens)
    min_y = min(s.geometry().top() for s in screens)
    max_x = max(s.geometry().right() + 1 for s in screens)
    max_y = max(s.geometry().bottom() + 1 for s in screens)
    return min_x, min_y, max_x - min_x, max_y - min_y

def resolve_code_name(code: int) -> str | None:
    if code == ecodes.BTN_LEFT:
        return "LEFT"
    if code == ecodes.BTN_RIGHT:
        return "RIGHT"
    if code == ecodes.BTN_MIDDLE:
        return "MIDDLE"

    raw = ecodes.KEY.get(code)
    if isinstance(raw, list):
        raw = raw[0]
    if isinstance(raw, str) and raw.startswith("KEY_"):
        return raw.replace("KEY_", "")
    return None

class VirtualInput:
    def __init__(self):
        all_events = (
            list(KEY_MAP.values())
            + list(MOUSE_MAP.values())
            + [
                uinput.REL_X,
                uinput.REL_Y,
                uinput.ABS_X + (0, 32767, 0, 0),
                uinput.ABS_Y + (0, 32767, 0, 0),
            ]
        )
        self.device = uinput.Device(all_events, name="MacroStudio-Virtual-Device")
        self.held_keys = set()
        self.held_buttons = set()

    def hold_key(self, key_name: str):
        code = KEY_MAP.get(key_name.upper())
        if code:
            self.device.emit(code, 1)
            self.held_keys.add(code)

    def release_key(self, key_name: str):
        code = KEY_MAP.get(key_name.upper())
        if code:
            self.device.emit(code, 0)
            self.held_keys.discard(code)

    def tap_key(self, key_name: str):
        code = KEY_MAP.get(key_name.upper())
        if code:
            self.device.emit_click(code)

    def mouse_down(self, button: str):
        code = MOUSE_MAP.get(button.upper())
        if code:
            self.device.emit(code, 1)
            self.held_buttons.add(code)

    def mouse_up(self, button: str):
        code = MOUSE_MAP.get(button.upper())
        if code:
            self.device.emit(code, 0)
            self.held_buttons.discard(code)

    def mouse_click(self, button: str):
        code = MOUSE_MAP.get(button.upper())
        if code:
            self.device.emit_click(code)

    def mouse_move(self, dx: int, dy: int):
        self.device.emit(uinput.REL_X, dx, syn=False)
        self.device.emit(uinput.REL_Y, dy)

    def move_abs(self, x: int, y: int):
        min_x, min_y, total_w, total_h = get_virtual_desktop_bounds()
        norm_x = max(0, min(32767, int(((x - min_x) / max(1, total_w)) * 32767)))
        norm_y = max(0, min(32767, int(((y - min_y) / max(1, total_h)) * 32767)))
        self.device.emit(uinput.ABS_X, norm_x, syn=False)
        self.device.emit(uinput.ABS_Y, norm_y)

    def release_all(self):
        for code in list(self.held_keys):
            self.device.emit(code, 0)
        self.held_keys.clear()
        for code in list(self.held_buttons):
            self.device.emit(code, 0)
        self.held_buttons.clear()

class InputListener:
    def __init__(self, on_record_line=None, on_hotkey=None, on_key_captured=None):
        self.on_record_line = on_record_line
        self.on_hotkey = on_hotkey
        self.on_key_captured = on_key_captured
        self.is_recording = False
        self.capturing_for = None
        self.last_event_time = None
        self.toggle_hotkey = "F8"
        self.stop_hotkey = "ESC"
        self.record_hotkey = "F9"
        self._running = False

    def start(self):
        if self._running:
            return
        self._running = True
        threading.Thread(target=self._listen_loop, daemon=True).start()

    def _refresh_devices(self, selector: DefaultSelector, tracked: dict):
        current_paths = set(evdev.list_devices())
        for path in list(tracked.keys()):
            if path not in current_paths:
                dev = tracked.pop(path)
                try:
                    selector.unregister(dev)
                    dev.close()
                except Exception:
                    pass
        for path in current_paths:
            if path in tracked:
                continue
            try:
                dev = evdev.InputDevice(path)
                if dev.name == "MacroStudio-Virtual-Device":
                    dev.close()
                    continue
                if ecodes.EV_KEY in dev.capabilities():
                    selector.register(dev, EVENT_READ)
                    tracked[path] = dev
            except OSError:
                pass

    def _listen_loop(self):
        selector = DefaultSelector()
        tracked = {}
        last_scan = 0.0
        while self._running:
            now = time.monotonic()
            if now - last_scan > 2.0:
                self._refresh_devices(selector, tracked)
                last_scan = now
            for key, _ in selector.select(timeout=0.5):
                try:
                    for event in key.fileobj.read():
                        self._handle_event(event)
                except OSError:
                    pass

    def _handle_event(self, event):
        if event.type != ecodes.EV_KEY or event.value == 2:
            return
        name = resolve_code_name(event.code)
        if not name:
            return

        if self.capturing_for:
            if event.value == 1:
                target = self.capturing_for
                self.capturing_for = None
                if self.on_key_captured:
                    self.on_key_captured(target, name)
            return

        hotkeys = {
            self.toggle_hotkey.upper(): "TOGGLE",
            self.stop_hotkey.upper(): "STOP",
            self.record_hotkey.upper(): "RECORD",
        }
        if name in hotkeys:
            if event.value == 1 and self.on_hotkey:
                self.on_hotkey(hotkeys[name])
            return

        if self.is_recording and self.on_record_line:
            now = time.monotonic()
            if self.last_event_time is not None:
                delta_ms = int((now - self.last_event_time) * 1000)
                if delta_ms > 15:
                    self.on_record_line(f"WAIT {delta_ms}ms")
            self.last_event_time = now

            cmd = ("MOUSE_DOWN" if event.value == 1 else "MOUSE_UP") if name in ("LEFT", "RIGHT", "MIDDLE") else ("HOLD" if event.value == 1 else "RELEASE")
            pos = get_cursor_pos() if event.value == 1 else None
            suffix = f"({pos[0]};{pos[1]})" if pos else ""
            self.on_record_line(f"{cmd} {name}{suffix}")