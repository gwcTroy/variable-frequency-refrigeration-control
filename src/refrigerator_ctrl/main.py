import argparse
import time
import sys
import os
import threading as thr
from src.refrigerator_ctrl.control import compressor_performance_model as hl
from utils import csv_logger as logger
from io import modbus_handler
from io.adapters import rpi_gpio as rpi
from io.adapters import cli_command as cli
from io.adapters.mongo_telemetry_hpc import MongoTelemetryHpcReader


"""
Defrost State Machine (Time-Based Sequence)

All timestamps are relative to t = 0 (defrost start).

-----------------------------------------------------------------------
Time (s)     Valve   Compressor   Fan   Heater    Description
-----------------------------------------------------------------------
t = 0        ON      OFF          OFF   OFF       Start defrost cycle
                                                      - Stop compressor
                                                      - Close fan
                                                      - Keep valve open

t = 60       OFF     OFF          OFF   OFF       Close valve

t = 70       OFF     OFF          OFF   ON        Turn on defrost heater

Condition:
RAG > 5°C for 10 seconds
             OFF     OFF          OFF   OFF       Turn off heater early
                                                  (temperature-based stop)

t = 1260     OFF     OFF          ON    OFF       Restart fan

t = 1380     ON      OFF          ON    OFF       Open valve and EEV

t = 1420     ON      ON           ON    OFF       Restart compressor
                                                      → Exit defrost mode
-----------------------------------------------------------------------
"""

"""
Temperature-Recovery Restart Sequence

Triggered when cabinet temperature reaches shutdown threshold
and the system needs to restart cooling.

All timestamps are relative to t = 0 (restart trigger).

-----------------------------------------------------------------------
Time (s)     Valve   Compressor   Fan     Description
-----------------------------------------------------------------------
t = 0        ON      OFF          ON      Pre-cooling stage
                                              - Open valve
                                              - Keep compressor OFF
                                              - Fan running

t = 60       OFF     OFF          ON      Valve closed (stabilization)

t = 180      ON      OFF          ON      Re-open valve before compressor start

t = 220      ON      ON           ON      Start compressor
                                              → Enter normal operation
-----------------------------------------------------------------------
"""


class HPCcontrol(thr.Thread):
    """
    Heat-load Prediction Control (HPC) Thread

    This class implements the main refrigeration control logic including:

    - System startup and protection sequence
    - Heat-load prediction control (variable frequency control)
    - Temperature boundary control
    - Time-based defrost state machine
    - Restart sequence after temperature shutdown

    Architecture:
        Telemetry  →  Control Algorithm  →  Modbus / GPIO Actuation
    """

    # ------------------------------------------------------------------
    # Initialization
    # ------------------------------------------------------------------

    def __init__(self, modbus, cli_command, gpio, recover=0):
        thr.Thread.__init__(self)

        # ------------------------------------------------------------------
        # External Interfaces
        # ------------------------------------------------------------------
        self.mh = modbus
        self.cli = cli_command
        self.gpio = gpio
        self.telemetry = MongoTelemetryHpcReader()

        # ------------------------------------------------------------------
        # Control Timing Parameters
        # ------------------------------------------------------------------
        # Interval (seconds) for executing heat-load prediction control
        self.HPC_interval = 180      # Heat-load prediction interval (seconds)
        self.sys_interval = 5        # Main control loop interval (seconds)

        # ------------------------------------------------------------------
        # Compressor Characteristics
        # ------------------------------------------------------------------
        self.capacity = 961          # Maximum cooling capacity (W)

        # ------------------------------------------------------------------
        # Temperature Control Thresholds (°C)
        # ------------------------------------------------------------------
        self.targetTemp = -20        # Low-load target temperature
        self.controlTemp = -18       # Activate HPC control threshold
        self.upperTemp = -16         # Force full-load threshold

        self.qPrev = 0               # Residual heat load from previous cycle

        # ------------------------------------------------------------------
        # Defrost Parameters
        # ------------------------------------------------------------------
        self.defrost_int = 14400     # Defrost interval (seconds)

        self.defrost_t1 = 30         # Close valve delay
        self.defrost_t2 = 40         # Heater start delay
        self.defrost_heater = 5      # Heater cutoff temperature threshold (°C)
        self.defrost_t3 = 1260       # Fan restart timing
        self.defrost_t4 = 1380       # Compressor restart timing

        self.heater_start = 0        # Heater activation timestamp
        self.heater_end = 0          # Heater deactivation timestamp

        # ------------------------------------------------------------------
        # Runtime State Variables
        # ------------------------------------------------------------------
        self._status = 0             # 0=Startup, 1=Protection, 2=Run, 3=Defrost
        self._load = 0               # 0=Low-load, 1=HPC, 2=Full-load

        self._RAG = 0                # Return air temperature
        self._DAG = 0                # Discharge air temperature
        self.prev_RAG = 0             # Return air temperature from previous cycle
        self.Tenv = 0                # Environment temperature
        self.RAG_avg30 = 0
        self.DAG_min10 = 0

        self.leftDoor = 0.0
        self.rightDoor = 0.0
        self.avgDoor = 0.0

        # ------------------------------------------------------------------
        # Internal Timers
        # ------------------------------------------------------------------
        self.timer = time.time()
        self.temp_timer = time.time()
        self.alive = 0

        self.defrost_start = 0
        self.defrost_recover = recover if recover else 0

        # ------------------------------------------------------------------
        # Logging Paths
        # ------------------------------------------------------------------
        self.heatload_log = "output/heatload_log.csv"
        self.bound_log = "output/bound_log.csv"
        self.variables = "output/variables_log.csv"
        self.heater_time = "output/heater_time.csv"

        # ------------------------------------------------------------------
        # State Flags and Control Mode
        # ------------------------------------------------------------------
        self.f_defrost = 0          # 除霜狀態
        self.f_valve = 0
        self.f_heater = 0
        self.f_heaterRe = 0
        self.fan_control_mode = 1  # 1=enable door-based fan control

        # start
        msg = ["控制系統啟動。", None]
        logger.writeCsv(self.bound_log, msg)
        self.runHPCcontrol()

    def __exit__(self, exc_type, exc_value, exc_traceback):
        print(exc_type)
        print(exc_traceback)
        if self.serialObj.runThread.is_alive():
            print(self.serialObj.runThread.is_alive())
            self.serialObj.exitProgram()
            print(self.serialObj.runThread.is_alive())
        # self.Shutdown()

    @property
    def status(self):
        return self._status

    @status.setter
    def status(self, new_status):
        if new_status != self.status:
            self._status = new_status
            self.timer = time.time()

    @property
    def DAG(self):
        return self._DAG

    @DAG.setter
    def DAG(self, new_DAG):
        self._DAG = new_DAG

    @property
    def RAG(self):
        return self._RAG

    @RAG.setter
    def RAG(self, new_RAG):
        self._RAG = new_RAG
        if self.status != 2:
            self._load = None
        elif self.RAG_avg30 >= self.upperTemp:
            if self._load != 2:
                self._load = 2
                msg = ["達到溫度上限，壓縮機全載。", self.status, self.DAG, self.RAG]
                logger.writeCsv(self.bound_log, msg)
        elif self.RAG_avg30 <= self.targetTemp:
            if self._load != 0:
                self._load = 0
                msg = ["達到目標溫度，壓縮機低載。", self.status, self.DAG, self.RAG]
                logger.writeCsv(self.bound_log, msg)
        elif ((self.RAG - self.controlTemp)*(self.controlTemp-self.prev_RAG)) >= 0:
            if self._load != 1:
                self._load, self.qPrev = 1, 0
                msg = ["啟動熱負載預測控制。", self.status, self.DAG, self.RAG]
                logger.writeCsv(self.bound_log, msg)

    # def updateTemp(self):
    #     if not self.mongo.RAG == None:
    #         self.RAG = self.mongo.RAG
    #     if not self.mongo.DAG == None:
    #         self.DAG = self.mongo.DAG
    #     self.Tenv = 0
    #     self.prev_RAG = self.mongo.RAG_avg30

    def updateSensor(self):
        t = self.telemetry.read()
        if t is None:
            return

        self.RAG = t.RAG
        self.DAG = t.DAG
        self.RAG_avg30 = t.RAG_avg30
        self.DAG_min10 = t.DAG_min10
        self.leftDoor = t.leftDoor
        self.rightDoor = t.rightDoor
        self.avgDoor = t.avgDoor

        self.Tenv = 0
        self.prev_RAG = self.RAG_avg30

    def evalCapacity(self, Qpre, Qnow):  # 計算是否超過冷凍能力
        Qpre += Qnow
        if Qpre > self.capacity:
            Qpre -= self.capacity
            Qnow = self.capacity
        else:
            Qpre, Qnow = 0, Qpre

        return round(Qpre, 1), round(Qnow, 1)

    def heatloadPredictionControl(self):
        # qLoad = hl.accuHeatLoad(Fdoor, Tenv, interval)
        self.tempEnv = 26  # 實驗用，進行其他環境溫度實驗室要改
        if self.avgDoor < 0.0001:
            qLoad = hl.Q26(0.0001)
        else:
            qLoad = hl.Q26(self.avgDoor)
        # qLoad = hl.Q26(Fdoor)
        # qLoad = hl.Q29(Fdoor)

        self.qPrev, qLoad = self.evalCapacity(self.qPrev, qLoad)
        # calculate Hz
        hz = hl.QtoHz(qLoad)  # 60hz ~ 150hz
        # set Hz to BLDC
        print(f"Fdoor: {self.avgDoor}, qLoad: {qLoad}, hz: {hz}")
        self.mh.freq_new = int(hz)  # 調整壓縮機頻率
        msg = [self.tempEnv, self.avgDoor,
               self.RAG, qLoad, self.qPrev, hz]
        logger.writeCsv(self.heatload_log, msg)

    def boundControl(self):
        if self._load == 2:  # 全載
            self.mh.freq_new = 150
        elif self._load == 0:  # 低載
            self.mh.freq_new = 60
        elif self._load == 1:  # HPC
            return False

    def fan_control(self):
        if self.status == 3:  # defrost mode
            self.gpio.set_fan(False)
            return

        if self.fan_control_mode == 0:
            self.gpio.set_fan(True)
            return

        # fan_control_mode == 1
        left_closed, right_closed = self.gpio.read_doors()

        if left_closed and right_closed:
            self.gpio.set_fan(True)
        else:
            self.gpio.set_fan(False)

    def defrostProcess(self):
        if self.f_defrost == 0:  # stage 1
            self.f_defrost = 1
            self.mh.status, self.mh.f_status = 0, 1  # 關閉壓縮機
            # rp.f_defrost = True
            self.gpio.set_fan(False)  # 關閉風扇
            self.f_heater = 0
            self.defrost_start = time.time()
            msg = ["啟動除霜。", self.status, self.DAG, self.RAG]
            logger.writeCsv(self.bound_log, msg)

        if self.f_defrost == 1:
            lasted = time.time() - self.defrost_start
            if lasted < self.defrost_t1:
                return ()
            if lasted < self.defrost_t2:  # stage 2
                self.gpio.set_valve(False)
                msg = ["關閉電磁閥。", self.status, self.DAG, self.RAG]
                logger.writeCsv(self.bound_log, msg)
                self.gpio.set_eev(False)
                msg = ["關閉EEV。", self.status, self.DAG, self.RAG]
                logger.writeCsv(self.bound_log, msg)
            elif lasted <= self.defrost_t3:
                if self.f_heater == 0 and self.f_heaterRe == 0:  # stage 3
                    self.gpio.set_heater(True)
                    msg = ["Turn on heater.", self.status, self.DAG, self.RAG]
                    logger.writeCsv(self.bound_log, msg)
                    self.f_heater = 1
                    self.heater_start = time.time()
                if self.f_heater == 1:
                    if self.DAG_min10 >= self.defrost_heater:  # stage 4
                        self.gpio.set_heater(False)
                        self.f_heater, self.f_heaterRe = 0, 1
                        msg = ["Turn off heater.",
                               self.status, self.DAG, self.RAG]
                        logger.writeCsv(self.bound_log, msg)
                        self.heater_end = time.time() if self.heater_end == 0 else self.heater_end

            elif lasted <= self.defrost_t4:  # stage 5
                self.gpio.set_heater(False)
                msg = ["Turn off heater.", self.status, self.DAG, self.RAG]
                logger.writeCsv(self.bound_log, msg)
                self.f_heater, self.f_heaterRe = 0, 1
                self.heater_end = time.time() if self.heater_end == 0 else self.heater_end
                # rp.f_defrost = False
                self.gpio.set_fan(True)
                msg = ["Turn on fan.", self.status, self.DAG, self.RAG]
                logger.writeCsv(self.bound_log, msg)
                self.mh.freq_new = 60  # 設定壓縮機轉速頻率
                self.gpio.set_eev(True)
                msg = ["Turn on eev.。", self.status, self.DAG, self.RAG]
                logger.writeCsv(self.bound_log, msg)
                self.gpio.set_valve(True)
                msg = ["開啟valve。", self.status, self.DAG, self.RAG]
                logger.writeCsv(self.bound_log, msg)

            else:  # stage 6
                self.mh.status, self.mh.f_status = 1, 1
                msg = ["Defrost finished, turn on compressor.",
                       self.status, self.DAG, self.RAG]
                logger.writeCsv(self.bound_log, msg)
                self.f_defrost, self.f_heaterRe, self.defrost_recover = 0, 0, time.time()
                # self.f_compressor, self.compressor_start = 1, time.time()
                self.status, self._load = 2, 2
                print("Enter operation mode.")

                log = [self.heater_start, self.heater_end,
                       self.heater_end-self.heater_start]
                logger.writeCsv(self.heater_time, log)
                self.heater_end, self.heater_start = 0, 0

                # self.status = 1  # 除霜完進保護
                # print("進保護模式")

    def printConfig(self):
        print("Headload frequency:", self.HPC_interval, " seconds")
        print("Target temperature:", self.targetTemp)
        print("HPC threshold temperature:", self.controlTemp)
        print("Fullload threshold temperature：", self.upperTemp)

    def compressorStart(self):
        lasted = time.time() - self.timer
        if lasted < 120:
            self.gpio.set_fan(True)  # 開風扇
            self.mh.freq_new = 60  # 設定頻率60hz
            self.gpio.set_valve(True)  # 開電磁閥
            self.gpio.set_eev(True)  # 開EEV
        else:
            self.mh.status, self.mh.f_status = 1, 1  # 開壓縮機
            self.status, self._load = 2, 2
            print("進運轉機制")
            # self.status = 1
            # print("進保護機制")

    def protect(self):
        if (time.time() - self.timer) < 60:
            self.mh.freq_new = 60
            # 設定壓縮機60hz
        else:
            self.status, self._load = 2, 2  # 保護完進全載
            print("進運轉機制")

    def runHPCcontrol(self):
        sys_count = time.time()
        alg_count = sys_count
        # signal.signal(signal.SIGINT, self.signal_handler)
        self.mh.status, self.mh.f_status = 0, 1
        self.printConfig()
        self.defrost_recover = time.time() if self.defrost_recover == 0 else self.defrost_recover

        try:
            while self.mh.runThread.is_alive() and self.cli.runThread.is_alive() and not self.cli.f_shutdown:
                # 啟動機制[0]
                if self.status == 0:
                    self.compressorStart()
                # 保護機制[1]
                if self.status == 1:
                    self.protect()
                # 運轉機制[2]
                if self.status == 2:
                    # 變頻模式[0, 2] 低載、全載
                    if (time.time() - sys_count) >= self.sys_interval:
                        sys_count = time.time()
                        self.boundControl()
                        self.apply_fan_logic()
                    # 變頻模式[1] 熱負載預測控制演算法
                    if (time.time() - alg_count) >= self.HPC_interval:
                        if self._load == 1:
                            alg_count = time.time()
                            self.heatloadPredictionControl()
                # 除霜機制[3]
                if (time.time() - self.defrost_recover > self.defrost_int):
                    self.status = 3
                    self.defrostProcess()
                # update temperature and fdoor
                if (time.time() - self.temp_timer) > self.sys_interval:
                    self.updateSensor()
                    self.temp_timer = time.time()
                # 系統存活判斷
                if (time.time() - self.alive) >= 10:
                    # print(" TemRA: {0:.3f}".format(self.TempRA))
                    print(".", end="")
                    log = [logger.currentTime(self.defrost_recover), self.status, self.RAG,
                           self.DAG, self.avgDoor, self.mh.freq, self.mh.error]
                    logger.writelog(self.variables, log)
                    self.alive = time.time()

                # CLI Command
                events = self.cli.consume_events()

                if events["mode_changed"]:
                    self.fan_control_mode = events["command"]

                if events["defrost"]:
                    self.defrost_recover -= self.defrost_int

                if events["shutdown"]:
                    break

                time.sleep(0.5)

        finally:
            print("Program terminated.")
            self.Shutdown()
            self.gpio.stop()
            sys.exit(0)

    def Shutdown(self):
        print("停止機制啟動")
        self.mh.status, self.mh.f_status = 0, 1  # 關閉壓縮機
        self.gpio.set_fan(False)  # 關風扇
        time.sleep(1)
        self.gpio.set_heater(False)  # 關電熱
        time.sleep(60)  # 等60s
        self.gpio.set_eev(False)  # 關電子膨脹閥
        time.sleep(1)
        self.gpio.set_valve(False)  # 關電磁閥
        print("Terminated.")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--time', '-t', type=str,
                        required=False, help='defrost recovery time')
    opt = parser.parse_args()
    recover = None
    if not opt.time == None:
        recover = time.mktime(time.strptime(opt.time, "%Y %m %d %H:%M:%S"))

    CLICommand = cli.InputCommand()
    gpio = rpi.RpiGpioAdapter()
    gpio.start()
    modbus = modbus_handler.ModbusHandler()
    main = HPCcontrol(modbus, CLICommand, gpio, recover)
    main.daemon = True
    main.start()

    while True:
        time.sleep(1)
    # ser = cp.hzSerial()
    # HPC = HPCcontrol()
