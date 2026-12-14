# Ativa a cadeia inteira da ignicao por 10 s (ESP32), SEM LoRa.
#
# Ordem de armar (igual ao firmware): Q2 (GATE_1, GPIO13) -> rele (GPIO32,
# ativo em baixo) -> Q1 (GATE_2, GPIO33). Desarme: Q1 -> rele -> Q2.
# Use LED + resistor (330 ohm) no lugar do skib. NUNCA com skib ligado.
#
# Uso: mpremote connect <porta> run test/bancada/mp_ativar_10s.py

import utime
from machine import Pin, WDT

rele = Pin(32, Pin.OUT, value=1)    # 1 = bobina desligada
gate1 = Pin(13, Pin.OUT, value=0)   # Q2: GND do modulo rele
gate2 = Pin(33, Pin.OUT, value=0)   # Q1: chave de saida
buzzer = Pin(14, Pin.OUT, value=0)

ATIVO_MS = 10_000
AVISO_S = 5

wdt = WDT(timeout=8000)


def desarmar():
    gate2.value(0)   # Q1 primeiro: corta a corrente
    rele.value(1)    # depois o rele
    gate1.value(0)   # por ultimo o GND da bobina


try:
    for s in range(AVISO_S, 0, -1):
        print("[ATIVAR] ligando em {} s (skib FORA, LED no lugar)".format(s))
        buzzer.value(1)
        utime.sleep_ms(100)
        buzzer.value(0)
        wdt.feed()
        utime.sleep_ms(900)

    gate1.value(1)
    utime.sleep_ms(300)
    rele.value(0)
    utime.sleep_ms(100)
    gate2.value(1)
    inicio = utime.ticks_ms()
    print("[ATIVAR] Q2 + rele + Q1 LIGADOS por {} s".format(ATIVO_MS // 1000))
    while utime.ticks_diff(utime.ticks_ms(), inicio) < ATIVO_MS:
        wdt.feed()
        utime.sleep_ms(50)
finally:
    desarmar()
    print("[ATIVAR] tudo desligado (Q1 -> rele -> Q2)")
