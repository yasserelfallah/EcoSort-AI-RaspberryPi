from RPLCD.i2c import CharLCD
from time import sleep

lcd = CharLCD(
    'PCF8574',
    address=0x27,
    port=1,
    cols=16,
    rows=2
)

lcd.clear()
lcd.backlight_enabled = True

try:
    lcd.write_string("hala madrid")
    lcd.cursor_pos = (1, 0)
    lcd.write_string("visca barca")

    while True:
        sleep(1)

except KeyboardInterrupt:
    lcd.clear()
    lcd.close()
