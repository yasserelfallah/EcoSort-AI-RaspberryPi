from gpiozero import Servo
from time import sleep

tapis = Servo(12, initial_value=0)

try:
    tapis.value = -0.3
    print("Tapis roulant en marche")

    while True:
        sleep(1)

except KeyboardInterrupt:
    print("Arret du tapis")

finally:
    tapis.value = 0
    sleep(0.5)
    tapis.close()
