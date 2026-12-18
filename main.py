import sys
import json
from pathlib import Path

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QListWidget, QLabel, QSpinBox, QLineEdit,
    QGroupBox, QMessageBox, QComboBox, QSplitter
)
from PyQt6.QtCore import Qt, pyqtSignal, QObject

if sys.platform == "win32":
    from backends.windows_backend import VirtualInput, InputListener
else:
    from backends.linux_backend import VirtualInput, InputListener

from runner import MacroRunner
from editor import SmartMacroEditor


class BridgeSignals(QObject):
    record_line = pyqtSignal(str)
    hotkey_action = pyqtSignal(str)
    key_capture = pyqtSignal(str, str)
    status_text = pyqtSignal(str)
    playback_done = pyqtSignal()


class MacroStudioApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MacroStudio")
        self.resize(1020, 640)

        self.macros_dir = Path("macros")
        self.macros_dir.mkdir(exist_ok=True)

        self.signals = BridgeSignals()
        self.signals.record_line.connect(self.editor_append_line)
        self.signals.hotkey_action.connect(self.on_hotkey)
        self.signals.status_text.connect(self.update_status)
        self.signals.playback_done.connect(self.on_playback_done)
        self.signals.key_capture.connect(self.on_key_captured)

        try:
            self.vi = VirtualInput()
        except Exception as e:
            QMessageBox.critical(self, "Virtual Device Error", f"uinput failed:\n{e}")
            sys.exit(1)

        self.runner = MacroRunner(
            self.vi,
            on_status=self.signals.status_text.emit,
            on_finished=self.signals.playback_done.emit,
        )
        self.listener = InputListener(
            on_record_line=self.signals.record_line.emit,
            on_hotkey=self.signals.hotkey_action.emit,
            on_key_captured=self.signals.key_capture.emit,
        )

        self.config_path = Path("config.json")
        self.build_ui()
        self.load_config()
        self.refresh_saved_list()
        self.listener.start()
    
    def build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)

        # Left Panel: Saved Macros
        left_box = QGroupBox("Saved Macros")
        left_layout = QVBoxLayout(left_box)

        self.saved_list = QListWidget()
        self.saved_list.itemClicked.connect(self.load_macro_file)
        left_layout.addWidget(self.saved_list)

        self.macro_name_input = QLineEdit()
        self.macro_name_input.setPlaceholderText("Macro name (e.g. AutoWalk_W)")
        left_layout.addWidget(self.macro_name_input)

        file_btns = QHBoxLayout()
        btn_save = QPushButton("💾 Save")
        btn_save.clicked.connect(self.save_macro_file)
        btn_delete = QPushButton("🗑 Delete")
        btn_delete.clicked.connect(self.delete_macro_file)
        file_btns.addWidget(btn_save)
        file_btns.addWidget(btn_delete)
        left_layout.addLayout(file_btns)

        # Center Panel: Smart Script Editor + Toolbar
        center_box = QGroupBox("Macro Code Editor")
        center_layout = QVBoxLayout(center_box)

        toolbar = QHBoxLayout()
        self.quick_key = QComboBox()
        self.quick_key.addItems(["W", "A", "S", "D", "SPACE", "LEFTSHIFT", "LEFTCTRL", "E", "F", "1", "2"])

        btn_hold = QPushButton("+ Hold")
        btn_hold.clicked.connect(lambda: self.editor_append_line(f"HOLD {self.quick_key.currentText()}"))
        btn_rel = QPushButton("+ Release")
        btn_rel.clicked.connect(lambda: self.editor_append_line(f"RELEASE {self.quick_key.currentText()}"))
        btn_wait = QPushButton("+ Wait 500ms")
        btn_wait.clicked.connect(lambda: self.editor_append_line("WAIT 500ms"))
        btn_click = QPushButton("+ Left Click")
        btn_click.clicked.connect(lambda: self.editor_append_line("CLICK LEFT"))
        btn_clear = QPushButton("Clear")
        btn_clear.clicked.connect(lambda: self.editor.clear())

        for w in (QLabel("Insert:"), self.quick_key, btn_hold, btn_rel, btn_wait, btn_click):
            toolbar.addWidget(w)
        toolbar.addStretch()
        toolbar.addWidget(btn_clear)
        center_layout.addLayout(toolbar)

        self.editor = SmartMacroEditor()
        center_layout.addWidget(self.editor)

        # Right Panel: Controls, Loops & Keybinds
        right_box = QGroupBox("Controls & Keybinds")
        right_layout = QVBoxLayout(right_box)

        self.btn_record = QPushButton("⏺ Start Recording")
        self.btn_record.setStyleSheet("padding: 10px; font-weight: bold;")
        self.btn_record.clicked.connect(self.toggle_recording)
        right_layout.addWidget(self.btn_record)

        self.btn_play = QPushButton("▶ Run Macro")
        self.btn_play.setStyleSheet("padding: 10px; font-weight: bold;")
        self.btn_play.clicked.connect(self.toggle_playback)
        right_layout.addWidget(self.btn_play)

        right_layout.addWidget(QLabel("Repeat Loops (0 = Infinite ∞):"))
        self.loop_spin = QSpinBox()
        self.loop_spin.setRange(0, 999999)
        self.loop_spin.setValue(0)
        right_layout.addWidget(self.loop_spin)

        right_layout.addWidget(QLabel("Toggle Run/Stop Keybind:"))
        self.btn_bind_toggle = QPushButton("F8")
        self.btn_bind_toggle.clicked.connect(lambda: self.start_key_capture("TOGGLE"))
        right_layout.addWidget(self.btn_bind_toggle)

        right_layout.addWidget(QLabel("Start/Stop Recording Keybind:"))
        self.btn_bind_record = QPushButton("F9")
        self.btn_bind_record.clicked.connect(lambda: self.start_key_capture("RECORD"))
        right_layout.addWidget(self.btn_bind_record)

        right_layout.addWidget(QLabel("Emergency Stop Keybind:"))
        self.btn_bind_stop = QPushButton("ESC")
        self.btn_bind_stop.clicked.connect(lambda: self.start_key_capture("STOP"))
        right_layout.addWidget(self.btn_bind_stop)

        self.status_label = QLabel("Status: Ready")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(
            "padding: 10px; background: #181818; color: #4EC9B0; border-radius: 5px; font-weight: bold;"
        )
        right_layout.addWidget(self.status_label)
        right_layout.addStretch()

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left_box)
        splitter.addWidget(center_box)
        splitter.addWidget(right_box)
        splitter.setSizes([220, 560, 240])
        root_layout.addWidget(splitter)

    def update_status(self, text: str):
        self.status_label.setText(f"Status: {text}")

    def toggle_recording(self):
        if self.runner.is_playing:
            return
        self.listener.is_recording = not self.listener.is_recording
        if self.listener.is_recording:
            self.listener.last_event_time = None
            self.btn_record.setText("⏹ Stop Recording")
            self.update_status("Recording keyboard & mouse...")
        else:
            self.btn_record.setText("⏺ Start Recording")
            self.update_status("Recording stopped.")

    def toggle_playback(self):
        if self.listener.is_recording:
            self.toggle_recording()
        if self.runner.is_playing:
            self.runner.stop()
        else:
            script = self.editor.toPlainText()
            if not script.strip():
                self.update_status("Editor is empty!")
                return
            self.btn_play.setText("⏹ Stop Macro")
            self.runner.start(script, loops=self.loop_spin.value())

    def on_playback_done(self):
        self.btn_play.setText("▶ Run Macro")


    def refresh_saved_list(self):
        self.saved_list.clear()
        for path in sorted(self.macros_dir.glob("*.json")):
            self.saved_list.addItem(path.stem)

    def delete_macro_file(self):
        item = self.saved_list.currentItem()
        if item:
            (self.macros_dir / f"{item.text()}.json").unlink(missing_ok=True)
            self.refresh_saved_list()
            self.update_status(f"Deleted '{item.text()}'")

    def closeEvent(self, event):
        self.runner.stop()
        self.vi.release_all()
        event.accept()
        
    def editor_append_line(self, line: str):
        self.editor.appendPlainText(line)

    def start_key_capture(self, target: str):
        labels = {"TOGGLE": "Toggle Run/Stop", "RECORD": "Start/Stop Recording", "STOP": "Emergency Stop"}
        btns = {"TOGGLE": self.btn_bind_toggle, "RECORD": self.btn_bind_record, "STOP": self.btn_bind_stop}
        btns[target].setText("Press any key...")
        self.update_status(f"Recording new keybind for {labels[target]}... (Press any key or mouse button)")
        self.listener.capturing_for = target

    def on_key_captured(self, target: str, key_name: str):
        if target == "TOGGLE":
            self.listener.toggle_hotkey = key_name
            self.btn_bind_toggle.setText(key_name)
        elif target == "RECORD":
            self.listener.record_hotkey = key_name
            self.btn_bind_record.setText(key_name)
        elif target == "STOP":
            self.listener.stop_hotkey = key_name
            self.btn_bind_stop.setText(key_name)
        self.save_config()
        self.update_status(f"Bound {target} hotkey to '{key_name}'")

    def on_hotkey(self, action: str):
        if action == "TOGGLE":
            self.toggle_playback()
        elif action == "RECORD":
            self.toggle_recording()
        elif action == "STOP" and self.runner.is_playing:
            self.runner.stop()

    def save_macro_file(self):
        name = self.macro_name_input.text().strip()
        if not name:
            QMessageBox.warning(self, "Name Required", "Type a macro name before saving.")
            return
        payload = {
            "script": self.editor.toPlainText(),
            "loops": self.loop_spin.value(),
            "toggle_hotkey": self.listener.toggle_hotkey,
            "record_hotkey": self.listener.record_hotkey,
            "stop_hotkey": self.listener.stop_hotkey,
        }
        with open(self.macros_dir / f"{name}.json", "w") as f:
            json.dump(payload, f, indent=2)
        self.refresh_saved_list()
        self.update_status(f"Saved '{name}'")

    def load_macro_file(self, item):
        name = item.text()
        path = self.macros_dir / f"{name}.json"
        if path.exists():
            with open(path) as f:
                data = json.load(f)
            self.macro_name_input.setText(name)
            self.editor.setPlainText(data.get("script", ""))
            self.loop_spin.setValue(data.get("loops", 0))
            self.on_key_captured("TOGGLE", data.get("toggle_hotkey", "F8"))
            self.on_key_captured("RECORD", data.get("record_hotkey", "F9"))
            self.on_key_captured("STOP", data.get("stop_hotkey", "ESC"))
            self.update_status(f"Loaded '{name}'")
            
    def save_config(self):
        cfg = {
            "toggle_hotkey": self.listener.toggle_hotkey,
            "record_hotkey": self.listener.record_hotkey,
            "stop_hotkey": self.listener.stop_hotkey,
        }
        with open(self.config_path, "w") as f:
            json.dump(cfg, f, indent=2)

    def load_config(self):
        if self.config_path.exists():
            with open(self.config_path) as f:
                cfg = json.load(f)
            self.on_key_captured("TOGGLE", cfg.get("toggle_hotkey", "F8"))
            self.on_key_captured("RECORD", cfg.get("record_hotkey", "F9"))
            self.on_key_captured("STOP", cfg.get("stop_hotkey", "ESC"))
            self.update_status("Ready")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MacroStudioApp()
    window.show()
    sys.exit(app.exec())
