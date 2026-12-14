"""Grava o teste nas duas ESP32, monitora os dois seriais e salva os logs.

Uso:
    python run_stress.py --a COM7 --b COM5 --driver lib --minutes 30
    (--driver lib usa a sx127x so no no B/ignicao; "native" usa o nativo nos dois)
"""

import argparse
import datetime as dt
import pathlib
import subprocess
import sys
import threading
import time

import serial

AQUI = pathlib.Path(__file__).resolve().parent
LOGS = AQUI.parent.parent / "logs"
LEGACY = AQUI.parent.parent / "firmware" / "micropython" / "legacy"
# Estende o watchdog antes de copiar (o firmware em execucao usa WDT de 8 s).
LIBERAR_WDT = ["exec", "from machine import WDT; WDT(timeout=600000)"]


def agora():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def mpremote(porta, *args):
    cmd = [sys.executable, "-m", "mpremote", "connect", porta, "resume", *LIBERAR_WDT, *args]
    for tentativa in range(3):
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=240)
        if r.returncode == 0:
            return r.stdout
        time.sleep(3)
    raise SystemExit("mpremote falhou em {}: {}".format(porta, (r.stdout + r.stderr)[-800:]))


def gravar(porta, papel, usa_lib, maximo, scratch):
    cfg = scratch / "stress_cfg_{}.py".format(papel)
    cfg.write_text('ROLE = "{}"\nUSE_SX127X = {}\nPOWER_MAX = {}\n'.format(papel, usa_lib, maximo))
    mpremote(
        porta,
        "cp", str(LEGACY / "sx127x.py"), ":sx127x.py", "+",
        "cp", str(LEGACY / "config_lora.py"), ":config_lora.py", "+",
        "cp", str(cfg), ":stress_cfg.py", "+",
        "cp", str(AQUI / "stress_main.py"), ":main.py", "+",
        "exec", "import os\nif 'stress.stop' in os.listdir(): os.remove('stress.stop')",
    )
    print(agora(), "gravado", porta, papel, "lib" if usa_lib else "nativo")


def resetar(ser):
    ser.dtr = False
    ser.rts = True  # EN em nivel baixo
    time.sleep(0.2)
    ser.rts = False


def abrir(porta):
    ser = serial.Serial()
    ser.port, ser.baudrate, ser.timeout = porta, 115200, 0.2
    ser.dtr = False
    ser.rts = False
    ser.open()
    return ser


class Monitor(threading.Thread):
    def __init__(self, porta, papel, arquivo, eventos, parar):
        super().__init__(daemon=True)
        self.porta, self.papel, self.eventos, self.parar = porta, papel, eventos, parar
        self.arq = open(arquivo, "w", encoding="utf-8")
        self.ser = abrir(porta)

    def log(self, texto, evento=False):
        linha = "{} {}".format(agora(), texto)
        self.arq.write(linha + "\n")
        self.arq.flush()
        if evento:
            self.eventos.write("{} {} {}\n".format(agora(), self.papel, texto))
            self.eventos.flush()

    def run(self):
        buf = b""
        ultima = time.time()
        mudo = False
        while not self.parar.is_set():
            try:
                if self.ser is None:
                    self.ser = abrir(self.porta)
                    self.log("[HOST] porta reconectada", True)
                dados = self.ser.read(4096)
            except (serial.SerialException, OSError) as exc:
                if self.ser is not None:
                    self.log("[HOST] porta desconectada: {}".format(exc), True)
                    try:
                        self.ser.close()
                    except Exception:
                        pass
                    self.ser = None
                time.sleep(1)
                continue
            if dados:
                ultima, mudo = time.time(), False
                buf += dados
                while b"\n" in buf:
                    bruto, buf = buf.split(b"\n", 1)
                    t = bruto.decode("utf-8", "replace").strip()
                    if t.startswith("[Memory"):
                        continue
                    chave = ("rst:", "[BOOT] STRESS", "Traceback", "Guru", "Brownout",
                             "task_wdt", "[ERRO]", "[POWER]", "[WARN]", "porta")
                    self.log(t, any(k in t for k in chave))
            elif time.time() - ultima > 25 and not mudo:
                mudo = True
                self.log("[HOST] serial mudo ha mais de 25 s", True)

    def enviar(self, texto):
        if self.ser:
            self.ser.write(texto.encode())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--a", required=True)
    p.add_argument("--b", required=True)
    p.add_argument("--driver", choices=("lib", "native"), required=True)
    p.add_argument("--minutes", type=float, required=True)
    p.add_argument("--max-power", action="store_true")
    p.add_argument("--scratch", default=str(LOGS))
    args = p.parse_args()

    LOGS.mkdir(exist_ok=True)
    scratch = pathlib.Path(args.scratch)
    gravar(args.b, "B", args.driver == "lib", args.max_power, scratch)
    gravar(args.a, "A", False, args.max_power, scratch)

    carimbo = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    base = "{}_{}{}".format(carimbo, args.driver, "_maxpower" if args.max_power else "")
    eventos = open(LOGS / (base + "_eventos.log"), "w", encoding="utf-8")
    parar = threading.Event()
    mons = [Monitor(args.b, "B", LOGS / (base + "_B_ignicao.log"), eventos, parar),
            Monitor(args.a, "A", LOGS / (base + "_A_comando.log"), eventos, parar)]
    for m in mons:  # B primeiro, para ja estar ouvindo
        resetar(m.ser)
        m.start()
        time.sleep(3)
    print(agora(), "monitorando", base, flush=True)

    fim = time.time() + args.minutes * 60
    while time.time() < fim:
        time.sleep(5)
    for m in reversed(mons):
        m.enviar("STOP\n")
        time.sleep(3)
    parar.set()
    for m in mons:
        m.join(5)
        if m.ser:
            m.ser.close()
    print(agora(), "fim", base)


if __name__ == "__main__":
    main()
