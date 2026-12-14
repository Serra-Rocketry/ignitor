"""Resume os logs de uma rodada: python analyze.py ../../logs/<carimbo>_<driver>"""

import re
import sys

CAMPOS = ("tx", "rx", "lost", "crc", "lib_drop", "bad", "tx_timeout", "late", "reinit")


def analisar(caminho):
    boots, rst, erros, silencios, segmentos = [], [], [], [], []
    atual = None
    for linha in open(caminho, encoding="utf-8"):
        hora, texto = linha[11:23], linha[24:].rstrip()
        if "[BOOT] STRESS" in texto:
            boots.append((hora, texto.split("reset_cause=")[1].split(" uptime")[0]))
            if atual:
                segmentos.append(atual)
            atual = None
        elif texto.startswith("rst:"):
            rst.append((hora, texto.split(",")[0]))
        elif texto.startswith("[RESUMO]"):
            d = dict(re.findall(r"(\w+)=([-\w.]+)", texto))
            if atual and int(d["uptime"]) < int(atual["uptime"]):
                segmentos.append(atual)
            atual = d
        elif texto.startswith("[SILENCIO]"):
            silencios.append((int(texto.split()[1]), hora))
        elif re.search(r"Traceback|Guru|Brownout|task_wdt|\[ERRO\]|\[WARN\]|TX_TIMEOUT|\[HOST\]", texto):
            erros.append((hora, texto))
    if atual:
        segmentos.append(atual)

    tot = {k: sum(int(s[k]) for s in segmentos) for k in CAMPOS}
    peso = sum(int(s["rx"]) for s in segmentos) or 1
    for k in ("rssi", "snr"):
        tot[k] = round(sum(float(s[k]) * int(s["rx"]) for s in segmentos) / peso, 2)

    print(caminho)
    print("  totais:", tot)
    print("  boots:", len(boots), boots[:10])
    print("  rst:", len(rst), rst[:10])
    print("  silencios >1s:", len(silencios), "maiores:", sorted(silencios, reverse=True)[:5])
    print("  max_gap_ms:", max((int(s["max_gap"]) for s in segmentos), default=None))
    print("  erros:", len(erros), erros[:10])
    return tot


if __name__ == "__main__":
    base = sys.argv[1]
    a = analisar(base + "_A_comando.log")
    b = analisar(base + "_B_ignicao.log")
    if a["tx"]:
        ping_perdidos = b["lost"]
        pong_perdidos = max(a["lost"] - b["lost"], 0)
        print("  ida e volta perdida: {:.2f}% | A->B (PING): {:.2f}% | B->A (PONG): {:.2f}%".format(
            100 * a["lost"] / a["tx"], 100 * ping_perdidos / a["tx"],
            100 * pong_perdidos / max(a["tx"] - ping_perdidos, 1)))
