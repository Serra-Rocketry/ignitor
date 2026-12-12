# Firmware MicroPython

## Estações atuais

- `estacao_comando_esp.py` — ESP32, botão, OLED, LEDs, buzzer e LoRa.
- `estacao_ignicao_esp.py` — ESP32, relé, Q1/Q2, LEDs, buzzer e LoRa.

## Apoio do comando

- `ssd1306.py` — driver do OLED.
- `logo_serra.py` — bitmap da logo.

## Depuração

Na ignição, `DEBUG = False` no topo de `estacao_ignicao_esp.py` esconde o log
de cada quadro recebido. Para bancada, mude para `True`; em voo, mantenha
`False` para não bloquear o laço de segurança com USB.

## Comandos pelo terminal (bancada)

Com o comando rodando, o REPL USB aceita:

| Comando | Efeito |
| --- | --- |
| `status` | estado, link, status da ignição e ciclo |
| `ping` | envia um `PING` pela LoRa |
| `bench on` | libera `arm` pelo terminal até o próximo reset |
| `bench off` | volta a bloquear `arm` |
| `log on` | mostra cada quadro LoRa (TX/RX) no serial |
| `log off` | volta ao log limpo |
| `arm` | inicia o ciclo sem o botão (exige link LoRa) |
| `abort` | aborta o ciclo em andamento |
| `help` | lista os comandos |

O firmware de voo nasce com `arm` bloqueado. `bench on` é uma escolha
deliberada de bancada, não persistente; use carga dummy e mantenha o J8 aberto
fora do teste.

## Legado

- `legacy/estacao_comando.py` — Pico.
- `legacy/estacao_ignicao.py` — Pico.
- `legacy/config_lora.py`, `legacy/sx127x.py` — apoio do Pico.

Os arquivos de `legacy/` não são usados nas placas atuais.
