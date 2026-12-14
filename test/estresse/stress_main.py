"""Teste de estresse LoRa para as estacoes ESP32 (gravado como main.py na placa).

Papel e driver vem de stress_cfg.py:
    ROLE = "A"          # A = comando (envia PING), B = ignicao (responde PONG)
    USE_SX127X = False  # True = biblioteca sx127x.py, False = driver nativo

NAO aciona o rele: o GPIO32 e preso no nivel inativo e Q1/Q2 ficam em 0.
Os drivers reproduzem os de estacao_comando_esp.py e estacao_ignicao_esp.py.
Se existir o arquivo stress.stop, a placa fica ociosa (sem radio e sem watchdog).
"""

from machine import Pin, SPI, WDT, freq, reset, reset_cause
import gc
import os
import sys
import uselect
import utime

# Primeira coisa: rele e gates desligados (rele ativo em baixo -> 1 = desligado).
Pin(32, Pin.OUT, value=1)
Pin(13, Pin.OUT, value=0)
Pin(33, Pin.OUT, value=0)

import stress_cfg

ROLE = stress_cfg.ROLE
USE_LIB = stress_cfg.USE_SX127X
POWER_MAX = getattr(stress_cfg, "POWER_MAX", False)

CAUSAS = {1: "PWRON", 2: "HARD", 3: "WDT", 4: "DEEPSLEEP", 5: "SOFT"}

REG_FIFO, REG_OP_MODE = 0x00, 0x01
REG_FIFO_ADDR_PTR, REG_FIFO_RX_CURRENT = 0x0D, 0x10
REG_IRQ_FLAGS, REG_RX_NB_BYTES = 0x12, 0x13
REG_PKT_SNR, REG_PKT_RSSI = 0x19, 0x1A
REG_PAYLOAD_LENGTH, REG_VERSION = 0x22, 0x42
MODE_LORA, MODE_SLEEP, MODE_STDBY, MODE_TX, MODE_RXC = 0x80, 0, 1, 3, 5
IRQ_RX_DONE, IRQ_CRC, IRQ_TX_DONE = 0x40, 0x20, 0x08

PONG_TIMEOUT_MS = 300
POLL_MS = 5

cs = Pin(4, Pin.OUT, value=1)
rst = Pin(16, Pin.OUT, value=1)
dio0 = Pin(17, Pin.IN)


def criar_spi():
    # Mesmos baudrates da producao: comando 1 MHz, ignicao 250 kHz.
    baud = 1_000_000 if ROLE == "A" else 250_000
    for spi_id in (2, 1):
        try:
            return SPI(spi_id, baudrate=baud, polarity=0, phase=0,
                       sck=Pin(18), mosi=Pin(23), miso=Pin(19))
        except Exception:
            pass
    raise RuntimeError("SPI indisponivel")


spi = None
radio = None  # objeto SX127x quando USE_LIB
backend = "native"
st = {"tx": 0, "rx": 0, "lost": 0, "crc": 0, "lib_drop": 0, "bad": 0,
      "tx_timeout": 0, "late": 0, "rssi_sum": 0.0, "snr_sum": 0.0, "n_sig": 0,
      "max_gap": 0, "reinit": 0, "wifi_tx": 0, "wifi_err": 0}


def wr(reg, val):
    cs.value(0)
    spi.write(bytes([reg | 0x80, val & 0xFF]))
    cs.value(1)


def rd(reg):
    cs.value(0)
    spi.write(bytes([reg & 0x7F]))
    r = spi.read(1)
    cs.value(1)
    return r[0]


def rd_buf(reg, n):
    cs.value(0)
    spi.write(bytes([reg & 0x7F]))
    r = spi.read(n)
    cs.value(1)
    return r


def hw_reset():
    rst.value(0)
    utime.sleep_ms(20)
    rst.value(1)
    utime.sleep_ms(100)


def init_native():
    hw_reset()
    v = rd(REG_VERSION)
    print("[BOOT] REG_VERSION=0x{:02X}".format(v))
    if v != 0x12:
        return False
    wr(REG_OP_MODE, MODE_LORA | MODE_SLEEP)
    utime.sleep_ms(10)
    frf = int((433_000_000 * (1 << 19)) / 32_000_000)
    for reg, val in ((0x06, frf >> 16), (0x07, frf >> 8), (0x08, frf),
                     (0x09, 0x8F), (0x0C, 0x23), (0x1D, 0x72), (0x1E, 0x74),
                     (0x26, 0x04), (0x20, 0x00), (0x21, 0x08), (0x39, 0x12),
                     (0x0E, 0x00), (0x0F, 0x00)):
        wr(reg, val)
    wr(REG_OP_MODE, MODE_LORA | (MODE_RXC if ROLE == "A" else MODE_STDBY))
    utime.sleep_ms(10)
    if ROLE == "B":
        modo_rx()
    return True


def modo_rx():
    # lora_receive_mode() da ignicao, com a limpeza de IRQ e do ponteiro.
    wr(REG_IRQ_FLAGS, 0xFF)
    wr(REG_FIFO_ADDR_PTR, 0x00)
    wr(REG_OP_MODE, MODE_LORA | MODE_RXC)


def legacy_transfer(pin, address, value=0x00):
    resp = bytearray(1)
    pin.value(0)
    spi.write(bytes([address]))
    spi.write_readinto(bytes([value]), resp)
    pin.value(1)
    return resp


def ler_sinal():
    raw = rd(REG_PKT_SNR)
    snr = (raw - 256 if raw > 127 else raw) / 4
    rssi = -164 + rd(REG_PKT_RSSI) + (snr if snr < 0 else 0)
    return rssi, snr


def init_lib():
    global radio
    from sx127x import SX127x
    params = {
        "frequency": 433000000, "tx_power_level": 17,
        "signal_bandwidth": 125000, "spreading_factor": 7, "coding_rate": 5,
        "preamble_length": 8, "implicitHeader": False, "sync_word": 0x12,
        "enable_CRC": True,
    }
    r = SX127x(parameters=params)
    r.pin_ss = cs
    r.pin_RxDone = None
    r.transfer = legacy_transfer
    r.init()

    # Observa as flags sem mudar o comportamento da biblioteca. A biblioteca so
    # aceita irqFlags == 0x40; qualquer outro valor com RX_DONE e descartado.
    original = r.getIrqFlags

    def observar():
        f = original()
        if f & IRQ_RX_DONE:
            if f & IRQ_CRC:
                st["crc"] += 1
            elif f != IRQ_RX_DONE:
                st["lib_drop"] += 1
                print("[LIB_DROP] irq=0x{:02X}".format(f))
        return f

    r.getIrqFlags = observar
    radio = r


def init_radio():
    global backend
    if USE_LIB:
        try:
            # Producao nao pulsa RESET antes da lib; aqui pulsa para zerar
            # o estado deixado pela fase anterior.
            hw_reset()
            init_lib()
            backend = "sx127x"
            return True
        except Exception as exc:
            print("[WARN] sx127x falhou ({}); fallback nativo.".format(exc))
    backend = "native"
    return init_native()


def enviar(msg):
    st["tx"] += 1
    if backend == "sx127x":
        radio.println(msg)  # igual a producao: sem timeout (o WDT cobre travamento)
        return
    data = msg.encode()
    wr(REG_OP_MODE, MODE_LORA | MODE_STDBY)
    if ROLE == "B":
        utime.sleep_ms(5)
    wr(REG_FIFO_ADDR_PTR, 0x00)
    if ROLE == "A":
        wr(REG_PAYLOAD_LENGTH, len(data))
        cs.value(0)
        spi.write(bytes([REG_FIFO | 0x80]))
        spi.write(data)
        cs.value(1)
        wr(REG_IRQ_FLAGS, 0xFF)
    else:
        for b in data:
            wr(REG_FIFO, b)
        wr(REG_PAYLOAD_LENGTH, len(data))
    wr(REG_OP_MODE, MODE_LORA | MODE_TX)
    t0 = utime.ticks_ms()
    while not rd(REG_IRQ_FLAGS) & IRQ_TX_DONE:
        if utime.ticks_diff(utime.ticks_ms(), t0) >= 300:
            st["tx_timeout"] += 1
            print("[TX_TIMEOUT]")
            break
        utime.sleep_ms(1)
    wr(REG_IRQ_FLAGS, 0xFF)
    if ROLE == "A":
        wr(REG_OP_MODE, MODE_LORA | MODE_RXC)
    else:
        modo_rx()


def receber():
    """Devolve (texto, rssi, snr) ou None."""
    if backend == "sx127x":
        if not radio.receivedPacket():
            return None
        data = radio.read_payload()
    else:
        f = rd(REG_IRQ_FLAGS)
        if not f & IRQ_RX_DONE:
            return None
        wr(REG_IRQ_FLAGS, 0xFF)
        if f & IRQ_CRC:
            st["crc"] += 1
            return None
        n = rd(REG_RX_NB_BYTES)
        addr = rd(REG_FIFO_RX_CURRENT)
        if n == 0:
            st["bad"] += 1
            return None
        wr(REG_FIFO_ADDR_PTR, addr)
        data = rd_buf(REG_FIFO, n)
    rssi, snr = ler_sinal()
    try:
        texto = bytes(data).decode().strip()
    except Exception:
        st["bad"] += 1
        return None
    return texto, rssi, snr


def parse(texto, tipo):
    partes = texto.split()
    if len(partes) == 2 and partes[0] == tipo:
        try:
            return int(partes[1])
        except ValueError:
            pass
    return None


ultimo_pacote = None


def contabilizar(rssi, snr):
    global ultimo_pacote
    agora = utime.ticks_ms()
    if ultimo_pacote is not None:
        gap = utime.ticks_diff(agora, ultimo_pacote)
        if gap > st["max_gap"]:
            st["max_gap"] = gap
        if gap > 1000:
            print("[SILENCIO] {} ms sem pacote".format(gap))
    ultimo_pacote = agora
    st["rx"] += 1
    st["rssi_sum"] += rssi
    st["snr_sum"] += snr
    st["n_sig"] += 1


def resumo():
    n = st["n_sig"] or 1
    print("[RESUMO] uptime={} role={} drv={} tx={} rx={} lost={} crc={} lib_drop={} "
          "bad={} tx_timeout={} late={} rssi={:.1f} snr={:.2f} max_gap={} reinit={} "
          "free={} wifi_tx={} wifi_err={}".format(
              utime.ticks_ms(), ROLE, backend, st["tx"], st["rx"], st["lost"],
              st["crc"], st["lib_drop"], st["bad"], st["tx_timeout"], st["late"],
              st["rssi_sum"] / n, st["snr_sum"] / n, st["max_gap"], st["reinit"],
              gc.mem_free(), st["wifi_tx"], st["wifi_err"]))


BROADCAST = b"\xff" * 6
CARGA_WIFI = b"\x55" * 250
esp_now = None
ble = None
leds = []


def ligar_consumo_maximo():
    """CPU a 240 MHz, Wi-Fi transmitindo (ESP-NOW), BLE anunciando e LEDs acesos.

    Rele (32), Q1/Q2 (13/33) e buzzer (14) continuam desligados.
    """
    global esp_now, ble
    freq(240_000_000)
    for pino in (2, 25, 12) + ((26,) if ROLE == "A" else ()):
        leds.append(Pin(pino, Pin.OUT, value=1))
    import network
    import espnow
    import bluetooth
    sta = network.WLAN(network.STA_IF)
    sta.active(True)
    sta.config(pm=network.WLAN.PM_NONE, txpower=20)
    esp_now = espnow.ESPNow()
    esp_now.active(True)
    esp_now.add_peer(BROADCAST)
    ble = bluetooth.BLE()
    ble.active(True)
    ble.gap_advertise(20_000, b"\x02\x01\x06\x07\x09stress", connectable=False)
    print("[POWER] cpu={} MHz wifi_txpower={} ble=on leds=on".format(
        freq() // 1_000_000, sta.config("txpower")))


def ocupar(ms):
    """Substitui o sleep: mesma cadencia de polling, sem deixar a CPU ociosa."""
    if not POWER_MAX:
        utime.sleep_ms(ms)
        return
    try:
        esp_now.send(BROADCAST, CARGA_WIFI, False)
        st["wifi_tx"] += 1
    except OSError:
        st["wifi_err"] += 1
    t0 = utime.ticks_ms()
    x = 1.0001
    while utime.ticks_diff(utime.ticks_ms(), t0) < ms:
        x = (x * x) % 97.0 + 1.0001


def parar_pedido(poll):
    if poll.poll(0):
        return sys.stdin.readline().strip() == "STOP"
    return False


def executar():
    global spi
    print("[BOOT] STRESS role={} lib={} reset_cause={} ({}) uptime={}".format(
        ROLE, USE_LIB, reset_cause(), CAUSAS.get(reset_cause(), "?"), utime.ticks_ms()))
    spi = criar_spi()
    wdt = WDT(timeout=8000)
    while not init_radio():
        print("[ERRO] radio nao detectado; nova tentativa em 2 s")
        wdt.feed()
        utime.sleep_ms(2000)
    print("[BOOT] radio OK backend={}".format(backend))
    if POWER_MAX:
        wdt.feed()
        ligar_consumo_maximo()

    poll = uselect.poll()
    poll.register(sys.stdin, uselect.POLLIN)
    t_resumo = utime.ticks_ms()
    seq = 0
    esperado = None  # B: proximo seq esperado
    pendente = False
    t_envio = 0

    while True:
        wdt.feed()
        agora = utime.ticks_ms()

        if ROLE == "A" and not pendente:
            seq += 1
            enviar("PING {}".format(seq))
            t_envio = utime.ticks_ms()
            pendente = True

        pacote = receber()
        if pacote:
            texto, rssi, snr = pacote
            if ROLE == "A":
                n = parse(texto, "PONG")
                if n is None:
                    st["bad"] += 1
                    print("[RUIM] {!r}".format(texto))
                else:
                    contabilizar(rssi, snr)
                    if n == seq and pendente:
                        pendente = False
                    else:
                        st["late"] += 1
            else:
                n = parse(texto, "PING")
                if n is None:
                    st["bad"] += 1
                    print("[RUIM] {!r}".format(texto))
                else:
                    contabilizar(rssi, snr)
                    # seq menor que o esperado = o no A reiniciou
                    if esperado is not None and n > esperado:
                        st["lost"] += n - esperado
                    esperado = n + 1
                    enviar("PONG {}".format(n))

        if ROLE == "A" and pendente and utime.ticks_diff(utime.ticks_ms(), t_envio) >= PONG_TIMEOUT_MS:
            st["lost"] += 1
            pendente = False

        if utime.ticks_diff(agora, t_resumo) >= 10_000:
            t_resumo = agora
            resumo()
            v = rd(REG_VERSION)
            if v != 0x12:
                print("[ERRO] REG_VERSION=0x{:02X}; reinicializando radio".format(v))
                st["reinit"] += 1
                init_radio()

        if parar_pedido(poll):
            resumo()
            with open("stress.stop", "w") as f:
                f.write("1")
            print("[STOP] parando")
            utime.sleep_ms(200)
            reset()

        ocupar(POLL_MS)


if "stress.stop" in os.listdir():
    print("[STRESS] ocioso (stress.stop presente). Rele desligado.")
else:
    executar()
