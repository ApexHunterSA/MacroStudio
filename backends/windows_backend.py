import time
import ctypes
from pynput import keyboard, mouse
from pynput.keyboard import Key, KeyCode
from pynput.mouse import Button

SPECIAL_KEYS = {
    "SPACE": Key.space, "ENTER": Key.enter, "ESC": Key.esc, "TAB": Key.tab,
    "BACKSPACE": Key.backspace, "DELETE": Key.delete, "INSERT": Key.insert,
    "LEFTSHIFT": Key.shift_l, "RIGHTSHIFT": Key.shift_r, "SHIFT": Key.shift,
    "LEFTCTRL": Key.ctrl_l, "RIGHTCTRL": Key.ctrl_r, "CTRL": Key.ctrl,
    "LEFTALT": Key.alt_l, "RIGHTALT": Key.alt_r, "ALT": Key.alt,
    "UP": Key.up, "DOWN": Key.down, "LEFT": Key.left, "RIGHT": Key.right,
    "CAPSLOCK": Key.caps_lock, "HOME": Key.home, "END": Key.end,
    "PAGEUP": Key.page_up, "PAGEDOWN": Key.page_down,
    **{f"F{i}": getattr(Key, f"f{i}") for i in range(1, 13)},
}

REVERSE_SPECIAL = {v: k for k, v in SPECIAL_KEYS.items()}

MOUSE_BUTTONS = {
    "LEFT": Button.left,
    "RIGHT": Button.right,
    "MIDDLE": Button.middle,
}
REVERSE_MOUSE = {v: k for k, v in MOUSE_BUTTONS.items()}

def _to_pynput_key(name: str):
    upper = name.upper()
    if upper in SPECIAL_KEYS:
        return SPECIAL_KEYS[upper]
    if len(upper) == 1:
        return KeyCode.from_char(upper.lower())
    return None

def _from_pynput_key(key) -> str | None:
    if key in REVERSE_SPECIAL:
        return REVERSE_SPECIAL[key]
    if isinstance(key, KeyCode) and key.char:
        return key.char.upper()
    return None

class VirtualInput:
    def __init__(self):
        self.kb = keyboard.Controller()
        self.ms = mouse.Controller()
        self.held_keys = set()
        self.held_buttons = set()

    def hold_key(self, key_name: str):
        k = _to_pynput_key(key_name)
        if k:
            self.kb.press(k)
            self.held_keys.add(k)

    def release_key(self, key_name: str):
        k = _to_pynput_key(key_name)
        if k:
            self.kb.release(k)
            self.held_keys.discard(k)

    def tap_key(self, key_name: str):
        k = _to_pynput_key(key_name)
        if k:
            self.kb.press(k)
            self.kb.release(k)

    def mouse_down(self, button: str):
        b = MOUSE_BUTTONS.get(button.upper())
        if b:
            self.ms.press(b)
            self.held_buttons.add(b)

    def mouse_up(self, button: str):
        b = MOUSE_BUTTONS.get(button.upper())
        if b:
            self.ms.release(b)
            self.held_buttons.discard(b)

    def mouse_click(self, button: str):
        b = MOUSE_BUTTONS.get(button.upper())
        if b:
            self.ms.click(b)

    def mouse_move(self, dx: int, dy: int):
        self.ms.move(dx, dy)

    def move_abs(self, x: int, y: int):
        """Jump cursor directly to multi-monitor pixel (x, y) via Win32 SetCursorPos."""
        ctypes.windll.user32.SetCursorPos(int(x), int(y))

    def release_all(self):
        for k in list(self.held_keys):
            try:
                self.kb.release(k)
            except Exception:
                pass
        self.held_keys.clear()
        for b in list(self.held_buttons):
            try:
                self.ms.release(b)
            except Exception:
                pass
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
        self._pressed_keys = set()

    def start(self):
        if self._running:
            return
        self._running = True
        self._kb_listener = keyboard.Listener(on_press=self._on_key_press, on_release=self._on_key_release)
        self._ms_listener = mouse.Listener(on_click=self._on_mouse_click)
        self._kb_listener.start()
        self._ms_listener.start()

    def _dispatch_event(self, name: str, is_down: bool, is_mouse: bool = False, pos=None):
        if not name:
            return

        if self.capturing_for:
            if is_down:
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
            if is_down and self.on_hotkey:
                self.on_hotkey(hotkeys[name])
            return

        if self.is_recording and self.on_record_line:
            now = time.monotonic()
            if self.last_event_time is not None:
                delta_ms = int((now - self.last_event_time) * 1000)
                if delta_ms > 15:
                    self.on_record_line(f"WAIT {delta_ms}ms")
            self.last_event_time = now

            cmd = ("MOUSE_DOWN" if is_down else "MOUSE_UP") if is_mouse else ("HOLD" if is_down else "RELEASE")
            suffix = f"({pos[0]};{pos[1]})" if (is_down and pos) else ""
            self.on_record_line(f"{cmd} {name}{suffix}")

    def _on_key_press(self, key):
        name = _from_pynput_key(key)
        if not name or name in self._pressed_keys:
            return
        self._pressed_keys.add(name)
        pos = mouse.Controller().position
        self._dispatch_event(name, is_down=True, is_mouse=False, pos=(int(pos[0]), int(pos[1])))

    def _on_key_release(self, key):
        name = _from_pynput_key(key)
        if not name:
            return
        self._pressed_keys.discard(name)
        self._dispatch_event(name, is_down=False, is_mouse=False)

    def _on_mouse_click(self, x, y, button, pressed):
        name = REVERSE_MOUSE.get(button)
        if name:
            self._dispatch_event(name, is_down=pressed, is_mouse=True, pos=(int(x), int(y)))