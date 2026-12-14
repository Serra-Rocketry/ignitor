"""Simula as duas estacoes no PC: relogio virtual e radio half-duplex.

Os firmwares rodam sem alteracao. Cada estacao e uma thread; so uma executa
por vez e o relogio so anda quando todas dormem. O SX1278 falso entrega um
quadro apenas a quem ficou em RX durante todo o tempo no ar.
"""

import importlib.util
import math
import sys
import threading
import types
from pathlib import Path

import pytest

MICROPYTHON = Path(__file__).resolve().parents[1] / "firmware" / "micropython"

Q1, RELE, BOTAO, CS = 33, 32, 27, 4
RX, TX = 0x85, 0x83


class Fim(BaseException):
    pass


def tempo_no_ar_ms(tamanho):
    """SF7, BW 125 kHz, CR 4/5, preambulo 8, header explicito e CRC."""
    simbolos = 8 + math.ceil((8 * tamanho - 28 + 44) / 28) * 5
    return int((12.25 + simbolos) * 1.024) + 1


class Radio:
    def __init__(self, sim):
        self.sim = sim
        self.ligado = True
        self.reset()

    def reset(self):
        self.reg = {0x01: 0x09, 0x42: 0x12, 0x12: 0}  # FSK standby, como o chip
        self.fifo = bytearray(256)
        self.desde_rx = None

    def ler(self, endereco):
        return self.reg.get(endereco, 0)

    def ler_fifo(self, quantidade):
        inicio = self.reg.get(0x0D, 0)
        return bytes(self.fifo[inicio:inicio + quantidade])

    def escrever(self, endereco, dados):
        if endereco == 0x00:
            inicio = self.reg.get(0x0D, 0)
            self.fifo[inicio:inicio + len(dados)] = dados
            self.reg[0x0D] = inicio + len(dados)
        elif endereco == 0x12:
            self.reg[0x12] = self.reg.get(0x12, 0) & ~dados[0]
        else:
            self.reg[endereco] = dados[0]
            if endereco == 0x01:
                self._modo(dados[0])

    def _modo(self, valor):
        self.desde_rx = self.sim.agora if valor == RX else None
        if valor == TX:
            quadro = bytes(self.fifo[:self.reg[0x22]])
            self.sim.no_ar.append((self.sim.agora, tempo_no_ar_ms(len(quadro)), self, quadro))

    def entregar(self, inicio, quadro):
        if self.desde_rx is None or self.desde_rx > inicio or not self.ligado:
            return
        self.fifo[: len(quadro)] = quadro
        self.reg.update({0x10: 0, 0x13: len(quadro), 0x12: self.reg.get(0x12, 0) | 0x40})


class Estacao:
    def __init__(self, sim, arquivo):
        self.sim = sim
        self.pinos = {}
        self.eventos = []  # (t, pino, valor)
        self.log = []
        self.radio = Radio(sim)
        self.endereco = None
        self.parar = False
        self.acorda = sim.agora
        self.vez = threading.Semaphore(0)
        self.modulo = self._carregar(arquivo)
        # Botao solto antes do boot; o nivel depende de BUTTON_ACTIVE_HIGH.
        self.ativo = int(getattr(self.modulo, "BUTTON_ACTIVE_HIGH", False))
        self.pinos[BOTAO] = 1 - self.ativo
        self.thread = threading.Thread(target=self._rodar, daemon=True)
        self.thread.start()
        sim.estacoes.append(self)

    def _machine(self):
        estacao = self

        class Pin:
            IN, OUT, PULL_UP = 0, 1, 2

            def __init__(self, numero, modo=None, pull=None, value=None):
                self.numero = numero
                estacao.pinos.setdefault(numero, 1 if pull == 2 else 0)
                if value is not None:
                    self.value(value)

            def value(self, valor=None):
                if valor is None:
                    return estacao.pinos[self.numero]
                valor = int(bool(valor))
                if estacao.pinos.get(self.numero) != valor:
                    estacao.eventos.append((estacao.sim.agora, self.numero, valor))
                estacao.pinos[self.numero] = valor
                if self.numero == CS and valor:
                    estacao.endereco = None

            def init(self, *args, **kwargs):
                pass

        class SPI:
            def __init__(self, *args, **kwargs):
                pass

            def write(self, dados):
                if estacao.endereco is None:
                    estacao.endereco, dados = dados[0], dados[1:]
                if dados and estacao.endereco & 0x80:
                    estacao.radio.escrever(estacao.endereco & 0x7F, bytes(dados))

            def read(self, quantidade):
                if estacao.endereco == 0:
                    return estacao.radio.ler_fifo(quantidade)
                return bytes([estacao.radio.ler(estacao.endereco)])

        class Nada:
            ONE_SHOT = 0

            def __init__(self, *args, **kwargs):
                pass

            def __getattr__(self, nome):
                return lambda *args, **kwargs: []

        class I2C(Nada):
            def scan(self):
                return [0x3C]

        return types.SimpleNamespace(Pin=Pin, SPI=SPI, I2C=I2C, WDT=Nada, PWM=Nada, Timer=Nada)

    def _carregar(self, arquivo):
        estacao = self

        class OLED:
            def __init__(self, *args):
                self.buffer = bytearray(1024)

            def fill(self, cor):
                pass

            def text(self, *args):
                pass

            def show(self):
                estacao.sim.sleep_ms(100)  # 1 KB a 100 kHz

        sys.modules["machine"] = self._machine()
        sys.modules["ssd1306"] = types.SimpleNamespace(SSD1306_I2C=OLED)
        spec = importlib.util.spec_from_file_location(
            "sim_{}_{}".format(arquivo, id(self)), MICROPYTHON / (arquivo + ".py")
        )
        modulo = importlib.util.module_from_spec(spec)
        modulo.print = lambda *args: estacao.log.append(" ".join(map(str, args)))
        spec.loader.exec_module(modulo)
        return modulo

    def _rodar(self):
        self.vez.acquire()
        try:
            if hasattr(self.modulo, "CommandStation"):
                self.modulo.CommandStation().run()
            else:
                self.modulo.executar()
        except Fim:
            pass
        finally:
            self.sim.devolvido.release()

    def botao(self, apertado):
        self.pinos[BOTAO] = self.ativo if apertado else 1 - self.ativo

    def mudancas(self, pino, valor):
        return [t for t, p, v in self.eventos if p == pino and v == valor]


class Sim:
    def __init__(self):
        self.agora = 0
        self.estacoes = []
        self.no_ar = []
        self.devolvido = threading.Semaphore(0)
        self.atual = None
        self.quadros = 0
        self.perder_a_cada = 0

    # --- utime falso -------------------------------------------------
    def utime(self):
        return types.SimpleNamespace(
            ticks_ms=lambda: self.agora,
            ticks_add=lambda a, b: a + b,
            ticks_diff=lambda a, b: a - b,
            sleep_ms=self.sleep_ms,
            time=lambda: self.agora // 1000,
        )

    def sleep_ms(self, ms):
        estacao = self.atual
        if estacao is None:
            return
        estacao.acorda = self.agora + max(1, ms)
        self.devolvido.release()
        estacao.vez.acquire()
        if estacao.parar:
            raise Fim

    # --- escalonador -------------------------------------------------
    def _passar_vez(self, estacao):
        self.atual = estacao
        estacao.vez.release()
        assert self.devolvido.acquire(timeout=10), "estacao travada"
        self.atual = None

    def rodar(self, ms):
        fim = self.agora + ms
        while True:
            vivas = [e for e in self.estacoes if e.thread.is_alive()]
            proxima = min(vivas, key=lambda e: e.acorda)
            chegada = min(self.no_ar, key=lambda q: q[0] + q[1], default=None)
            if chegada and chegada[0] + chegada[1] <= min(proxima.acorda, fim):
                self._entregar(chegada)
                continue
            if proxima.acorda > fim:
                break
            self.agora = max(self.agora, proxima.acorda)
            self._passar_vez(proxima)
        self.agora = fim

    def _entregar(self, quadro):
        inicio, duracao, origem, dados = quadro
        self.no_ar.remove(quadro)
        self.agora = inicio + duracao
        origem.reg[0x12] |= 0x08
        origem.reg[0x01] = 0x81  # o chip volta a standby apos o TX
        self.quadros += 1
        if self.perder_a_cada and self.quadros % self.perder_a_cada == 0:
            return
        for estacao in self.estacoes:
            if estacao.radio is not origem:
                estacao.radio.entregar(inicio, dados)

    def desligar(self, estacao):
        estacao.parar = True
        estacao.radio.ligado = False
        if estacao.thread.is_alive():
            self._passar_vez(estacao)
        self.estacoes.remove(estacao)


@pytest.fixture
def sim(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # os firmwares gravam epoch.txt
    mundo = Sim()
    monkeypatch.setitem(sys.modules, "utime", mundo.utime())
    monkeypatch.setitem(
        sys.modules, "uselect", types.SimpleNamespace(select=lambda *a: ([], [], []))
    )
    for nome in ("machine", "ssd1306", "protocolo_lora"):
        monkeypatch.setitem(sys.modules, nome, None)
        del sys.modules[nome]
    monkeypatch.syspath_prepend(str(MICROPYTHON))
    yield mundo
    for estacao in list(mundo.estacoes):
        mundo.desligar(estacao)


def _ligar(sim):
    ignicao = Estacao(sim, "estacao_ignicao_esp")
    comando = Estacao(sim, "estacao_comando_esp")
    sim.rodar(8000)
    return ignicao, comando


def _disparar(sim, comando):
    comando.botao(True)
    sim.rodar(25_000)
    comando.botao(False)
    sim.rodar(8000)


def _conferir_disparo(ignicao, comando):
    ligou = ignicao.mudancas(Q1, 1)
    assert len(ligou) == 1, ignicao.log + comando.log[-20:]
    desligou = [t for t in ignicao.mudancas(Q1, 0) if t > ligou[0]]
    assert 2000 <= desligou[0] - ligou[0] <= 2150
    assert 30 <= ligou[0] - ignicao.mudancas(RELE, 0)[-1] <= 100
    assert any("CONFIRMED" in linha for linha in comando.log)


def test_ciclo_completo_e_link_estavel_depois(sim):
    ignicao, comando = _ligar(sim)
    _disparar(sim, comando)
    _conferir_disparo(ignicao, comando)

    antes = len(comando.log)
    sim.rodar(60_000)
    assert not any("PERDIDO" in linha for linha in comando.log[antes:])


def test_soltar_o_botao_aborta_e_o_rearme_dispara(sim):
    ignicao, comando = _ligar(sim)
    comando.botao(True)
    sim.rodar(5000)
    comando.botao(False)
    sim.rodar(15_000)
    assert not ignicao.mudancas(Q1, 1)

    _disparar(sim, comando)
    _conferir_disparo(ignicao, comando)


def test_primeiro_disparo_apos_reiniciar_o_comando(sim):
    ignicao, comando = _ligar(sim)
    comando.botao(True)
    sim.rodar(5000)
    comando.botao(False)
    sim.rodar(5000)
    sim.desligar(comando)

    novo = Estacao(sim, "estacao_comando_esp")
    sim.rodar(8000)
    _disparar(sim, novo)
    _conferir_disparo(ignicao, novo)


@pytest.mark.parametrize("quem", [0, 1], ids=["ignicao", "comando"])
def test_radio_que_reinicia_volta_sozinho(sim, quem):
    estacoes = _ligar(sim)
    estacoes[quem].radio.reset()
    sim.rodar(10_000)
    _disparar(sim, estacoes[1])
    _conferir_disparo(*estacoes)


def test_perda_isolada_de_pacotes_nao_aborta(sim):
    ignicao, comando = _ligar(sim)
    sim.perder_a_cada = 17
    _disparar(sim, comando)
    _conferir_disparo(ignicao, comando)


def test_sem_comando_o_q1_nunca_liga(sim):
    ignicao, comando = _ligar(sim)
    comando.botao(True)
    sim.rodar(8000)
    sim.desligar(comando)
    sim.rodar(20_000)
    assert not ignicao.mudancas(Q1, 1)
