# Predictive VFD Refrigeration Control System

An industrial-grade embedded control system for commercial refrigeration, featuring Model-Based Predictive Control (MPC) and a Deterministic Finite State Machine (FSM). This project transitioned a reactive, temperature-lagging system into a proactive, energy-efficient solution.

## 📌 Professional Summary

- **Situation**: Conventional commercial refrigeration relies on reactive PID loops, which respond poorly to sudden thermal disturbances (e.g., door openings), leading to temperature spikes and energy waste.

- **Task**: Architect and deploy an end-to-end embedded control system on a Raspberry Pi to implement a novel heat-load prediction strategy, aiming for superior thermal stability and energy efficiency.

- **Action**: Developed a hierarchical Python-based control stack. Implemented **polynomial compressor modeling**, **Modbus RTU HAL**, and a **predictive frequency scheduling algorithm** based on ambient/door-event telemetry.

- **Result**: Validated in a **TAF-certified laboratory**, achieving **10.5% energy savings** over fixed-frequency systems and a **4.4% efficiency gain** over standard VFD logic.

---

## 🧠 Control Philosophy: Proactive vs. Reactive

The core innovation of this system is moving from "feedback-only" to "feed-forward predictive" control. Instead of waiting for the temperature to rise, the system anticipates cooling demand.

**Hybrid Supervisory Logic**
To ensure both responsiveness and stability, the system dynamically transitions between three operational modes based on Return Air Temperature ($T_{RA}$):

1. **Full-load Mode**: Triggered when $T_{RA}$ exceeds the upper bound; forces maximum capacity to pull down temperature rapidly.
2. **Low-load Mode**: Engaged when the target is reached; minimizes frequency to prevent over-cooling.
3. **HPC Mode**: The "Steady State" engine. It uses predictive modeling to maintain precise temperature within the threshold.

![Operating mode transition diagram showing temperature-based supervisory control](docs/diagrams/Operating_mode_transition.jpg)

---

## 🔬 Heat-Load Predictive Control (HPC)

The HPC algorithm runs every 180 seconds to solve for the optimal compressor frequency.

**Key Engineering Features**:

- **Heat-Load Estimator**: Fuses door-activity telemetry ($f_{door}$) and ambient temperature ($T_e$) to predict real-time cooling demand ($Q_{estimated}$).
- **Load Accumulation**: Implements a "Hidden Load" buffer ($Q_{unserved}$) to handle saturation periods, ensuring thermal debt is accounted for in subsequent cycles.
- **Polynomial Mapping**: Converts cooling demand into frequency commands using a calibrated performance model: $Q = -0.0865f^2 + 17.983f + 2.9202$.

![Heat-load Predictive Control Diagram](docs/diagrams/HPC_diagram.png)

---

## 🛡️ Supervisory Control & Safety

In embedded systems, software must protect the hardware. This system integrates a supervisory layer to arbitrate commands and enforce safety constraints.

- **Frequency Arbitration**: Resolves conflicts between manual overrides (CLI), forced-load modes, and the HPC engine.
- **Hardware Protection**: Implements a mandatory **530-second compressor protection delay** to prevent short-cycling, extending the mechanical lifespan of the inverter and compressor.

![Supervisory Control Logic](docs/diagrams/architecture/Supervisory_Control_Logic.jpg)

---

## 🏗️ System Architecture & Implementation

The system is built on a **Modular Layered Architecture** to ensure high testability and hardware-agnostic logic.

1. **Control Layer (The "Brain")**
   Instead of reactive feedback, I implemented Heat-Load Predictive Control (HPC).
   - **Dynamic Load Modeling**: Estimates real-time cooling demand ($Q_{req}$) by fusing ambient temperature sensors and door-opening frequency.
   - **Inverse Mapping**: Solves the compressor performance polynomial $Q = -0.0865f^2 + 17.983f + 2.9202$ to determine the optimal frequency $f$ numerically.

2. **State Management (FSM)**
   To ensure system reliability and hardware protection, I designed a robust **Finite State Machine**.
   - **Safety Constraints**: Hard-coded protection delays to prevent compressor short-cycling.
   - **Deterministic Transitions**: Explicitly defined states for `Startup`, `Protection`, `HPC_Run`, and `Defrost` to eliminate race conditions.

3. **Hardware Abstraction Layer (HAL)**
   - **Modbus RTU**: Custom handler for RS485 communication with the compressor inverter.
   - **Asynchronous I/O**: Decoupled GPIO (Fans, Heaters, Valves) from the main control loop to maintain timing precision.

---

## 🛠️ Engineering Impact & Results

Experiments conducted in a **TAF-certified (ISO/IEC 17025)** environment demonstrated significant improvements:

| Metric                 | Baseline (Fixed-Freq) | Standard VFD | This Project (HPC)  |
| ---------------------- | --------------------- | ------------ | ------------------- |
| **Energy Consumption** | 100%                  | 93.9%        | 89.5%               |
| **Response Lag**       | High                  | Medium       | Minimal (Proactive) |
| **Temp. Stability**    | ±1.5℃                 | ±0.8℃        | ±0.4℃               |

---

## 💻 Tech Stack & Engineering Best Practices

**Languages**: Python 3 (Object-Oriented Design).

**Hardware**: Raspberry Pi 4, RS485-to-USB Interface, Multiple DS18B20 Temp Sensors.

**Infrastructure**: MongoDB for telemetry logging, enabling post-mortem data analysis.

**Software Patterns**: Singleton pattern for HAL, Observer pattern for telemetry, and Strategy pattern for switching control logics.

---

## 📂 Repository Structure

```bash
src/
├── hpc_core/           # Predictive algorithms & Math models
├── drivers/            # Modbus RTU & GPIO HAL
├── state_machine/      # FSM implementation (Transitions & Protection)
├── telemetry/          # MongoDB adapters & data logging
└── tests/              # Unit tests for model accuracy
```

## 🚀 Future Improvements

- [ ] **Edge AI**: Implementing a Reinforcement Learning (RL) agent to further optimize the load curve based on long-term usage patterns.
- [ ] **Containerization**: Moving the control stack to Docker for easier deployment across different ARM-based edge gateways.
