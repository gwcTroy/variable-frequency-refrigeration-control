import threading
from enum import IntEnum
from typing import Optional


class Command(IntEnum):
    FAN_OFF = 0
    FAN_ON = 1
    DEFROST = 2
    SHUTDOWN = 99


class InputCommand:

    def __init__(self):
        self._lock = threading.Lock()
        self._running = True

        self.command: int = Command.FAN_ON
        self.command_old: int = Command.FAN_ON

        self.mode_changed = False
        self.defrost_triggered = False
        self.shutdown_requested = False

        self._thread = threading.Thread(target=self._wait_input, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False

    def _wait_input(self) -> None:
        while self._running:
            try:
                raw = input().strip()
                cmd = int(raw)
            except ValueError:
                self._print_help()
                continue

            with self._lock:
                if cmd in (Command.FAN_OFF, Command.FAN_ON):
                    if cmd != self.command_old:
                        print(f"Set fan control mode to: {cmd}")
                        self.command = cmd
                        self.command_old = cmd
                        self.mode_changed = True

                elif cmd == Command.DEFROST:
                    self.defrost_triggered = True
                    print("Defrost will start immediately")

                elif cmd == Command.SHUTDOWN:
                    self.shutdown_requested = True
                    self._running = False

                else:
                    self._print_help()

    def consume_events(self):
        with self._lock:
            events = {
                "mode_changed": self.mode_changed,
                "command": self.command,
                "defrost": self.defrost_triggered,
                "shutdown": self.shutdown_requested,
            }

            self.mode_changed = False
            self.defrost_triggered = False

        return events

    @staticmethod
    def _print_help():
        print(
            "Invalid input. Commands:\n"
            "0: turn off fan control\n"
            "1: turn on fan control\n"
            "2: manually defrost\n"
            "99: shutdown"
        )
