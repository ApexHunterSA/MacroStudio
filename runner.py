import re
import time
import threading


class MacroRunner:
    def __init__(self, virtual_input, on_status=None, on_finished=None):
        self.vi = virtual_input
        self.on_status = on_status
        self.on_finished = on_finished
        self.is_playing = False
        self._stop_event = threading.Event()

    def start(self, script: str, loops: int = 1):
        """Start running a macro script in a background thread. loops=0 means infinite."""
        if self.is_playing:
            return
        lines = [line.strip() for line in script.splitlines() if line.strip() and not line.strip().startswith("#")]
        if not lines:
            if self.on_status:
                self.on_status("Macro is empty!")
            return

        self.is_playing = True
        self._stop_event.clear()
        threading.Thread(target=self._run_loop, args=(lines, loops), daemon=True).start()

    def stop(self):
        """Signal playback to stop immediately."""
        self._stop_event.set()

    def _run_loop(self, lines: list[str], loops: int):
        iteration = 0
        try:
            while not self._stop_event.is_set():
                iteration += 1
                if self.on_status:
                    target = "∞" if loops == 0 else str(loops)
                    self.on_status(f"Running (Loop {iteration}/{target})")

                for line in lines:
                    if self._stop_event.is_set():
                        break
                    self._execute_line(line)

                if loops != 0 and iteration >= loops:
                    break
        finally:
            self.vi.release_all()
            self.is_playing = False
            if self.on_status:
                self.on_status("Stopped / Ready")
            if self.on_finished:
                self.on_finished()

    def _execute_line(self, line: str):
        parts = line.split()
        cmd = parts[0].upper()

        try:
            # Parse optional (X;Y) suffix on the argument, e.g. LEFT(1190;590) or W(1481;827)
            arg = parts[1] if len(parts) >= 2 else ""
            coords = None
            m = re.match(r"^([A-Za-z0-9_]+)\((-?\d+);(-?\d+)\)$", arg)
            if m:
                arg = m.group(1)
                coords = (int(m.group(2)), int(m.group(3)))

            if coords is not None:
                self.vi.move_abs(coords[0], coords[1])
                time.sleep(0.005)

            if cmd == "HOLD" and arg:
                self.vi.hold_key(arg)
            elif cmd == "RELEASE" and arg:
                self.vi.release_key(arg)
            elif cmd == "TAP" and arg:
                self.vi.tap_key(arg)
            elif cmd == "MOUSE_DOWN" and arg:
                self.vi.mouse_down(arg)
            elif cmd == "MOUSE_UP" and arg:
                self.vi.mouse_up(arg)
            elif cmd == "CLICK" and arg:
                self.vi.mouse_click(arg)
            elif cmd == "MOVE" and len(parts) >= 3:
                self.vi.mouse_move(int(parts[1]), int(parts[2]))
            elif cmd == "WAIT" and len(parts) >= 2:
                val = parts[1].lower()
                sec = float(val[:-2]) / 1000.0 if val.endswith("ms") else float(val.rstrip("s"))
                end_time = time.monotonic() + sec
                while time.monotonic() < end_time and not self._stop_event.is_set():
                    time.sleep(min(0.01, end_time - time.monotonic()))
        except Exception as e:
            if self.on_status:
                self.on_status(f"Error on '{line}': {e}")

if __name__ == "__main__":
    import sys
    if sys.platform == "win32":
        from backends.windows_backend import VirtualInput
    else:
        from backends.linux_backend import VirtualInput
        
    print("Testing MacroRunner! Click into an empty text line...")
    vi = VirtualInput()
    runner = MacroRunner(vi, on_status=lambda s: print(f"  [STATUS] {s}"))
    time.sleep(2)

    test_script = """
    # Hold W for 1 second, then tap SPACE
    HOLD W
    WAIT 1000ms
    RELEASE W
    TAP SPACE
    """
    runner.start(test_script, loops=1)
    while runner.is_playing:
        time.sleep(0.1)
