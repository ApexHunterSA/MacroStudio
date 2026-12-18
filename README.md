# MacroStudio

A cross-platform keyboard and mouse macro recorder, smart script editor, and automation runner built with Python and PyQt6. Works natively on **Windows** and **Linux (Wayland & X11)**.

## Features
- **True Key-Hold Support**: Emulates hardware key-down and key-up states (`HOLD W` / `RELEASE W`) rather than rapid-tapping.
- **Multi-Monitor `(X;Y)` Coordinate Snapping**: Records exact cursor coordinates on clicks/key presses (`CLICK LEFT(1920;540)`) and jumps directly to them across multiple monitors during playback. Commands without coordinates leave the cursor untouched.
- **Smart Code Editor**: Syntax highlighting and context-aware next-word prediction with `Tab`-to-accept autocomplete.
- **Global Hotkeys**: Customizable click-to-bind hotkeys for Toggle Run/Stop (`F8`), Record (`F9`), and Emergency Stop (`ESC`) that persist across restarts.
- **Saved Macro Profiles & Loops**: Save, load, and loop macros a set number of times or infinitely (`0`).

## Installation

### Linux (Fedora, Nobara, Ubuntu, Debian, Arch, openSUSE)
1. Clone this repository and run the setup script:
   ```bash
   git clone https://github.com
   cd MacroStudio
   chmod +x setup_linux.sh
   ./setup_linux.sh
   ```
2. **Log out and log back in** (or reboot) once so your user's `input` group permissions apply.
3. Launch the app:
   ```bash
   python3 main.py
   ```

### Windows (10 / 11)
1. Install Python 3.10+ from [python.org](https://python.org "Python downloads").
2. Clone or download this repository, open a terminal inside the folder, and install dependencies:
   ```cmd
   pip install -r requirements.txt
   ```
3. Launch the app:
   ```cmd
   python main.py
   ```

## Macro Script Syntax
```text
HOLD W
WAIT 1000ms
RELEASE W
CLICK LEFT(960;540)
TAP SPACE
```