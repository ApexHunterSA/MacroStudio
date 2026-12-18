#!/usr/bin/env bash
set -e

echo "=== MacroStudio Universal Linux Setup ==="

if command -v dnf &> /dev/null; then
    echo "[+] Detected Fedora/Nobara/RHEL (dnf)..."
    sudo dnf install -y python3-pyqt6 python3-evdev python3-uinput kdotool || sudo dnf install -y python3-pyqt6 python3-evdev python3-pip
elif command -v apt &> /dev/null; then
    echo "[+] Detected Ubuntu/Debian/Mint (apt)..."
    sudo apt update
    sudo apt install -y python3-pyqt6 python3-evdev python3-pip xdotool
    pip3 install --user python-uinput || pip3 install --break-system-packages python-uinput
elif command -v pacman &> /dev/null; then
    echo "[+] Detected Arch/SteamOS/EndeavourOS (pacman)..."
    sudo pacman -Sy --needed --noconfirm python-pyqt6 python-evdev python-pip xdotool
    pip install --user python-uinput || pip install --break-system-packages python-uinput
elif command -v zypper &> /dev/null; then
    echo "[+] Detected openSUSE (zypper)..."
    sudo zypper install -y python3-qt6 python3-evdev python3-pip xdotool
    pip3 install --user python-uinput
else
    echo "[!] Unknown package manager. Please install PyQt6, evdev, and python-uinput manually."
fi

echo "[+] Loading uinput kernel module..."
sudo modprobe uinput
echo "uinput" | sudo tee /etc/modules-load.d/uinput.conf > /dev/null

echo "[+] Configuring /dev/uinput and input device permissions..."
echo 'KERNEL=="uinput", MODE="0660", GROUP="input", OPTIONS+="static_node=uinput"' | sudo tee /etc/udev/rules.d/99-uinput.rules > /dev/null
echo 'SUBSYSTEM=="input", KERNEL=="event*", MODE="0660", GROUP="input"' | sudo tee /etc/udev/rules.d/99-input-events.rules > /dev/null

sudo udevadm control --reload-rules && sudo udevadm trigger
sudo usermod -aG input "$USER"

echo ""
echo "=== Setup Complete! ==="
echo "IMPORTANT: Log out and log back in (or reboot) once so your 'input' group permissions take effect."
echo "Then run: python3 main.py"