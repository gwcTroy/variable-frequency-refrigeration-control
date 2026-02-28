import os
import sys

THIS_DIR = os.path.dirname(__file__)
REPO_ROOT = os.path.abspath(os.path.join(THIS_DIR, "..", ".."))
SRC_ROOT = os.path.join(REPO_ROOT, "src")

if SRC_ROOT not in sys.path:
    sys.path.insert(0, SRC_ROOT)

# 放在這之後才 import
from refrigerator_ctrl.io.modbus_handler import ModbusHandler

import time


HELP_TEXT = """
Compressor Functional Test (Modbus)

Commands:
  0            Stop compressor
  1            Start compressor (keep last frequency)
  60~150       Set compressor frequency (Hz)
  s            Show current status
  q            Quit
"""


def main():
    print(HELP_TEXT)

    modbus = ModbusHandler()

    try:
        while True:
            raw = input("> ").strip().lower()

            if not raw:
                continue

            if raw == "q":
                print("Quit.")
                break

            if raw == "s":
                print(f"Freq (actual): {modbus.freq} Hz")
                print(f"Freq (commanded): {modbus.freq_new} Hz")
                print(f"Compressor status: {modbus.status}")
                print(f"Error code: {modbus.error}")
                continue

            try:
                cmd = int(raw)
            except ValueError:
                print("Invalid input. Type 'q' to quit.")
                continue

            if cmd == 0:
                modbus.status = 0
                modbus.f_status = 1
                modbus.freq_new = 0
                print("Compressor stop command sent.")

            elif cmd == 1:
                modbus.status = 1
                modbus.f_status = 1
                print("Compressor start command sent.")

            elif 60 <= cmd <= 150:
                modbus.freq_new = cmd
                print(f"Set target frequency to {cmd} Hz.")

            else:
                print("Invalid command. Valid: 0, 1, 60~150, s, q")

            # small delay to allow modbus thread to process
            time.sleep(0.2)

    finally:
        print("Shutting down Modbus handler...")
        modbus.stop()


if __name__ == "__main__":
    main()
