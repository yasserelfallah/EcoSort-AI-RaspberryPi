
# EcoSort AI – Intelligent Waste Sorting System

## Project Overview

EcoSort AI is an intelligent waste sorting system based on
Artificial Intelligence, Computer Vision and embedded systems.

The system uses a Raspberry Pi 4 and a pretrained YOLO model
to detect and automatically sort waste into four categories:

- Plastic
- Organic
- Paper
- Unknown / Other waste

## Objectives

- Automate waste detection and sorting.
- Reduce manual waste sorting.
- Integrate AI with embedded systems.
- Provide real-time monitoring through a web interface.
- Promote recycling and environmental sustainability.

## Hardware Components

| Component | Function |
|---|---|
| Raspberry Pi 4 | Main processing unit |
| DS3115 | Conveyor belt control |
| SG90 | Waste sorting mechanism |
| HC-SR04 | Object presence detection |
| USB Camera | Real-time image acquisition |
| LCD 16x2 I2C | System status and waste display |
| ON/OFF Switch | System control |
| LM2596 | External motor power regulation |
| Breadboard | Electrical connections |

## Software and Technologies

- Python
- YOLO / Ultralytics
- PyTorch CPU
- OpenCV
- Flask
- GPIO Zero
- RPLCD
- Multithreading
- Git and GitHub

## System Workflow

1. The ON/OFF switch activates the system.
2. The DS3115 motor starts the conveyor belt.
3. The ultrasonic sensor measures the distance.
4. If the distance is less than or equal to 18 cm,
   the AI model analyzes the camera image.
5. YOLO detects the waste inside the Region of Interest.
6. The SG90 servo moves to the corresponding sorting angle.
7. The LCD displays the detected waste category.
8. The web interface displays the live video and system status.

## Waste Sorting Configuration

| Waste Category | Servo Angle |
|---|---:|
| Plastic | 5 degrees |
| Organic | 35 degrees |
| Paper | 65 degrees |
| Unknown / Other | 85 degrees |

Metal, glass and mixed waste are directed to the Other bin.

## GPIO Configuration

| Component | GPIO | Physical Pin |
|---|---:|---:|
| DS3115 | 12 | 32 |
| SG90 | 13 | 33 |
| ON/OFF Switch | 17 | 11 |
| Ultrasonic TRIG | 23 | 16 |
| Ultrasonic ECHO | 24 | 18 |
| LCD SDA | 2 | 3 |
| LCD SCL | 3 | 5 |

The servo motors use an external power supply with a
common ground shared with the Raspberry Pi.

Use appropriate voltage-level protection for the ultrasonic
ECHO signal and the I2C LCD connections.

## AI Configuration

- Model: YOLO pretrained waste detection model
- Inference device: CPU
- Confidence threshold: 50%
- Inference image size: 256 pixels
- Camera resolution: 640 x 480
- Requested camera frame rate: 30 FPS
- ROI dimensions: 240 x 350 pixels
- Object detection threshold: 18 cm

## Main Features

- Automatic waste detection and sorting
- Real-time USB camera streaming
- Region of Interest (ROI) detection
- Ultrasonic-based AI activation
- Continuous conveyor belt control
- Automatic servo positioning
- LCD status display
- Physical ON/OFF switch
- Independent switch monitoring thread
- Multiple ON/OFF cycles without restarting Python
- Unknown waste handling
- Web-based monitoring

## Project Structure

```text
EcoSort_AI/
├── ai/
│   └── models/
│       └── best.pt
├── actuators/
├── sensors/
├── interface/
├── control/
├── tests/
│   ├── test_ds3115.py
│   ├── test_sg90.py
│   ├── test_ultrason.py
│   ├── test_lcd.py
│   ├── test_camera.py
│   ├── test_roi.py
│   ├── test_interrupteur.py
│   └── test_complet.py
├── config.py
├── requirements.txt
├── .gitignore
└── README.md
```

The project is currently organized around individual hardware
tests and an integrated system test. Modular implementation
is planned for the next development stage.

## Installation

### 1. Install system dependencies

```bash
sudo apt update
sudo apt install -y git python3-pip python3-venv \
python3-opencv python3-gpiozero python3-lgpio \
python3-smbus i2c-tools
```

### 2. Create a virtual environment

```bash
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
```

### 3. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 4. Download the pretrained AI model

Original model repository:

https://github.com/NOUAMAN-biba/Waste_detection

Obtain the pretrained best.pt file from the original
repository and place it in:

ai/models/best.pt

The model weights are not included in this repository.
Refer to the original repository for licensing conditions.

### 5. Enable I2C

```bash
sudo raspi-config
```

Select Interface Options, then enable I2C.

### 6. Run the system

```bash
python tests/test_complet.py
```

### 7. Access the web interface

Open a web browser and enter:

http://RASPBERRY_IP:5000

Use the following command to find the Raspberry Pi IP:

```bash
hostname -I
```

Use the web interface only on a trusted local network.

## Future Improvements

- Modular software architecture
- Improved AI detection accuracy
- Model optimization for Raspberry Pi
- Waste statistics dashboard
- Automatic waste counting
- Database integration
- Full-bin detection
- IoT-based remote monitoring

## Safety

The software ON/OFF switch is not a physical emergency stop.
Keep an independent motor power cutoff accessible during tests.

## Project Status

Prototype under development and hardware validation.

## Credits

Pretrained waste detection model:

https://github.com/NOUAMAN-biba/Waste_detection

## Author

Yasser El-Fellah

Master's Student in Artificial Intelligence

## Project Context

Academic project combining Artificial Intelligence,
Computer Vision, Embedded Systems and Environmental Sustainability.
