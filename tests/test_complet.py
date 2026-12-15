
import cv2
import time
import sys
import threading
import traceback

from pathlib import Path
from gpiozero import Servo, AngularServo, DistanceSensor, Button
from ultralytics import YOLO
from RPLCD.i2c import CharLCD
from flask import Flask, Response

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1])
)

import config as cfg

app = Flask(__name__)


# ==========================================
# 1. MODELE IA
# ==========================================

model = YOLO(str(cfg.MODEL_PATH))

print("Modele IA charge")
print(model.names)


# ==========================================
# 2. DS3115 - TAPIS ROULANT
# ==========================================

tapis = Servo(
    cfg.DS3115_PIN,
    initial_value=0
)

TAPIS_SPEED = -abs(cfg.TAPIS_SPEED)

print("DS3115 initialise")


# ==========================================
# 3. SG90 - AIGUILLAGE
# ==========================================

sg90 = AngularServo(
    cfg.SG90_PIN,
    min_angle=cfg.SG90_MIN_ANGLE,
    max_angle=cfg.SG90_MAX_ANGLE,
    min_pulse_width=cfg.SG90_MIN_PULSE,
    max_pulse_width=cfg.SG90_MAX_PULSE,
    initial_angle=cfg.INITIAL_ANGLE
)

print("SG90 initialise")


# ==========================================
# 4. CAPTEUR ULTRASON
# ==========================================

ultrason = DistanceSensor(
    echo=cfg.ECHO_PIN,
    trigger=cfg.TRIG_PIN,
    max_distance=cfg.MAX_DISTANCE
)

print("Ultrason initialise")


# ==========================================
# 5. INTERRUPTEUR
# ==========================================

interrupteur = Button(
    cfg.SWITCH_PIN,
    pull_up=True,
    bounce_time=0.05
)

print("Interrupteur initialise")


# ==========================================
# 6. LCD
# ==========================================

lcd = None

if cfg.LCD_ENABLED:

    try:

        lcd = CharLCD(
            "PCF8574",
            address=cfg.LCD_ADDRESS,
            port=cfg.LCD_PORT,
            cols=cfg.LCD_COLS,
            rows=cfg.LCD_ROWS
        )

        lcd.clear()
        lcd.backlight_enabled = True

        print("LCD initialise")

    except Exception as e:

        lcd = None
        print("Erreur LCD :", e)


def afficher_lcd(ligne1, ligne2):

    if lcd is not None:

        try:

            lcd.cursor_pos = (0, 0)

            lcd.write_string(
                ligne1[:16].ljust(16)
            )

            lcd.cursor_pos = (1, 0)

            lcd.write_string(
                ligne2[:16].ljust(16)
            )

        except OSError as e:

            print("Erreur LCD :", e)


# ==========================================
# 7. CAMERA USB
# ==========================================

camera = cv2.VideoCapture(
    cfg.CAMERA_INDEX,
    cv2.CAP_V4L2
)

camera.set(
    cv2.CAP_PROP_FOURCC,
    cv2.VideoWriter_fourcc(*cfg.CAMERA_FORMAT)
)

camera.set(
    cv2.CAP_PROP_FRAME_WIDTH,
    cfg.CAMERA_WIDTH
)

camera.set(
    cv2.CAP_PROP_FRAME_HEIGHT,
    cfg.CAMERA_HEIGHT
)

camera.set(
    cv2.CAP_PROP_FPS,
    cfg.CAMERA_FPS
)

camera.set(
    cv2.CAP_PROP_BUFFERSIZE,
    cfg.CAMERA_BUFFER_SIZE
)

print("Camera initialisee")


# ==========================================
# 8. VARIABLES DU SYSTEME
# ==========================================

systeme_actif = False

objet_traite = False
debut_detection = None
temps_libre = None

dernier_angle = cfg.INITIAL_ANGLE
message = "En attente"

arret = threading.Event()

verrou = threading.Lock()

condition_image = threading.Condition()

derniere_image = None
numero_image = 0

generation = 0


# ==========================================
# 9. CONTROLE INTERRUPTEUR
# ==========================================

def actualiser_interrupteur():

    global systeme_actif
    global generation

    with verrou:

        nouvel_etat = (
            interrupteur.is_pressed
            and not arret.is_set()
        )

        if nouvel_etat != systeme_actif:

            systeme_actif = nouvel_etat

            generation += 1

            if systeme_actif:

                tapis.value = TAPIS_SPEED

                print("========================")
                print("Interrupteur ON")
                print("Tapis roulant en marche")
                print("Detection IA reactivee")
                print("========================")

            else:

                tapis.value = 0

                print("========================")
                print("Interrupteur OFF")
                print("Tapis roulant arrete")
                print("Detection IA suspendue")
                print("========================")


# ==========================================
# 10. NOUVEAU THREAD INTERRUPTEUR
# ==========================================

def surveiller_interrupteur():

    print("Surveillance interrupteur active")

    try:

        while not arret.is_set():

            actualiser_interrupteur()

            # Verification toutes les 50 ms
            arret.wait(0.05)

    except Exception as e:

        print("Erreur interrupteur :", e)
        traceback.print_exc()

        arret.set()

        with verrou:
            tapis.value = 0

        with condition_image:
            condition_image.notify_all()


# ==========================================
# 11. ORIENTATION DU DECHET
# ==========================================

def orienter_dechet(classe, confiance, cycle):

    global dernier_angle
    global message
    global objet_traite

    with verrou:

        # Ne pas orienter si le systeme est OFF
        # ou si le cycle ON/OFF a change

        if (
            not systeme_actif
            or not interrupteur.is_pressed
            or cycle != generation
            or arret.is_set()
        ):
            return

        # Recuperer angle depuis config.py

        angle = cfg.ANGLES.get(
            classe,
            cfg.ANGLES["unknown"]
        )

        nom = cfg.LABELS_FR.get(
            classe,
            "Inconnu"
        )

        # Orienter le carton

        sg90.angle = angle

        dernier_angle = angle

        if classe == "unknown":

            message = "Inconnu"

        else:

            message = (
                f"{nom} {confiance * 100:.0f}%"
            )

        objet_traite = True

    afficher_lcd(
        "Dechet detecte",
        nom
    )

    print("----------------------------")
    print(f"Classe : {classe}")
    print(f"Confiance : {confiance:.2f}")
    print(f"Angle SG90 : {angle}")
    print("----------------------------")


# ==========================================
# 12. BOUCLE PRINCIPALE
# ==========================================

def fonctionnement():

    global objet_traite
    global debut_detection
    global temps_libre
    global message
    global derniere_image
    global numero_image

    previous_time = time.monotonic()

    dernier_cycle = -1

    try:

        while not arret.is_set():

            # Lecture camera

            ret, frame = camera.read()

            if not ret:

                print("Erreur camera")
                break

            frame = cv2.resize(
                frame,
                (
                    cfg.CAMERA_WIDTH,
                    cfg.CAMERA_HEIGHT
                )
            )

            # Lecture capteur ultrason

            distance = ultrason.distance * 100

            maintenant = time.monotonic()

            with verrou:

                actif = systeme_actif

                cycle = generation


            # ==================================
            # REINITIALISATION APRES ON/OFF
            # ==================================

            if cycle != dernier_cycle:

                objet_traite = False

                debut_detection = None

                temps_libre = None

                if actif:

                    message = "En attente"

                    afficher_lcd(
                        "EcoSort AI",
                        "Systeme actif"
                    )

                    print("Detection reinitialisee")

                else:

                    message = "Systeme OFF"

                    afficher_lcd(
                        "EcoSort AI",
                        "Systeme OFF"
                    )

                dernier_cycle = cycle


            # ==================================
            # SYSTEME OFF
            # ==================================

            if not actif:

                message = "Systeme OFF"

                etat_ia = "OFF"

                couleur_roi = (0, 0, 255)

                # La camera reste active
                # Le tapis reste arrete
                # YOLO ne travaille pas
                # Le SG90 conserve sa position


            # ==================================
            # SYSTEME ON
            # ==================================

            else:

                couleur_roi = (0, 255, 0)

                etat_ia = "En attente"


                # ==================================
                # OBJET PRESENT
                # ==================================

                if distance <= cfg.DISTANCE_THRESHOLD:

                    temps_libre = None

                    couleur_roi = (0, 165, 255)

                    if not objet_traite:

                        etat_ia = "Analyse"

                        if debut_detection is None:

                            debut_detection = maintenant

                            message = "Analyse IA..."

                            afficher_lcd(
                                "Objet detecte",
                                "Analyse IA..."
                            )

                            print(
                                f"Objet : {distance:.1f} cm"
                            )


                        # Extraire la ROI

                        if cfg.ROI_ENABLED:

                            roi = frame[
                                cfg.Y1:cfg.Y2,
                                cfg.X1:cfg.X2
                            ].copy()

                        else:

                            roi = frame.copy()


                        # Verification interrupteur
                        # avant inference

                        with verrou:

                            inference_autorisee = (
                                systeme_actif
                                and interrupteur.is_pressed
                                and cycle == generation
                                and not arret.is_set()
                            )

                        if not inference_autorisee:

                            continue


                        # Detection YOLO

                        results = model(
                            roi,
                            conf=cfg.CONFIDENCE,
                            imgsz=cfg.IMAGE_SIZE,
                            device=cfg.DEVICE,
                            verbose=False
                        )

                        result = results[0]


                        # Verification interrupteur
                        # apres inference

                        with verrou:

                            resultat_valide = (
                                systeme_actif
                                and interrupteur.is_pressed
                                and cycle == generation
                                and not arret.is_set()
                            )

                        if not resultat_valide:

                            continue


                        # Affichage des detections

                        if cfg.ROI_ENABLED:

                            frame[
                                cfg.Y1:cfg.Y2,
                                cfg.X1:cfg.X2
                            ] = result.plot()

                        else:

                            frame = result.plot()


                        # ==================================
                        # DECHET RECONNU
                        # ==================================

                        if len(result.boxes) > 0:

                            index = int(
                                result.boxes.conf
                                .argmax().item()
                            )

                            box = result.boxes[index]

                            class_id = int(
                                box.cls.item()
                            )

                            classe = model.names[class_id]

                            confiance = float(
                                box.conf.item()
                            )

                            orienter_dechet(
                                classe,
                                confiance,
                                cycle
                            )


                        # ==================================
                        # AUCUNE DETECTION
                        # ==================================

                        else:

                            print(
                                "Nouvelle tentative IA..."
                            )

                            duree = (
                                time.monotonic()
                                - debut_detection
                            )

                            if duree >= cfg.DETECTION_TIMEOUT:

                                orienter_dechet(
                                    "unknown",
                                    0,
                                    cycle
                                )

                    else:

                        etat_ia = "Objet traite"


                # ==================================
                # AUCUN OBJET
                # ==================================

                else:

                    if debut_detection is not None:

                        if not objet_traite:

                            orienter_dechet(
                                "unknown",
                                0,
                                cycle
                            )

                        debut_detection = None

                    if temps_libre is None:

                        temps_libre = maintenant

                    if maintenant - temps_libre >= cfg.HOLD_TIME:

                        if message != "En attente":

                            afficher_lcd(
                                "EcoSort AI",
                                "En attente"
                            )

                        objet_traite = False

                        message = "En attente"

                    # Le SG90 conserve sa position


            # ==================================
            # 13. AFFICHAGE ROI
            # ==================================

            if cfg.ROI_ENABLED:

                cv2.rectangle(
                    frame,
                    (cfg.X1, cfg.Y1),
                    (cfg.X2, cfg.Y2),
                    couleur_roi,
                    2
                )

                cv2.putText(
                    frame,
                    "Zone de detection",
                    (cfg.X1, cfg.Y1 - 10),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    couleur_roi,
                    2
                )


            # ==================================
            # 14. CALCUL FPS
            # ==================================

            current_time = time.monotonic()

            fps = 1 / max(
                current_time - previous_time,
                0.001
            )

            previous_time = current_time


            # ==================================
            # 15. INFORMATIONS VIDEO
            # ==================================

            with verrou:

                actif = systeme_actif

                vitesse = tapis.value

            etat = "ON" if actif else "OFF"

            informations = [

                f"Systeme: {etat}",

                f"FPS: {fps:.1f}",

                f"Distance: {distance:.1f} cm",

                f"IA: {etat_ia if actif else 'OFF'}",

                f"Dechet: {message if actif else 'OFF'}",

                f"SG90: {dernier_angle} deg",

                f"Tapis: {vitesse:.2f}"
            ]

            for i, texte in enumerate(informations):

                cv2.putText(
                    frame,
                    texte,
                    (10, 25 + i * 25),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 255),
                    2
                )


            # ==================================
            # 16. ENCODAGE VIDEO
            # ==================================

            ret, buffer = cv2.imencode(
                ".jpg",
                frame,
                [
                    cv2.IMWRITE_JPEG_QUALITY,
                    cfg.JPEG_QUALITY
                ]
            )

            if ret:

                with condition_image:

                    derniere_image = buffer.tobytes()

                    numero_image += 1

                    condition_image.notify_all()


    except Exception as e:

        print("Erreur systeme :", e)

        traceback.print_exc()


    finally:

        arret.set()

        actualiser_interrupteur()

        with condition_image:

            condition_image.notify_all()


# ==========================================
# 17. STREAMING VIDEO
# ==========================================

def video():

    dernier_numero = -1

    while not arret.is_set():

        with condition_image:

            condition_image.wait_for(

                lambda: (
                    numero_image != dernier_numero
                    and derniere_image is not None
                ) or arret.is_set(),

                timeout=1
            )

            if arret.is_set():

                break

            if derniere_image is None:

                continue

            if numero_image == dernier_numero:

                continue

            image = derniere_image

            dernier_numero = numero_image

        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n"
            + image + b"\r\n"
        )


@app.route("/")
def index():

    return Response(
        video(),
        mimetype=(
            "multipart/x-mixed-replace; boundary=frame"
        )
    )


# ==========================================
# 18. DEMARRAGE DU SYSTEME
# ==========================================

if __name__ == "__main__":

    worker = None

    thread_interrupteur = None

    try:

        if not camera.isOpened():

            raise RuntimeError(
                "Camera non detectee"
            )

        afficher_lcd(
            "EcoSort AI",
            "Systeme OFF"
        )


        # ==================================
        # THREAD INTERRUPTEUR INDEPENDANT
        # ==================================

        thread_interrupteur = threading.Thread(

            target=surveiller_interrupteur,

            daemon=True
        )

        thread_interrupteur.start()


        # ==================================
        # THREAD PRINCIPAL
        # ==================================

        worker = threading.Thread(

            target=fonctionnement,

            daemon=True
        )

        worker.start()


        # ==================================
        # INFORMATIONS DEMARRAGE
        # ==================================

        print("==============================")
        print("EcoSort AI - Systeme pret")
        print("Interrupteur : GPIO 17")
        print("DS3115 : sens inverse")
        print("Vitesse : -0.3")
        print("Ultrason : 18 cm")
        print("Plastic : 5 deg")
        print("Organic : 35 deg")
        print("Paper   : 65 deg")
        print("Unknown : 85 deg")
        print("ON/OFF reutilisable")
        print("==============================")


        # ==================================
        # SERVEUR FLASK
        # ==================================

        app.run(

            host=cfg.WEB_HOST,

            port=cfg.WEB_PORT,

            threaded=True,

            use_reloader=False
        )


    except KeyboardInterrupt:

        print("Arret demande")


    finally:

        # Arreter tous les threads

        arret.set()

        # Arreter immediatement le tapis

        with verrou:

            systeme_actif = False

            tapis.value = 0


        # Liberer les clients video

        with condition_image:

            condition_image.notify_all()


        # Attendre le thread interrupteur

        if thread_interrupteur is not None:

            thread_interrupteur.join()


        # Attendre le thread principal

        if worker is not None:

            worker.join()


        time.sleep(0.5)


        # Liberer les composants

        tapis.close()

        sg90.close()

        ultrason.close()

        interrupteur.close()

        camera.release()


        # Fermer LCD

        if lcd is not None:

            try:

                lcd.clear()

                lcd.close()

            except OSError:

                pass

        print("Tous les composants sont arretes")
