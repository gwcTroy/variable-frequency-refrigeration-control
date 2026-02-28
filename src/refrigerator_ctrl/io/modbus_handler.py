import time
import minimalmodbus
import threading


class ModbusHandler:
    def __init__(self):

        # RS485-Modbus settings
        self.serial_port = '/dev/ttyUSB0'
        self.baudrate = 9600
        self.address485 = 1
        self.delay_time_485 = 0.2

        # register addresses
        self.status_write_addr = 0x2800
        self.status_read_addr = 0x2101
        self.freq_write_addr = 0x2801
        self.freq_read_addr = 0x2103
        self.freq_comm_addr = 0x2102
        self.error_addr = 0x2100

        # runtime state
        self.freq = 0
        self.status = 0
        self.error = 0
        self.freq_comm = 0
        self.freq_new = 0
        self.f_status = 0
        self.status_read = 0

        # thread control
        self._running = True

        # create instrument once
        self.instrument = minimalmodbus.Instrument(
            port=self.serial_port,
            slaveaddress=self.address485,
            mode='rtu'
        )

        self.instrument.serial.baudrate = self.baudrate
        self.instrument.serial.bytesize = 8
        self.instrument.serial.stopbits = 1
        self.instrument.serial.timeout = self.delay_time_485

        # start thread
        self.runThread = threading.Thread(target=self.run, daemon=True)
        self.runThread.start()

    # ===============================
    # Main loop
    # ===============================
    def run(self):
        timer = time.time()

        while self._running:

            # write frequency if changed
            if self.freq_comm != self.freq_new:
                self.write_frequency(int(self.freq_new))
                self.read_freq_comm()

            # write compressor status if flagged
            if self.f_status:
                self.write_compressor(int(self.status))
                self.f_status = 0

            # periodic status read
            if (time.time() - timer) > 3:
                timer = time.time()
                self.read_frequency()
                self.read_error()
                self.read_status()

            time.sleep(0.05)  # prevent CPU spinning

    # ===============================
    # Public stop method
    # ===============================
    def stop(self):
        self._running = False
        time.sleep(0.1)
        try:
            self.instrument.serial.close()
        except Exception:
            pass

    # ===============================
    # Read methods
    # ===============================
    def read_frequency(self):
        value = self._transmit(self.freq_read_addr, 0, 3)
        if value is not None:
            self.freq = int(value / 100)
        return self.freq

    def read_error(self):
        value = self._transmit(self.error_addr, 0, 3)
        if value is not None:
            self.error = value
        return self.error

    def read_freq_comm(self):
        value = self._transmit(self.freq_comm_addr, 0, 3)
        if value is not None:
            self.freq_comm = int(value / 100)
        return self.freq_comm

    def read_status(self):
        value = self._transmit(self.status_read_addr, 0, 3)
        if value is not None:
            self.status_read = value
        return self.status_read

    # ===============================
    # Write methods
    # ===============================
    def write_frequency(self, hz):
        self._transmit(self.freq_write_addr, int(hz * 100), 6)

    def write_compressor(self, state):
        if state == 0:
            self._transmit(self.status_write_addr, 0x0000, 6)
            print("stop compressor")
            self.freq_new = 0
        elif state == 1:
            self._transmit(self.status_write_addr, 0x0001, 6)
            print("start compressor")

    # ===============================
    # Low-level transmit
    # ===============================
    def _transmit(self, regaddr, value, func):
        try:
            if func == 6:  # write
                return self.instrument.write_register(
                    registeraddress=regaddr,
                    value=value,
                    functioncode=func
                )
            elif func == 3:  # read
                return self.instrument.read_register(
                    regaddr,
                    0,
                    func
                )
        except Exception as e:
            print("Modbus communication error:", e)
            return None
