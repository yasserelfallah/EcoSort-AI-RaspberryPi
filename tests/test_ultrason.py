from gpiozero import DistanceSensor
from time import sleep

capteur = DistanceSensor(
    echo=24,
    trigger=23,
    max_distance=2
)

try:
    while True:
        distance = capteur.distance * 100

        print(f"Distance : {distance:.2f} cm")

        if distance <= 18:
            print("Objet detecte")
        else:
            print("Aucun objet")

        sleep(0.5)

except KeyboardInterrupt:
    print("Fin du test")

finally:
    capteur.close()
