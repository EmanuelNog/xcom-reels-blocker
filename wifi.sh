#!/bin/bash
# One-shot wireless adb setup for the A55 (no USB cable).
# Usage: ./wifi.sh <pair-ip:pair-port> <6-digit-code>
#   e.g. ./wifi.sh 192.168.1.50:37123 123456
# After pairing, the device is connected and the Firefox debug socket is forwarded.
set -e

PAIR="${1:?usage: wifi.sh <ip:pair-port> <code>}"
CODE="${2:?usage: wifi.sh <ip:pair-port> <code>}"

echo "== pairing =="
adb pair "$PAIR" "$CODE"

# adb connect: the device's main port is shown in Wireless debugging settings;
# fall back to 5555 (classic tcpip port) if unset
CONNECT_IP="${PAIR%%:*}"
CONNECT_PORT="${3:-5555}"
echo "== connecting =="
adb connect "$CONNECT_IP:$CONNECT_PORT"
adb wait-for-device
adb devices -l

echo "== forwarding Firefox debugger socket =="
adb forward tcp:9222 localabstract:org.mozilla.fenix/firefox-debugger-socket
adb forward --list
echo "== done: you can unplug any USB cable =="
