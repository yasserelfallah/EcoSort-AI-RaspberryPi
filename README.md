# EcoSort AI — Intelligent Waste Sorting System

**Embedded AI · Computer Vision · Raspberry Pi · Real-time monitoring**

EcoSort AI is an academic prototype designed to automatically detect and sort waste using computer vision, artificial intelligence and embedded systems. It combines a Raspberry Pi 4, a USB camera, an ultrasonic sensor, servo motors and an LCD display to direct waste towards the appropriate collection bin.

A responsive web dashboard provides live monitoring, sorting statistics and a downloadable Excel history.

## Table of Contents

- [Overview](#overview)
- [Main Features](#main-features)
- [System Architecture](#system-architecture)
- [Hardware Components](#hardware-components)
- [Wiring and GPIO Configuration](#wiring-and-gpio-configuration)
- [Artificial Intelligence](#artificial-intelligence)
- [Sorting Workflow](#sorting-workflow)
- [Real-Time Dashboard](#real-time-dashboard)
- [Persistent Excel History](#persistent-excel-history)
- [Project Structure](#project-structure)
- [Installation and Usage](#installation-and-usage)
- [Testing and Evaluation](#testing-and-evaluation)
- [Limitations and Future Work](#limitations-and-future-work)
- [Project Team](#project-team)
- [Acknowledgements](#acknowledgements)

## Overview

Manual waste sorting is repetitive and can be inconsistent. EcoSort AI explores a low-cost, automated approach in which the embedded system detects the presence of an object, identifies its waste category and controls an electromechanical sorting mechanism.

The prototype processes camera images locally on the Raspberry Pi and supports four collection destinations:

| Destination | Waste type |
| :--- | :--- |
| Plastic | Plastic waste |
| Organic | Organic and biodegradable waste |
| Paper | Paper waste |
| Rejection / Unknown | Other materials or objects not reliably identified |

The project is an educational proof of concept, not an industrial waste-processing machine.

## Main Features

- **Automatic object detection:** an ultrasonic sensor triggers the identification process.
- **Embedded AI inference:** a pretrained YOLO model performs waste detection on the Raspberry Pi CPU.
- **Region of Interest (ROI):** image analysis focuses on the conveyor's detection zone.
- **Automatic sorting:** a DS3115 servo drives the conveyor, while an SG90 positions the sorting mechanism.
- **Physical ON/OFF control:** the switch enables or suspends sorting without restarting the application.
- **Local feedback:** the LCD 16×2 displays system messages and the detected waste category.
- **Live web dashboard:** annotated camera streaming and sorting statistics.
- **Persistent logging:** each accepted sorting decision is recorded with its date, time, category and confidence.
- **Excel export:** download the complete historical dataset in native `.xlsx` format.

## System Architecture

The application combines sensing, image processing, decision-making, physical actuation and supervision. The browser is used for monitoring; GPIO control remains in the Python application.

```mermaid
flowchart LR
    U[Ultrasonic sensor] --> P[Raspberry Pi 4]
    C[USB camera] --> P
    S[ON/OFF switch] --> P
    M[YOLO model best.pt] --> P
    P --> D[DS3115 conveyor]
    P --> A[SG90 sorting mechanism]
    P --> L[LCD 16x2]
    P --> W[Flask web dashboard]
    P --> J[Persistent detection journal]
    J --> E[Excel history .xlsx]
    E --> W
```

### Software stack

| Technology | Purpose |
| :--- | :--- |
| Python | Application logic and multithreading |
| Ultralytics YOLO / PyTorch CPU | Waste detection and inference |
| OpenCV | Camera acquisition, ROI and video annotations |
| GPIO Zero / lgpio | Sensor, switch and servo control |
| RPLCD / smbus2 | I2C LCD communication |
| Flask | Local web dashboard and HTTP endpoints |
| openpyxl | Native Excel workbook generation |

## Hardware Components

| Component | Function |
| :--- | :--- |
| Raspberry Pi 4 | Embedded processing and application host |
| USB camera | Conveyor image acquisition |
| HC-SR04 ultrasonic sensor | Detection of object presence |
| DS3115 continuous-rotation servo | Conveyor belt actuation |
| SG90 angular servo | Waste routing mechanism |
| LCD 16×2 with I2C interface | Local status and category display |
| ON/OFF switch | Enable or suspend automatic sorting |
| LM2596 regulator and external supply | Motor power supply regulation |
| Breadboards and jumper wires | Prototype electrical connections |
| Conveyor, mechanical deflector and four bins | Physical waste transport and separation |

## Wiring and GPIO Configuration

The default pin assignments use **BCM GPIO numbering**. Physical pin numbers are provided for reference.

| Component / signal | BCM GPIO | Physical pin |
| :--- | :---: | :---: |
| DS3115 PWM | 12 | 32 |
| SG90 PWM | 13 | 33 |
| Ultrasonic TRIG | 23 | 16 |
| Ultrasonic ECHO | 24 | 18 |
| ON/OFF switch | 17 | 11 |
| LCD SDA | 2 | 3 |
| LCD SCL | 3 | 5 |

The software parameters are centralized in `config.py`. Inspect the configuration and actual wiring before running the application.

> [!CAUTION]
> The Raspberry Pi GPIO pins use 3.3 V logic. Provide appropriate voltage-level protection for the ultrasonic ECHO signal and the LCD I2C bus, especially when modules are powered at 5 V. Power the motors using a suitable external regulated supply with a shared ground. The software switch is not an independent emergency stop. Keep a physical motor power cutoff accessible and disconnect power before modifying wiring.

## Artificial Intelligence

EcoSort AI uses a pretrained YOLO object detection model stored at:

```text
ai/models/best.pt
```

The model returns bounding boxes, class labels and confidence scores. The system selects the detection with the highest confidence among the accepted boxes and applies the corresponding sorting decision.

### Default inference configuration

| Parameter | Default value in the supplied configuration |
| :--- | :--- |
| Inference device | CPU |
| Model confidence threshold | 0.50 |
| Inference image size | 256 |
| Camera resolution | 640 × 480 |
| Requested camera frame rate | 30 FPS |
| ROI | 240 × 350 pixels |
| Object presence threshold | 18 cm |
| Detection timeout | 2 seconds |
| Hold time | 3 seconds |

These values are configurable and should be calibrated for the physical prototype. The actual video frame rate depends on the camera and processing load.

### Class-to-bin mapping

The pretrained model includes plastic, paper, glass, organic, metal and mixed waste. EcoSort AI groups unsupported materials into the rejection bin.

| Model prediction | Recorded category | Default SG90 angle |
| :--- | :--- | ---: |
| Plastic | Plastique | 5° |
| Organic | Organique | 35° |
| Paper | Papier | 65° |
| Glass, metal or mixed | Inconnu | 85° |
| No accepted detection | Inconnu | 85° |

The angles correspond to the supplied mechanical calibration; update them in `config.py` if the bin positions change.

### Confidence score

The confidence score is provided by the model for an individual detection. For example, a score of 0.9222 is displayed as 92.22%.

Confidence is **not accuracy** and does not guarantee that a prediction is correct. An independent labelled test dataset is required to measure model performance.

## Sorting Workflow

1. Start the application and initialize the model, camera and hardware.
2. Use the physical ON/OFF switch to activate the conveyor.
3. Continuously measure the distance with the ultrasonic sensor.
4. When an object enters the configured detection threshold, run YOLO inference on the ROI.
5. Select the highest-confidence accepted detection. If none is obtained within the detection cycle, route the object to rejection.
6. Position the SG90 according to the selected bin.
7. Update the LCD, live dashboard and persistent history.
8. Wait for the detection zone to clear and the hold interval to elapse before accepting the next object.

```mermaid
flowchart TD
    Start([Start application]) --> Init[Initialize hardware and AI]
    Init --> ON{System enabled?}
    ON -- No --> Wait[Wait for switch]
    Wait --> ON
    ON -- Yes --> Belt[Run conveyor]
    Belt --> Presence{Object within threshold?}
    Presence -- No --> Presence
    Presence -- Yes --> AI[Run YOLO on ROI]
    AI --> Recognized{Accepted detection?}
    Recognized -- Yes --> Map[Select configured bin]
    Recognized -- No --> Retry{Detection cycle ended?}
    Retry -- No --> AI
    Retry -- Yes --> Reject[Select rejection bin]
    Map --> Orient[Command SG90]
    Reject --> Orient
    Orient --> Record[Update LCD and dashboard; save decision]
    Record --> Clear[Wait for clear zone and hold time]
    Clear --> ON
```

The physical switch can suspend sorting during operation. One accepted decision is recorded per detection cycle rather than one record per video frame.

## Real-Time Dashboard

The compact Flask dashboard is available from a browser on the same trusted local network. Its principal elements are:

| Section | Information displayed |
| :--- | :--- |
| Sorting overview | Total decisions, dedicated-bin decisions, rejection decisions and average AI confidence |
| Live camera | Annotated USB video, FPS, distance, ROI and AI status |
| LCD status | Last two lines sent to the physical LCD |
| Bin distribution | Count, proportion and configured angle for each bin |
| Waste categories | Plastic, organic, paper and unknown |
| Excel export | Downloadable historical detection workbook |

The interface does not require a separate frontend build or a CDN. The HTML, CSS and JavaScript are embedded in `app/main.py`.

Dashboard counters represent the **current application session**. Excel export includes the **complete persisted history** from previous sessions.

Available read-only endpoints:

| Endpoint | Purpose |
| :--- | :--- |
| `/` | Dashboard |
| `/video_feed` | Annotated MJPEG video stream |
| `/api/status` | JSON system status and statistics |
| `/api/statistiques.xlsx` | Download the Excel history |

## Persistent Excel History

The application automatically creates the following file:

```text
data/ecosort_detections.xlsx
```

The exported workbook stores structured records with native Excel date, time and percentage cells, allowing sorting, filtering and analysis.

Illustrative records:

| Date | Time | Category | Confidence (%) |
| :--- | :--- | :--- | ---: |
| 29/12/2026 | 14:54:10 | Organique | 92.22% |
| 29/12/2026 | 14:54:18 | Plastique | 87.45% |
| 29/12/2026 | 14:54:32 | Papier | 74.27% |
| 29/12/2026 | 14:54:45 | Inconnu | — |

These rows illustrate the format; they are not measured evaluation results.

Each accepted decision is first saved to an internal append-only journal, `data/ecosort_detections.csv`, and the Excel workbook is refreshed from that journal. The internal file is retained to recover the history if the application stops during workbook generation. At startup the workbook is rebuilt from existing records.

- Keep both files on the Raspberry Pi, even if you normally open only Excel.
- Do not edit or delete the journal if you want to retain the history.
- The timestamp comes from the Raspberry Pi system clock, not the browser or PC clock.
- A rejection decision without an accepted detection has an empty confidence cell; a recognized but unsupported class may have a non-empty confidence score.
- The workbook is regenerated by the application, so manual edits to it are not imported.
- The `data/` directory is generated at runtime and should be excluded from Git by default.

## Project Structure

```text
EcoSort-AI-RaspberryPi/
├── app/
│   └── main.py
├── ai/
│   └── models/
│       └── best.pt
├── tests/
│   ├── test_ds3115.py
│   ├── test_sg90.py
│   ├── test_ultrason.py
│   ├── test_lcd.py
│   ├── test_roi.py
│   ├── test_interrupteur.py
│   └── test_complet.py
├── data/
│   └── ecosort_detections.xlsx
├── config.py
├── requirements.txt
├── .gitignore
└── README.md
```

The tree shows the user-facing Excel file. The application also maintains its internal CSV journal in `data/`.

| Path | Responsibility |
| :--- | :--- |
| `app/main.py` | Main application, hardware orchestration, inference, dashboard and persistence |
| `ai/models/` | Pretrained model weights |
| `tests/` | Standalone component tests and integration test |
| `data/` | Generated local detection history |
| `config.py` | Central hardware, AI, camera and web settings |
| `requirements.txt` | Python dependencies |

## Installation and Usage

### 1. Clone the repository

```bash
git clone https://github.com/yasserelfallah/EcoSort-AI-RaspberryPi.git
cd EcoSort-AI-RaspberryPi
```

### 2. Install system dependencies on Raspberry Pi OS

```bash
sudo apt update
sudo apt install -y git python3-pip python3-venv \
    python3-opencv python3-gpiozero python3-lgpio \
    python3-smbus i2c-tools
```

### 3. Create and activate a Python virtual environment

```bash
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
```

### 4. Install the Python dependencies

```bash
python -m pip install -r requirements.txt
```

The requirements should include `openpyxl` for Excel export. CPU wheels for PyTorch and OpenCV must be compatible with the Raspberry Pi OS architecture and Python version. If installation fails, check the versions in `requirements.txt` against the working environment rather than upgrading all packages indiscriminately.

### 5. Prepare the model and hardware

Ensure that the authorized pretrained model weights are present:

```bash
ls -lh ai/models/best.pt
```

If the weights are not distributed in this repository, obtain them from the original model repository according to its license and place the file at the path above.

Enable I2C using:

```bash
sudo raspi-config
```

Select **Interface Options → I2C**, enable it and reboot if required. Check the LCD address:

```bash
i2cdetect -y 1
```

The supplied default configuration uses address `0x27`. Keep the LCD's configured address consistent with the module.

### 6. Check the date and time

Before recording data, verify the Raspberry Pi clock:

```bash
timedatectl
date
```

For a Raspberry Pi operating in Morocco, configure the appropriate timezone and enable network time synchronization if available:

```bash
sudo timedatectl set-timezone Africa/Casablanca
sudo timedatectl set-ntp true
```

Check that synchronization has succeeded. Correcting the clock does not change timestamps saved in earlier records.

### 7. Run EcoSort AI

With the components connected safely and the virtual environment active:

```bash
python app/main.py
```

Activate the physical ON/OFF switch to begin automatic sorting.

### 8. Access the dashboard

Find the Raspberry Pi's IP address:

```bash
hostname -I
```

On a PC or phone connected to the same trusted local network, open:

```text
http://RASPBERRY_IP:5000
```

Replace `RASPBERRY_IP` with the actual IP address. Select **Exporter Excel** to download the complete detection history.

The development web server has no user authentication. Use it only on a trusted local network and do not expose it directly to the public Internet.

To stop the application, use the physical switch to suspend sorting and press `Ctrl+C` in the terminal.

## Testing and Evaluation

The files in `tests/` are standalone hardware validation scripts, not an automated unit-test suite. Run them one at a time with the main application stopped, after checking the wiring and ensuring safe mechanical clearance.

| Test script | Validation objective |
| :--- | :--- |
| `test_ds3115.py` | Conveyor rotation, speed and stop control |
| `test_sg90.py` | Angular positioning of the sorting mechanism |
| `test_ultrason.py` | Distance measurement and presence detection |
| `test_lcd.py` | LCD communication and text display |
| `test_roi.py` | Camera acquisition and detection-zone positioning |
| `test_interrupteur.py` | Physical ON/OFF switch response |
| `test_complet.py` | Previous integrated hardware and AI test |

The final application should also be validated with an end-to-end test: present waste objects, compare the commanded bin against the expected bin, verify the LCD and dashboard, export the workbook, restart the application and check that the earlier records remain unchanged.

### AI performance

A labelled test dataset, separated from training and validation data, is needed for quantitative evaluation. Recommended detection metrics include precision, recall, F1-score at a defined threshold and intersection-over-union criterion, and mAP50 / mAP50–95.

For end-to-end sorting accuracy, compare ground-truth waste categories and actual destination bins:

```text
Sorting accuracy = correctly routed test objects / total test objects
```

Report hardware sorting performance separately from model detection performance. Confidence averages are not accuracy, and dashboard counters alone do not establish the actual physical arrival of objects in bins.

No verified numerical accuracy, F1-score or recall is claimed in this README.

## Limitations and Future Work

### Current limitations

- Real-world recognition depends on lighting, object orientation, occlusion and the pretrained dataset.
- CPU inference and camera throughput constrain processing speed.
- A single-object detection cycle may not handle overlapping or closely spaced waste reliably.
- The system counts accepted routing decisions, not confirmed arrivals inside bins.
- The prototype requires calibrated mechanical angles and stable motor power.
- The Excel history is local to the Raspberry Pi and should be backed up regularly.
- The dashboard is intended for trusted local-network monitoring.

### Future improvements

- Train or fine-tune the model using images collected from the actual conveyor environment.
- Measure precision, recall, F1-score and mAP on an independent labelled dataset.
- Evaluate real-world sorting accuracy and inference latency under varied conditions.
- Optimize inference for embedded hardware.
- Add bin-fill sensing and confirmation of successful waste routing.
- Improve multi-object handling and mechanical reliability.
- Introduce an authenticated dashboard, database storage and longer-term analytics if needed.
- Separate the hardware, AI, web and persistence layers when the application grows.

## Project Team

| Member |
| :--- |
| Yasser EL FALLAH |
| Ismail FADYL |
| Abdelghani KEMMISSA |

**Academic program:** Master in Artificial Intelligence — M1

**Module:** Embedded Systems

**Supervisor:** Abdelmoula ABOUHILAL

**Institution:** Faculty of Sciences Semlalia (FSSM), Cadi Ayyad University, Marrakech, Morocco

**Repository:** [EcoSort-AI-RaspberryPi](https://github.com/yasserelfallah/EcoSort-AI-RaspberryPi)

## Acknowledgements

- Original waste detection model repository: [NOUAMAN-biba/Waste_detection](https://github.com/NOUAMAN-biba/Waste_detection).
- Ultralytics YOLO, OpenCV, Flask, PyTorch, GPIO Zero, RPLCD and openpyxl open-source ecosystems.

Model weights and third-party components are subject to their respective licenses. Verify the original model's redistribution terms before committing its weights to a public repository.

---

*EcoSort AI — Academic prototype integrating artificial intelligence, computer vision, embedded systems and environmental sustainability.*
