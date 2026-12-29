
from pathlib import Path

# ==========================================
# 1. MODELE IA
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "ai/models/best.pt"

CONFIDENCE = 0.50
IMAGE_SIZE = 256
DEVICE = "cpu"

DETECTION_TIMEOUT = 2.0
HOLD_TIME = 3.0


# ==========================================
# 2. CAPTEUR ULTRASON
# ==========================================

TRIG_PIN = 23
ECHO_PIN = 24

DISTANCE_THRESHOLD = 18
MAX_DISTANCE = 2


# ==========================================
# 3. DS3115 - TAPIS ROULANT
# ==========================================

DS3115_PIN = 12
TAPIS_SPEED = -0.3



# ==========================================
# 4. SG90 - AIGUILLAGE
# ==========================================

SG90_PIN = 13

SG90_MIN_ANGLE = 180
SG90_MAX_ANGLE = 0

SG90_MIN_PULSE = 0.0008
SG90_MAX_PULSE = 0.0022

INITIAL_ANGLE = 5

ANGLES = {
    "plastic": 5,
    "organic": 35,
    "paper": 65,
    "metal": 85,
    "glass": 85,
    "mixed": 85,
    "unknown": 85
}


# ==========================================
# 5. INTERRUPTEUR
# ==========================================

SWITCH_PIN = 17


# ==========================================
# 6. CAMERA USB
# ==========================================

CAMERA_INDEX = 0

CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480

CAMERA_FPS = 30
CAMERA_FORMAT = "MJPG"
CAMERA_BUFFER_SIZE = 1

JPEG_QUALITY = 70


# ==========================================
# 7. ZONE ROI
# ==========================================

ROI_ENABLED = True

X1 = 215
Y1 = 65
X2 = 455
Y2 = 415


# ==========================================
# 8. LCD I2C
# ==========================================

LCD_ENABLED = True

LCD_ADDRESS = 0x27
LCD_PORT = 1

LCD_COLS = 16
LCD_ROWS = 2


# ==========================================
# 9. INTERFACE WEB
# ==========================================

WEB_HOST = "0.0.0.0"
WEB_PORT = 5000


# ==========================================
# 10. LABELS
# ==========================================

LABELS_FR = {
    "plastic": "Plastique",
    "organic": "Organique",
    "paper": "Papier",
    "metal": "Metal",
    "glass": "Verre",
    "mixed": "Melange",
    "unknown": "Inconnu"
}
