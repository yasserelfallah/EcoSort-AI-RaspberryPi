from gpiozero import DigitalInputDevice
from time import sleep

capteur = DigitalInputDevice(17)

try:
    while True:
        if capteur.value == 0:
            print("Objet detecte")
        else:
            print("Aucun objet")

        sleep(0.5)

except KeyboardInterrupt:
    print("Fin du test")

finally:
    capteur.close()
