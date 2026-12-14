# Pulsos no gate do Q1 (GATE_2 = GPIO33) para medir com osciloscopio (ESP32).
#
# O rele (GPIO32, ativo em baixo) e o Q2 (GPIO13) ficam desligados o tempo todo,
# entao o laco do ignitor continua aberto. Para ver o dreno chavear, use uma
# carga dummy entre uma fonte e o dreno do Q1. NUNCA com ignitor conectado.
#
# Uso: mpremote connect COM5 run test/bancada/mp_osciloscopio_q1.py

import utime
from machine import Pin, WDT

Pin(32, Pin.OUT, value=1)
Pin(13, Pin.OUT, value=0)
gate_q1 = Pin(33, Pin.OUT, value=0)

LIGADO_MS = 100
DESLIGADO_MS = 900
DURACAO_MS = 10 * 60 * 1000

wdt = WDT(timeout=8000)
inicio = utime.ticks_ms()
print("[Q1] GPIO33: {} ms ligado / {} ms desligado. Ctrl-C encerra.".format(
    LIGADO_MS, DESLIGADO_MS))
try:
    while utime.ticks_diff(utime.ticks_ms(), inicio) < DURACAO_MS:
        wdt.feed()
        gate_q1.value(1)
        utime.sleep_ms(LIGADO_MS)
        gate_q1.value(0)
        utime.sleep_ms(DESLIGADO_MS)
finally:
    gate_q1.value(0)
    print("[Q1] gate desligado.")
