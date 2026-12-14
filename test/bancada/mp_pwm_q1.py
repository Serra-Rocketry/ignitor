# PWM no gate do Q1 (GPIO33) para medir com osciloscopio (ESP32). Sem radio.
#
# Rele (GPIO32, ativo em baixo) e Q2 (GPIO13) ficam desligados.
# Uso: mpremote connect COM5 run test/bancada/mp_pwm_q1.py

import utime
from machine import Pin, PWM, WDT

Pin(32, Pin.OUT, value=1)
Pin(13, Pin.OUT, value=0)

FREQ_HZ = 1000
DUTY_PCT = 50
DURACAO_MS = 30 * 60 * 1000

wdt = WDT(timeout=8000)
pwm = PWM(Pin(33), freq=FREQ_HZ, duty_u16=DUTY_PCT * 65535 // 100)
print("[Q1] PWM no GPIO33: {} Hz, {}% de duty. Ctrl-C encerra.".format(FREQ_HZ, DUTY_PCT))
inicio = utime.ticks_ms()
try:
    while utime.ticks_diff(utime.ticks_ms(), inicio) < DURACAO_MS:
        wdt.feed()
        utime.sleep_ms(500)
finally:
    pwm.deinit()
    Pin(33, Pin.OUT, value=0)
    print("[Q1] gate desligado.")
