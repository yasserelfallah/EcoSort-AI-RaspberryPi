# -*- coding: utf-8 -*-
# EcoSort AI - Version avec tableau de bord web
# Base : test_complet.py fourni par l'equipe.
# Configuration, controle physique, YOLO, ROI, moteurs et LCD conserves.
# Supervision en lecture seule : aucune commande GPIO depuis Flask.

import cv2
import time
import sys
import threading
import traceback
import csv
import io
import math
import os
from datetime import datetime
from collections import deque

from pathlib import Path
from gpiozero import Servo, AngularServo, DistanceSensor, Button
from ultralytics import YOLO
from RPLCD.i2c import CharLCD
from flask import Flask, Response, jsonify
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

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
            web_actualiser(
                lcd="ok",
                lcd_lines=[
                    ligne1[:16].ljust(16),
                    ligne2[:16].ljust(16)
                ]
            )

        except OSError as e:

            print("Erreur LCD :", e)
            web_actualiser(lcd="error")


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
# SUPERVISION WEB - ETAT ET COMPTEURS
# ==========================================
# Les compteurs concernent les orientations commandees.
# La supervision ne commande aucun composant et ne relit pas les GPIO.
# Les compteurs du dashboard restent propres a la session.
# L'historique est persistant. Le fichier Excel est synchronise depuis
# un journal CSV local (utilise comme sauvegarde interne).

verrou_web = threading.Lock()
session_debut = time.strftime("%d/%m/%Y %H:%M:%S")

classes_prioritaires = (
    "plastic", "organic", "paper", "glass", "metal", "mixed", "unknown"
)

# Utiliser les classes reelles du modele et celles de config.py.
noms_modele = model.names
if isinstance(noms_modele, dict):
    noms_modele = list(noms_modele.values())

cles_classes = list(dict.fromkeys(
    list(classes_prioritaires)
    + list(cfg.LABELS_FR.keys())
    + list(cfg.ANGLES.keys())
    + list(noms_modele)
))

compteurs_classes = {classe: 0 for classe in cles_classes}

# Destinations physiques du prototype (conservees telles quelles).
bacs_web = {
    "plastic": {
        "label": "Plastique",
        "angle": cfg.ANGLES.get("plastic", cfg.ANGLES["unknown"])
    },
    "organic": {
        "label": "Organique",
        "angle": cfg.ANGLES.get("organic", cfg.ANGLES["unknown"])
    },
    "paper": {
        "label": "Papier",
        "angle": cfg.ANGLES.get("paper", cfg.ANGLES["unknown"])
    },
    "reject": {
        "label": "Rejet / autres",
        "angle": cfg.ANGLES["unknown"]
    }
}

compteurs_bacs = {bac: 0 for bac in bacs_web}
historique_web = deque(maxlen=10)
# Fichier persistant : conserve les decisions de toutes les sessions.
# Ce script doit etre place dans le dossier tests/ du projet.
CSV_PATH = Path(__file__).resolve().parents[1] / "data" / "ecosort_detections.csv"
CSV_ENTETES = ["Date", "Heure", "Categorie", "Confiance (%)"]
verrou_csv = threading.Lock()
verrou_excel = threading.Lock()
evenement_excel = threading.Event()
categories_csv = {
    "plastic": "Plastique",
    "organic": "Organique",
    "paper": "Papier",
    "unknown": "Inconnu"
}
somme_confiances = 0.0
nombre_confiances = 0

etat_web = {
    "active": False,
    "camera": "waiting",
    "ultrason": "waiting",
    "distance": None,
    "fps": None,
    "measure_at": None,
    "frame_at": None,
    "ai": "OFF",
    "angle": cfg.INITIAL_ANGLE,
    "speed": 0.0,
    "lcd": (
        "ready" if lcd is not None else
        "error" if cfg.LCD_ENABLED else
        "disabled"
    ),
    "lcd_lines": None
}


# ==========================================
# JOURNAL CSV PERSISTANT
# ==========================================
def _initialiser_csv_sous_verrou():
    """Creer le dossier et une seule entete. Ne jamais remplacer l'historique."""
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    if CSV_PATH.exists() and CSV_PATH.stat().st_size > 0:
        # Refuser une structure inconnue plutot que d'ecraser un autre fichier.
        with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as fichier:
            entetes = next(csv.reader(fichier, delimiter=";"), None)
        if entetes != CSV_ENTETES:
            raise ValueError(f"Entetes CSV incompatibles : {CSV_PATH}")

        # Une coupure pendant la toute derniere ecriture peut laisser
        # une ligne incomplete. Sauvegarder ce fragment avant de le retirer.
        with CSV_PATH.open("rb+") as fichier:
            fichier.seek(-1, os.SEEK_END)
            if fichier.read(1) != b"\n":
                pos = fichier.tell()
                fin = pos
                while pos > 0:
                    pos -= 1
                    fichier.seek(pos)
                    if fichier.read(1) == b"\n":
                        pos += 1
                        break
                fichier.seek(pos)
                fragment = fichier.read(fin - pos)
                # Une ligne complete peut ne pas se terminer par un saut
                # de ligne (p. ex. un CSV recopie depuis Excel).
                ligne_complete = False
                try:
                    champs = next(csv.reader(
                        [fragment.decode("utf-8-sig")], delimiter=";"
                    ))
                    if pos == 0:
                        ligne_complete = champs == CSV_ENTETES
                    elif len(champs) == 4:
                        date_csv, heure_csv, type_csv, score = champs
                        time.strptime(date_csv + " " + heure_csv, "%Y-%m-%d %H:%M:%S")
                        score_normalise = score.replace(",", ".")
                        parties = score_normalise.split(".")
                        score_valide = score == "" or (
                            len(parties) == 2 and parties[0].isdigit()
                            and len(parties[1]) == 2 and parties[1].isdigit()
                            and 0 <= float(score_normalise) <= 100
                        )
                        ligne_complete = (
                            type_csv in categories_csv.values() and score_valide
                        )
                except (ValueError, StopIteration, csv.Error):
                    pass

                if ligne_complete:
                    fichier.seek(0, os.SEEK_END)
                    fichier.write(b"\n")
                else:
                    secours = CSV_PATH.with_suffix(".csv.incomplet")
                    with secours.open("ab") as sauvegarde:
                        sauvegarde.write(fragment + b"\n")
                        sauvegarde.flush()
                        os.fsync(sauvegarde.fileno())
                    fichier.truncate(pos)
                    print("CSV : fragment incomplet sauvegarde dans", secours, flush=True)
                fichier.flush()
                os.fsync(fichier.fileno())
        return

    # UTF-8 avec BOM pour une ouverture correcte dans Excel.
    with CSV_PATH.open("w", encoding="utf-8-sig", newline="") as fichier:
        csv.writer(fichier, delimiter=";").writerow(CSV_ENTETES)
        fichier.flush()
        os.fsync(fichier.fileno())

    # Synchroniser l'entree du fichier sur le disque (Linux/Raspberry Pi).
    if hasattr(os, "O_DIRECTORY"):
        fd = os.open(str(CSV_PATH.parent), os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def initialiser_csv():
    with verrou_csv:
        _initialiser_csv_sous_verrou()
    print("Journal de sauvegarde :", CSV_PATH, flush=True)


def sauvegarder_detection_csv(evenement):
    """Ajouter une orientation acceptee et synchroniser immediatement le disque."""
    date_detection, heure_detection, categorie, confiance = evenement
    confiance_pct = (
        "" if confiance is None
        else f"{confiance * 100:.2f}".replace(".", ",")
    )
    try:
        with verrou_csv:
            _initialiser_csv_sous_verrou()
            # Sans BOM supplementaire : celui-ci existe deja dans l'entete.
            with CSV_PATH.open("a", encoding="utf-8", newline="") as fichier:
                csv.writer(fichier, delimiter=";").writerow([
                    date_detection, heure_detection, categorie, confiance_pct
                ])
                fichier.flush()
                os.fsync(fichier.fileno())
        # Le journal est deja durable. Le classeur Excel sera actualise
        # par un thread separe, sans ralentir la boucle de detection.
        evenement_excel.set()
    except (OSError, ValueError) as erreur:
        # Une erreur de stockage ne doit pas bloquer l'aiguillage.
        print(f"ERREUR CSV - detection non confirmee sur disque : {erreur}", flush=True)


# ==========================================
# EXPORT EXCEL NATIF (.xlsx)
# ==========================================
def chemin_excel():
    return CSV_PATH.with_suffix(".xlsx")


def _construire_excel_sous_verrou():
    """Construire un vrai classeur a partir du journal complet."""
    # Copier le journal sous verrou. Le traitement Excel se fait hors
    # du verrou du CSV et hors du verrou de commande des moteurs.
    with verrou_csv:
        _initialiser_csv_sous_verrou()
        with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as fichier:
            lignes = list(csv.reader(fichier, delimiter=";"))

    classeur = Workbook()
    feuille = classeur.active
    feuille.title = "Detections"
    feuille.append(["Date", "Heure", "Categorie", "Confiance (%)"])

    for numero, ligne in enumerate(lignes[1:], start=2):
        if not ligne:
            continue
        if len(ligne) != 4:
            raise ValueError(f"Ligne {numero} du journal CSV invalide")
        date_csv, heure_csv, categorie, confiance = ligne
        date_objet = datetime.strptime(date_csv, "%Y-%m-%d").date()
        heure_objet = datetime.strptime(heure_csv, "%H:%M:%S").time()
        # Valeur numerique Excel, pas une chaine separee par une virgule.
        score = None if confiance == "" else float(confiance.replace(",", ".")) / 100
        if score is not None and not (0 <= score <= 1):
            raise ValueError(f"Confiance invalide a la ligne {numero}")
        feuille.append([date_objet, heure_objet, categorie, score])
        ligne_excel = feuille.max_row
        feuille.cell(ligne_excel, 1).number_format = "dd/mm/yyyy"
        feuille.cell(ligne_excel, 2).number_format = "hh:mm:ss"
        feuille.cell(ligne_excel, 4).number_format = "0.00%"

    # Presentation lisible dans Excel.
    for cellule in feuille[1]:
        cellule.font = Font(bold=True, color="FFFFFF")
        cellule.fill = PatternFill("solid", fgColor="142D47")
        cellule.alignment = Alignment(vertical="center")
    feuille.row_dimensions[1].height = 24
    for colonne, largeur in (("A", 16), ("B", 14), ("C", 21), ("D", 19)):
        feuille.column_dimensions[colonne].width = largeur
    feuille.freeze_panes = "A2"
    feuille.auto_filter.ref = feuille.dimensions
    feuille.sheet_view.showGridLines = False

    # Sauvegarde atomique : une coupure pendant la generation du nouveau
    # classeur laisse la version precedente intacte. Au redemarrage,
    # le fichier est reconstruit depuis le journal durable.
    cible = chemin_excel()
    temporaire = cible.with_name("." + cible.name + ".tmp")
    try:
        classeur.save(temporaire)
        with temporaire.open("rb") as fichier:
            os.fsync(fichier.fileno())
        os.replace(temporaire, cible)
        if hasattr(os, "O_DIRECTORY"):
            fd = os.open(str(cible.parent), os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    finally:
        classeur.close()
        if temporaire.exists():
            temporaire.unlink()
    return cible


def actualiser_excel():
    with verrou_excel:
        return _construire_excel_sous_verrou()


def actualiser_excel_en_arriere_plan():
    # Coalescer les notifications si plusieurs detections arrivent vite.
    while not arret.is_set():
        if evenement_excel.wait(timeout=0.5):
            evenement_excel.clear()
            try:
                actualiser_excel()
            except Exception as erreur:
                # Le journal reste persistant et permettra une reconstruction.
                print(f"Erreur synchronisation Excel : {erreur}", flush=True)


def web_actualiser(**valeurs):
    """Copier des informations deja calculees, sans acceder au materiel."""
    with verrou_web:
        etat_web.update(valeurs)


def web_nom_classe(classe):
    return cfg.LABELS_FR.get(
        classe, "Inconnu" if classe == "unknown" else str(classe)
    )


def web_bac(angle):
    """Le bac est determine par l'angle effectivement demande au SG90."""
    if angle == bacs_web["reject"]["angle"]:
        return "reject"

    for cle in ("plastic", "organic", "paper"):
        if angle == bacs_web[cle]["angle"]:
            return cle

    # Dans la config actuelle, tous les angles sont couverts.
    return "reject"


def web_enregistrer_orientation(classe, confiance, angle):
    """Appelee une seule fois apres une orientation acceptee par le controle."""
    global somme_confiances, nombre_confiances

    confiance_web = None if classe == "unknown" else float(confiance)
    if confiance_web is not None and not math.isfinite(confiance_web):
        confiance_web = None

    bac = web_bac(angle)

    # Pas de fichier, requete reseau ni calcul IA ici.
    with verrou_web:
        compteurs_classes[classe] = compteurs_classes.get(classe, 0) + 1
        compteurs_bacs[bac] += 1

        if confiance_web is not None:
            somme_confiances += confiance_web
            nombre_confiances += 1

        # Un seul enregistrement par orientation acceptee, dans l'ordre.
        horodatage = time.localtime()
        date_detection = time.strftime("%Y-%m-%d", horodatage)
        heure_detection = time.strftime("%H:%M:%S", horodatage)
        categorie = categories_csv.get(classe, categories_csv["unknown"])
        evenement_csv = (
            date_detection,
            heure_detection,
            categorie,
            confiance_web
        )

        historique_web.appendleft({
            "time": heure_detection,
            "class": classe,
            "label": web_nom_classe(classe),
            "bin": bac,
            "bin_label": bacs_web[bac]["label"],
            "confidence": confiance_web,
            "angle": angle
        })

        etat_web["angle"] = angle
        etat_web["ai"] = "Objet traite"

    return evenement_csv


def web_snapshot():
    """Instantane coherent en lecture seule utilise par le navigateur."""
    maintenant = time.monotonic()

    with verrou_web:
        t = etat_web.copy()
        # Les ages sont calcules ici, y compris si le worker s'arrete.
        mesure = t.pop("measure_at")
        image = t.pop("frame_at")
        active = t.pop("active")
        stopped = arret.is_set()

        # Un arret du programme prime sur une ancienne valeur affichee.
        if stopped:
            active = False
            t["speed"] = 0.0
            t["ai"] = "Arretee"

        classes = [
            {
                "key": classe,
                "label": web_nom_classe(classe),
                "count": quantite,
                "bin": web_bac(cfg.ANGLES.get(
                    classe, cfg.ANGLES["unknown"]
                ))
            }
            for classe, quantite in compteurs_classes.items()
        ]

        bacs = [
            {
                "key": cle,
                "label": info["label"],
                "angle": info["angle"],
                "count": compteurs_bacs[cle]
            }
            for cle, info in bacs_web.items()
        ]

        total = sum(compteurs_classes.values())
        rejet = compteurs_bacs["reject"]
        historique = list(historique_web)

        return {
            "active": active,
            "stopped": stopped,
            "started_at": session_debut,
            "threshold": cfg.DISTANCE_THRESHOLD,
            "roi_enabled": cfg.ROI_ENABLED,
            "stale_after": max(5.0, cfg.DETECTION_TIMEOUT + 3.0),
            "measurement_age": (
                max(0.0, maintenant - mesure) if mesure is not None else None
            ),
            "frame_age": (
                max(0.0, maintenant - image) if image is not None else None
            ),
            "total": total,
            "dedicated": total - rejet,
            "rejected": rejet,
            "avg_confidence": (
                somme_confiances / nombre_confiances
                if nombre_confiances else None
            ),
            "classes": classes,
            "bins": bacs,
            "history": historique,
            "latest": historique[0] if historique else None,
            "telemetry": t
        }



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

            # Publier la commande deja effectuee par l'interrupteur.
            web_actualiser(
                active=systeme_actif,
                speed=TAPIS_SPEED if systeme_actif else 0.0,
                ai="En attente" if systeme_actif else "OFF"
            )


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

        # Compter uniquement si l'orientation a vraiment ete acceptee.
        evenement_csv = web_enregistrer_orientation(classe, confiance, angle)

    # Ecriture disque hors du verrou des moteurs : le thread de
    # l'interrupteur conserve sa priorite pendant la synchronisation.
    sauvegarder_detection_csv(evenement_csv)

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
                web_actualiser(camera="error")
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

            web_actualiser(
                camera="ok",
                ultrason="ok" if math.isfinite(distance) else "error",
                distance=float(distance) if math.isfinite(distance) else None,
                measure_at=maintenant
            )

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
                        web_actualiser(ai="Analyse")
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

            web_actualiser(
                fps=float(fps),
                ai=("Objet traite" if objet_traite else etat_ia) if actif else "OFF"
            )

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

                web_actualiser(frame_at=time.monotonic())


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


# ==========================================
# INTERFACE WEB - HTML, VIDEO, API JSON ET CSV
# ==========================================
# Interface autonome : aucun CDN, aucun fichier HTML externe.
DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EcoSort AI | Tableau de bord</title>
<style>
:root{color-scheme:dark;--bg:#0c1420;--panel:#142131;--panel2:#101d2b;--line:#2a3c4f;--text:#f3f7fb;--muted:#a4b5c7;--mint:#41dfb3;--blue:#79b8fa;--yellow:#f8c970;--red:#f58d92}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:13px/1.4 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
a{color:inherit;text-decoration:none}button{font:inherit}
header{border-bottom:1px solid var(--line);background:#111e2c}.bar{display:flex;align-items:center;justify-content:space-between;gap:12px;max-width:1750px;margin:auto;padding:9px 22px;min-height:51px}.brand{display:flex;align-items:center;gap:9px;font-size:20px;font-weight:750;letter-spacing:-.6px}.logo{display:grid;place-items:center;width:31px;height:31px;border-radius:9px;background:var(--mint);color:#0a3028;font-size:18px;font-weight:800}.brand span{color:var(--mint)}.header-right{display:flex;align-items:center;gap:8px;flex-wrap:wrap;justify-content:flex-end}.badge{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);border-radius:99px;padding:5px 9px;color:var(--muted);white-space:nowrap;font-size:11px;font-weight:650}.dot{height:7px;width:7px;flex:0 0 7px;border-radius:50%;background:currentColor}.ok{color:var(--mint)}.warn{color:var(--yellow)}.bad{color:var(--red)}.neutral{color:var(--muted)}
main{max-width:1750px;margin:auto;padding:12px 22px 16px}.section-top{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:11px}.overline{color:var(--mint);font-size:10px;font-weight:700;letter-spacing:1.2px;text-transform:uppercase;margin:0 0 3px}h1{font-size:clamp(24px,3vw,33px);line-height:1.12;margin:0;letter-spacing:-.8px}h2{font-size:15px;letter-spacing:-.2px;margin:0;font-weight:700}.download{display:inline-flex;align-items:center;gap:6px;border:1px solid #3b566b;background:#1d3245;padding:7px 11px;border-radius:8px;font-size:12px;font-weight:650;white-space:nowrap}.download:hover{background:#2a455b}.download:focus-visible,a:focus-visible{outline:2px solid var(--mint);outline-offset:3px}
.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-bottom:12px}.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;min-width:0}.kpi{padding:11px 14px;overflow:hidden}.kpi .label{font-size:12px;color:var(--muted);font-weight:650}.kpi-number{font-size:30px;font-weight:760;line-height:1.1;margin:4px 0;font-variant-numeric:tabular-nums;letter-spacing:-.9px}.kpi .meta{font-size:10px;color:var(--muted)}.kpi.highlight{border-color:#2c7565;background:linear-gradient(135deg,#163b37,#142131)}.kpi.highlight .kpi-number{color:var(--mint)}
.dashboard{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(340px,.9fr);gap:12px;align-items:start}.card-head{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:10px 13px;border-bottom:1px solid var(--line)}.card-head p{margin:2px 0 0;font-size:10px;color:var(--muted)}.camera-card{display:flex;flex-direction:column;overflow:hidden}.video-frame{background:#060a11;position:relative;overflow:hidden;display:grid;place-items:center;height:clamp(230px,calc(100vh - 295px),530px);min-height:0}.video-frame img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;display:block}.waiting{position:absolute;inset:0;display:grid;place-items:center;text-align:center;color:var(--muted);background:#0a1019;padding:10px}.waiting[hidden]{display:none}.video-foot{display:flex;justify-content:space-between;gap:8px;padding:7px 13px;color:var(--muted);flex-wrap:wrap;font-size:11px}.video-foot strong{color:var(--text)}
.right-stack{display:grid;gap:10px}.lcd-card{padding:10px 13px}.lcd-heading{display:flex;justify-content:space-between;align-items:center;margin-bottom:7px;gap:8px}.lcd-screen{font:clamp(14px,1.5vw,18px)/1.32 ui-monospace,SFMono-Regular,Consolas,monospace;background:#092d72;color:#9de0ff;padding:7px 11px;border-radius:7px;min-height:50px;white-space:pre;overflow:hidden;box-shadow:inset 0 0 12px #123e86;font-weight:600}
.bins-card,.category-card{padding:10px 13px}.card-title{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px}.card-title small{font-size:10px;color:var(--muted);text-align:right}.bins{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}.bin{background:var(--panel2);border:1px solid #304154;border-radius:9px;padding:8px 10px;min-width:0}.bin-line{display:flex;align-items:center;gap:7px;font-weight:650;font-size:12px}.swatch{width:9px;height:9px;border-radius:3px;flex-shrink:0;background:var(--bin-color)}.bin-value{display:flex;align-items:baseline;justify-content:space-between;margin:3px 0;gap:7px}.bin-count{font-size:23px;font-weight:730;line-height:1.1;font-variant-numeric:tabular-nums}.bin-meta{color:var(--muted);font-size:10px;text-align:right}.meter{height:6px;border-radius:8px;background:#2c3c50;overflow:hidden}.meter span{display:block;height:100%;background:var(--bin-color,var(--blue));border-radius:8px;width:0%;transition:width .25s}
.class-row{display:grid;grid-template-columns:minmax(74px,100px) minmax(30px,1fr) 35px;gap:8px;align-items:center;padding:5px 0}.class-name{font-size:12px;overflow-wrap:anywhere}.class-row .meter{height:8px}.class-row .meter span{background:var(--bar-color,var(--blue))}.class-n{text-align:right;font-weight:700;font-variant-numeric:tabular-nums}.class-note{font-size:10px;color:var(--muted);margin:4px 0 0}
.footnote{font-size:10px;color:var(--muted);margin:8px 1px 0}.error-banner{border:1px solid #8d4b4f;background:#371e27;color:#ffd3d8;padding:7px 10px;border-radius:8px;margin-bottom:9px}.error-banner[hidden]{display:none}
@media(min-width:1500px){.dashboard{grid-template-columns:minmax(0,1.3fr) minmax(340px,.7fr)}.kpi-number{font-size:34px}.kpi{padding:12px 16px}.bin-count{font-size:25px}.class-row{font-size:13px}}
@media(max-width:920px){.bar{padding:8px 14px}main{padding:10px 14px}.dashboard{grid-template-columns:minmax(0,1fr) minmax(310px,.95fr)}.kpi{padding:9px 10px}.kpi-number{font-size:27px}.kpi .meta{font-size:10px}}
@media(max-width:720px){.dashboard{grid-template-columns:1fr}.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.section-top{align-items:flex-start;flex-wrap:wrap}.video-frame{height:auto;aspect-ratio:4/3}.right-stack{gap:10px}.brand{font-size:18px}.kpi{padding:10px 12px}.card-head{padding:10px 12px}.header-right .badge{font-size:10px}}
@media(max-width:410px){.header-right .badge:first-child{display:none}.section-top{margin-bottom:9px}.download{font-size:11px}.kpi-number{font-size:26px}.bin{padding:8px}}
@media (min-width:721px) and (max-height:730px){.bar{min-height:43px;padding-top:6px;padding-bottom:6px}.logo{width:27px;height:27px}main{padding-top:8px}.section-top{margin-bottom:7px}.kpis{margin-bottom:8px}.kpi{padding:8px 12px}.kpi-number{font-size:26px}.right-stack{gap:7px}.lcd-card,.bins-card,.category-card{padding:8px 10px}.card-title{margin-bottom:5px}.bin{padding:6px 8px}.bin-count{font-size:21px}.class-row{padding:4px 0}.video-frame{height:clamp(225px,calc(100vh - 265px),450px)}}
</style>
</head>
<body>
<header><div class="bar">
  <a class="brand" href="/" aria-label="EcoSort AI, accueil"><div class="logo" aria-hidden="true">E</div>EcoSort <span>AI</span></a>
  <div class="header-right"><div class="badge neutral" id="connection"><span class="dot"></span><span>Connexion…</span></div><div class="badge neutral" id="system-badge"><span class="dot"></span><span>Système —</span></div></div>
</div></header>
<main>
  <div class="section-top">
    <div><p class="overline">Raspberry Pi · Vision embarquée</p><h1>Tableau de bord de tri</h1></div>
    <a class="download" href="/api/statistiques.xlsx" download>↓ Exporter Excel</a>
  </div>
  <div id="error-banner" class="error-banner" hidden>Connexion interrompue. Les dernières valeurs affichées peuvent être anciennes.</div>
  <section class="kpis" aria-label="Statistiques de la session">
    <article class="card kpi highlight"><div class="label">Décisions de tri</div><div class="kpi-number" id="total">—</div><div class="meta" id="session">Depuis le démarrage</div></article>
    <article class="card kpi"><div class="label">Vers bacs dédiés</div><div class="kpi-number" id="dedicated">—</div><div class="meta">Plastique, organique, papier</div></article>
    <article class="card kpi"><div class="label">Vers le bac rejet</div><div class="kpi-number" id="rejected">—</div><div class="meta" id="reject-rate">— des décisions</div></article>
    <article class="card kpi"><div class="label">Confiance moyenne IA</div><div class="kpi-number" id="avg-conf">—</div><div class="meta">Prédictions reconnues</div></article>
  </section>
  <div class="dashboard">
    <section class="card camera-card">
      <div class="card-head"><div><h2>Caméra en direct</h2><p>Flux USB annoté par le système</p></div><div id="video-badge" class="badge neutral"><span class="dot"></span><span>En attente</span></div></div>
      <div class="video-frame"><img id="stream" src="/video_feed" alt="Flux vidéo EcoSort avec zone de détection"><div id="waiting" class="waiting">En attente des premières images…</div></div>
      <div class="video-foot"><span>FPS : <strong id="fps">—</strong></span><span>Distance : <strong id="distance">—</strong></span><span id="roi">ROI : —</span><span>IA : <strong id="ai">—</strong></span></div>
    </section>
    <div class="right-stack">
      <section class="card lcd-card">
        <div class="lcd-heading"><h2>État du LCD 16 × 2</h2><div id="lcd-badge" class="badge neutral">En attente</div></div>
        <div class="lcd-screen" id="lcd-text">—</div>
      </section>
      <section class="card bins-card" aria-labelledby="bins-title">
        <div class="card-title"><h2 id="bins-title">Répartition par bac</h2><small>Consignes d’orientation</small></div>
        <div class="bins" id="bins"></div>
      </section>
      <section class="card category-card">
        <div class="card-title"><h2>Déchets par catégorie</h2><small>Décisions de tri</small></div>
        <div id="classes"></div>
        <p class="class-note">Inconnu regroupe aussi le verre, le métal, les mélanges et les autres classes.</p>
      </section>
    </div>
  </div>
  <p class="footnote">Compteurs de la session · Excel : historique sauvegardé de toutes les sessions.</p>
</main>
<script>
"use strict";
const $=id=>document.getElementById(id);
const colors={plastic:"#79b8fa",organic:"#41dfb3",paper:"#f8c970",reject:"#f58d92",unknown:"#f58d92"};
const pct=(n,t)=>t>0?100*n/t:0;
const fmt=(n,dec=0)=>n==null||!Number.isFinite(Number(n))?"—":Number(n).toLocaleString("fr-FR",{maximumFractionDigits:dec,minimumFractionDigits:dec});
const set=(id,value)=>{$(id).textContent=value;};
const node=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;};
function badge(id,label,kind){const e=$(id);e.className="badge "+kind;const d=node("span","dot");e.replaceChildren(d,document.createTextNode(label));}
function render(data){
  const t=data.telemetry, active=data.active, total=data.total;
  const fresh=data.measurement_age!==null&&data.measurement_age<=data.stale_after&&!data.stopped;
  const goodCamera=t.camera==="ok"&&data.frame_age!==null&&data.frame_age<=data.stale_after&&!data.stopped;
  badge("connection","Serveur connecté","ok");
  badge("system-badge",data.stopped?"Programme arrêté":active?"Système ON":"Système OFF",data.stopped?"bad":active?"ok":"neutral");
  $("error-banner").hidden=true;
  set("total",fmt(total));set("session","Depuis "+data.started_at);
  set("dedicated",fmt(data.dedicated));set("rejected",fmt(data.rejected));
  set("reject-rate",fmt(pct(data.rejected,total),1)+" % des décisions");
  set("avg-conf",data.avg_confidence===null?"—":fmt(data.avg_confidence*100,1)+" %");
  badge("video-badge",goodCamera?"En direct":data.stopped?"Arrêté":"En attente",goodCamera?"ok":data.stopped?"bad":"warn");
  $("waiting").hidden=goodCamera;
  if(!goodCamera)set("waiting",data.stopped?"Flux arrêté : consulter le terminal.":"En attente d’une nouvelle image…");
  set("fps",goodCamera&&t.fps!==null?fmt(t.fps,1):"—");
  set("distance",fresh&&t.distance!==null?fmt(t.distance,1)+" cm":"—");
  set("roi",data.roi_enabled?"ROI activée":"ROI désactivée");
  set("ai",data.stopped?"Arrêtée":active?(t.ai==="OFF"?"En attente":t.ai):"OFF");
  const lcdLabels={ok:"Écriture OK",error:"Erreur",disabled:"Désactivé",ready:"Initialisé"};
  badge("lcd-badge",lcdLabels[t.lcd]||"Non disponible",t.lcd==="ok"?"ok":t.lcd==="error"?"bad":"neutral");
  set("lcd-text",t.lcd_lines?t.lcd_lines.join("\n"):"—");

  $("bins").replaceChildren(...data.bins.map(b=>{
    const box=node("article","bin");box.style.setProperty("--bin-color",colors[b.key]||"#a4b5c7");
    const top=node("div","bin-line");top.append(node("span","swatch"),node("span","",b.label));
    const value=node("div","bin-value");
    value.append(node("div","bin-count",fmt(b.count)),node("div","bin-meta",fmt(pct(b.count,total),1)+" % · "+(b.angle===null?"—":fmt(b.angle)+"°")));
    const meter=node("div","meter");const bar=node("span");bar.style.width=pct(b.count,total)+"%";meter.append(bar);
    box.append(top,value,meter);return box;
  }));
  // Regrouper les classes uniquement pour la visualisation.
  // Les detections, les orientations, le LCD et les compteurs bruts restent inchanges.
  const groups=[
    {key:"plastic",label:"Plastique",count:0},
    {key:"organic",label:"Organique",count:0},
    {key:"paper",label:"Papier",count:0},
    {key:"unknown",label:"Inconnu",count:0}
  ];
  const index=new Map(groups.map(g=>[g.key,g]));
  for(const c of data.classes){
    const g=index.get(c.key)||index.get("unknown");
    g.count+=c.count;
  }
  $("classes").replaceChildren(...groups.map(c=>{
    const r=node("div","class-row");r.style.setProperty("--bar-color",colors[c.key]);
    const m=node("div","meter");const b=node("span");b.style.width=pct(c.count,total)+"%";m.append(b);
    r.append(node("span","class-name",c.label),m,node("span","class-n",fmt(c.count)));return r;
  }));
}
$("stream").addEventListener("error",()=>{
  setTimeout(()=>{$("stream").src="/video_feed?t="+Date.now();},2000);
});
async function poll(){
 const controller=new AbortController();
 const timeout=setTimeout(()=>controller.abort(),3500);
 try{const res=await fetch("/api/status",{cache:"no-store",signal:controller.signal});if(!res.ok)throw Error("HTTP "+res.status);render(await res.json());}
 catch(err){badge("connection","Serveur indisponible","bad");badge("system-badge","État inconnu","warn");$("error-banner").hidden=false;}
 finally{clearTimeout(timeout);setTimeout(poll,1000);}
}
poll();
</script>
</body>
</html>
"""


@app.route("/")
def index():
    return Response(
        DASHBOARD_HTML,
        mimetype="text/html",
        headers={"Cache-Control": "no-store"}
    )


@app.route("/video_feed")
def video_feed():
    # Le generateur MJPEG d'origine est conserve.
    return Response(
        video(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store"}
    )


@app.route("/api/status")
def api_status():
    reponse = jsonify(web_snapshot())
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


@app.route("/api/statistiques.xlsx")
def exporter_statistiques():
    # Construire la derniere version au moment du telechargement :
    # toutes les detections, meme apres plusieurs redemarrages.
    try:
        with verrou_excel:
            cible = _construire_excel_sous_verrou()
            contenu = cible.read_bytes()
    except Exception as erreur:
        print(f"Erreur export Excel : {erreur}", flush=True)
        return Response(
            "Impossible de generer l'historique Excel.",
            status=500,
            content_type="text/plain; charset=utf-8"
        )

    return Response(
        contenu,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="ecosort_detections.xlsx"',
            "Cache-Control": "no-store"
        }
    )



# ==========================================
# 18. DEMARRAGE DU SYSTEME
# ==========================================

if __name__ == "__main__":

    worker = None

    thread_interrupteur = None
    thread_excel = None

    try:

        # Recuperer le journal existant et les anciennes detections.
        initialiser_csv()
        actualiser_excel()
        print("Historique Excel :", chemin_excel(), flush=True)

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

        # Synchronisation du fichier Excel sans bloquer les moteurs.
        thread_excel = threading.Thread(
            target=actualiser_excel_en_arriere_plan,
            daemon=True
        )
        thread_excel.start()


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

        # Derniere mise a jour Excel apres l'arret du traitement.
        if thread_excel is not None:
            evenement_excel.set()
            thread_excel.join()
            try:
                actualiser_excel()
            except Exception as erreur:
                print(f"Erreur sauvegarde Excel finale : {erreur}", flush=True)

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
