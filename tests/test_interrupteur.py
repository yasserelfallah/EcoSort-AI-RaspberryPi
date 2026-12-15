from gpiozero import Button, Servo
from time import sleep

interrupteur = Button(17, pull_up=True)
tapis = Servo(12, initial_value=0)

try:
    while True:
        if interrupteur.is_pressed:
            tapis.value = -0.3
            print("Tapis ON")
        else:
            tapis.value = 0
            print("Tapis OFF")

        sleep(0.2)

except KeyboardInterrupt:
    print("Fin du test")

finally:
    tapis.value = 0
    sleep(0.5)
    tapis.close()
    interrupteur.close()
