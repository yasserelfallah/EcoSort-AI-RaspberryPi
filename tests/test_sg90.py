from gpiozero import AngularServo
from time import sleep

servo = AngularServo(
    13,
    min_angle=180,
    max_angle=0,
    min_pulse_width=0.0008,
    max_pulse_width=0.0022,
    initial_angle=20
)

try:
    while True:
        for angle in [5, 35, 65, 85]:
            servo.angle = angle
            print(f"Angle : {angle} degres")
            sleep(3)

except KeyboardInterrupt:
    print("Fin du test")

finally:
    servo.close()
