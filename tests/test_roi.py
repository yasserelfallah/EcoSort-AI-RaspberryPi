
import cv2
import time
from ultralytics import YOLO
from flask import Flask, Response

app = Flask(__name__)

# Charger le modele IA
model = YOLO("ai/models/best.pt")

# Configuration de la camera USB
camera = cv2.VideoCapture(0, cv2.CAP_V4L2)

camera.set(cv2.CAP_PROP_FOURCC,
           cv2.VideoWriter_fourcc(*"MJPG"))

camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
camera.set(cv2.CAP_PROP_FPS, 30)
camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)

if not camera.isOpened():
    raise RuntimeError("Camera non detectee")

# Zone de detection ROI
X1 = 215
Y1 = 65
X2 = 455
Y2 = 415
def video():

    previous_time = time.monotonic()

    while True:

        ret, frame = camera.read()

        if not ret:
            break

        frame = cv2.resize(frame, (640, 480))

        # Extraire la zone ROI
        roi = frame[Y1:Y2, X1:X2].copy()

        # Detection YOLO optimisee
        results = model(
            roi,
            conf=0.75,
            imgsz=256,
            device="cpu",
            verbose=False
        )

        # Afficher les detections
        frame[Y1:Y2, X1:X2] = results[0].plot()

        # Rectangle vert ROI
        cv2.rectangle(
            frame,
            (X1, Y1),
            (X2, Y2),
            (0, 255, 0),
            2
        )

        cv2.putText(
            frame,
            "Zone de detection",
            (X1, Y1 - 10),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2
        )

        # Calcul des FPS reels
        current_time = time.monotonic()
        fps = 1 / max(current_time - previous_time, 0.001)
        previous_time = current_time

        cv2.putText(
            frame,
            f"FPS: {fps:.1f}",
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 255),
            2
        )

        # Compression JPEG pour accelerer le streaming
        ret, buffer = cv2.imencode(
            ".jpg",
            frame,
            [cv2.IMWRITE_JPEG_QUALITY, 70]
        )

        if not ret:
            continue

        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n"
            + buffer.tobytes() + b"\r\n"
        )


@app.route("/")
def index():
    return Response(
        video(),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )


try:
    app.run(
        host="0.0.0.0",
        port=5000,
        threaded=False
    )

finally:
    camera.release()
