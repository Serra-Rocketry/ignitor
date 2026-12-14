# Mantem o gate do Q1 (GATE_2 = GPIO33) em nivel alto (3,3 V) fixo (ESP32).
#
# Serve para medir Vgs/Vds com multimetro ou osciloscopio. O rele (GPIO32,
# ativo em baixo) e o Q2 (GPIO13) ficam DESLIGADOS o tempo todo, entao o laco
# do ignitor continua aberto. NUNCA com ignitor conectado.
#
# Termina sozinho em DURACAO_MIN minutos ou com Ctrl-C; no fim o gate volta a 0.
#
# Uso: mpremote connect COM14 run test/bancada/mp_gate_q1_fixo.py

import utime
from machine import Pin, WDT

Pin(32, Pin.OUT, value=1)           # rele desligado
Pin(13, Pin.OUT, value=0)           # Q2 desligado
gate_q1 = Pin(33, Pin.OUT, value=0)

DURACAO_MIN = 30

wdt = WDT(timeout=8000)
inicio = utime.ticks_ms()
gate_q1.value(1)
print("[Q1] GPIO33 em nivel alto fixo por {} min. Ctrl-C encerra.".format(DURACAO_MIN))
try:
    while utime.ticks_diff(utime.ticks_ms(), inicio) < DURACAO_MIN * 60 * 1000:
        wdt.feed()
        utime.sleep_ms(100)
finally:
    gate_q1.value(0)
    print("[Q1] gate desligado.")
