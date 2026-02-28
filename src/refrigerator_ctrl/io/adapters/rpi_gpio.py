from __future__ import annotations
from dataclasses import dataclass
from typing import Optional, Callable

try:
    import RPi.GPIO as GPIO

except Exception:  # allow import on non-RPi env
    GPIO = None


@dataclass
class DoorPins:
    left: int = 19
    right: int = 21


@dataclass
class OutputPins:
    eev: int = 7
    valve: int = 11
    fan: int = 13
    heater: int = 15


class RpiGpioAdapter:

    def __init__(
        self,
        door_pins: DoorPins = DoorPins(),
        out_pins: OutputPins = OutputPins(),
        board_mode: int = None,
        on_door_change: Optional[Callable[[], None]] = None,
    ):
        self.door_pins = door_pins
        self.out_pins = out_pins
        self.on_door_change = on_door_change
        self.defrost_active = False
        self._started = False

        # default to BOARD numbering
        self.board_mode = board_mode  # allow override

    def start(self) -> None:
        if GPIO is None:
            raise RuntimeError(
                "RPi.GPIO is not available (not running on Raspberry Pi?)")
        if self._started:
            return

        GPIO.setwarnings(False)
        GPIO.cleanup()
        GPIO.setmode(
            GPIO.BOARD if self.board_mode is None else self.board_mode)

        # outputs
        GPIO.setup(self.out_pins.eev, GPIO.OUT)
        GPIO.setup(self.out_pins.valve, GPIO.OUT)
        GPIO.setup(self.out_pins.heater, GPIO.OUT)
        GPIO.setup(self.out_pins.fan, GPIO.OUT)

        # inputs
        GPIO.setup(self.door_pins.left, GPIO.IN)
        GPIO.setup(self.door_pins.right, GPIO.IN)

        # default states
        GPIO.output(self.out_pins.eev, False)
        GPIO.output(self.out_pins.valve, False)
        GPIO.output(self.out_pins.heater, False)
        GPIO.output(self.out_pins.fan, False)

        GPIO.add_event_detect(self.door_pins.left, GPIO.BOTH,
                              callback=self._door_cb, bouncetime=200)
        GPIO.add_event_detect(self.door_pins.right, GPIO.BOTH,
                              callback=self._door_cb, bouncetime=200)

        self._started = True

    def stop(self) -> None:
        if GPIO is None:
            return
        if not self._started:
            return
        GPIO.cleanup()
        self._started = False

    def _door_cb(self, _chn: int) -> None:
        if self.on_door_change:
            try:
                self.on_door_change()
            except Exception:
                pass

    def read_doors(self) -> tuple[bool, bool]:
        """Return (left_closed, right_closed) as booleans."""
        if GPIO is None or not self._started:
            raise RuntimeError("GPIO not started")
        left_closed = bool(GPIO.input(self.door_pins.left))
        right_closed = bool(GPIO.input(self.door_pins.right))
        return left_closed, right_closed

    def set_defrost_active(self, active: bool) -> None:
        self.defrost_active = active

    def set_fan(self, on: bool) -> None:
        if GPIO is None or not self._started:
            raise RuntimeError("GPIO not started")
        GPIO.output(self.out_pins.fan, bool(on))

    def set_heater(self, on: bool) -> None:
        if GPIO is None or not self._started:
            raise RuntimeError("GPIO not started")
        GPIO.output(self.out_pins.heater, bool(on))

    def set_valve(self, on: bool) -> None:
        if GPIO is None or not self._started:
            raise RuntimeError("GPIO not started")
        GPIO.output(self.out_pins.valve, bool(on))

    def set_eev(self, on: bool) -> None:
        if GPIO is None or not self._started:
            raise RuntimeError("GPIO not started")
        GPIO.output(self.out_pins.eev, bool(on))
