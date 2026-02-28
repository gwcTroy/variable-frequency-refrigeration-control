# Variable-Frequency Refrigeration Control System

A Raspberry Pi–based refrigeration control system with:

- Variable-frequency compressor control (Modbus RTU)
- Heat-load prediction algorithm
- Time-driven defrost state machine
- Telemetry integration (MongoDB)
- Hardware abstraction layer (GPIO + Modbus)

The system adopts a hierarchical control architecture consisting of a threshold-based supervisory layer and a model-based predictive frequency control layer.

## Control Philosophy

This system combines threshold-based supervisory control with model-based capacity scheduling.

Instead of PID regulation, compressor frequency is derived from a heat-load estimation model and constrained by physical capacity limits. This approach ensures deterministic behavior and avoids control oscillation.

<p align="center">
  <img 
    src="docs/diagrams/Operating_mode_transition.jpg"
    alt="Operating mode transition diagram showing temperature-based supervisory control"
    width="400"
  />
</p>

---

## 1. System Overview

This system controls a commercial refrigeration cabinet.

Core objectives:

- Maintain target cabinet temperature
- Dynamically adjust compressor frequency based on heat load
- Protect compressor with startup and recovery logic
- Perform periodic defrost with time-based state machine
- Support telemetry-driven control decisions

---

## 2. Architecture

### High-Level Block Diagram

```mermaid
flowchart LR
    %% Telemetry Layer
    Mongo[(MongoDB<br/>Telemetry Data)]

    subgraph Embedded System ["Embedded System/Control System"]
        Telemetry[MongoTelemetryHpcReader<br/>- RAG / DAG<br/>- Door Ratios<br/>- Filtered Signals]

    %% Control Layer
        Control[HPCcontrol<br/>Finite State Machine<br/>- Startup<br/>- Protection<br/>- Running<br/>- Defrost<br/>Heat Load Prediction<br/>Fan Control Policy]

    %% I/O Layer
        Modbus[ModbusHandler<br/>RS485 Modbus RTU<br/>- Set Frequency<br/>- Start/Stop Compressor<br/>- Poll Status/Error]

        GPIO[RpiGpioAdapter<br/>- Fan<br/>- Heater<br/>- Valve<br/>- EEV]
      end

        subgraph Refrigeration System ["Refrigeration System"]
        %% Hardware
        Compressor[(Variable Frequency Compressor)]
        Fan[(Fan)]
        Heater[(Heater)]
        Valve[(Valve / EEV)]
      end

    %% CLI
    CLI[CLI Command Interface<br/>- Fan Mode<br/>- Manual Defrost<br/>- Shutdown]

    %% Connections
    Mongo --> Telemetry
    Telemetry --> Control
    CLI --> Control

    Control --> Modbus
    Control --> GPIO

    Modbus --> Compressor
    GPIO --> Fan
    GPIO --> Heater
    GPIO --> Valve
```

---

## Heat-Load Predictive Control

![Heat-load Predictive Control Diagram](docs/diagrams/HPC_diagram.png)

---

## 3. Control Architecture

The system is structured in three logical layers:

### Application Layer

- main.py

- System orchestration

- State transitions

### Control Layer

- compressor_performance_model.py

- Heat-load prediction algorithm

- Frequency mapping logic

### Hardware Abstraction Layer (HAL)

- modbus_handler.py

- rpi_gpio.py

- Telemetry adapters

---

## 4. Control State Machine

```mermaid
stateDiagram-v2
    [*] --> Startup
    Startup --> Protection
    Protection --> Run
    Run --> Defrost
    Defrost --> Run
```

### States

| State      | Description                      |
| ---------- | -------------------------------- |
| Startup    | Pre-cooling and valve sequencing |
| Protection | Compressor safety delay          |
| Run        | Normal temperature control       |
| Defrost    | Time-based defrost sequence      |

---

## 5. Heat-Load Prediction Control (HPC)

The compressor frequency is determined by:

1. Estimated heat load from door activity

2. Ambient temperature–dependent heat-load curve

3. Polynomial compressor performance model

Cooling capacity mapping:

`Q = -0.0865f² + 17.983f + 2.9202`
_The inverse mapping is solved numerically within the valid frequency range._

The controller computes required cooling capacity and converts it to
a compressor frequency using inverse mapping.

---

## 6. Defrost Sequence

Time-based state machine (relative to defrost start):

| Time (s) | Valve | Compressor | Fan | Heater |
| -------- | ----- | ---------- | --- | ------ |
| 0        | ON    | OFF        | OFF | OFF    |
| 60       | OFF   | OFF        | OFF | OFF    |
| 70       | OFF   | OFF        | OFF | ON     |
| 1260     | OFF   | OFF        | ON  | OFF    |
| 1380     | ON    | OFF        | ON  | OFF    |
| 1420     | ON    | ON         | ON  | OFF    |

Heater is turned off early if discharge temperature exceeds threshold.

---

## 7. Restart (Temperature Recovery) Sequence

| Time (s) | Valve | Compressor | Fan |
| -------- | ----- | ---------- | --- |
| 0        | ON    | OFF        | ON  |
| 60       | ON    | OFF        | ON  |
| 180      | ON    | OFF        | ON  |
| 220      | ON    | ON         | ON  |

Designed to stabilize refrigerant flow before compressor engagement.

---

## 8. Repository Structure

src/refrigerator_ctrl/
│
├── control/
│ ├── compressor_performance_model.py
│
├── io/
│ ├── modbus_handler.py
│ ├── rpi_gpio.py
│ └── adapters/
│
├── infrastructure/
│ └── logger.py
│
└── main.py

---

## 9. Installation

### Development (Windows / Linux)

```bash
pip install -e .
```

### Raspberry Pi (with GPIO support)

```bash
pip install -e .[rpi]
```

---

## 10. Safety Notes

- Designed for controlled experimental environments.

- Compressor protection timing is critical.

- Defrost timing must match cabinet thermal characteristics.

- Not certified for commercial deployment.

---

## 11. Highlights

- Deterministic model-based compressor control

- Explicit finite state machine (no implicit logic)

- Layered embedded architecture (Application / Control / HAL)

- Time-driven defrost scheduler

- Polynomial-fitted compressor performance model

---
