# Testes

## No PC

```bash
python -m pytest test/ -q
```

O `test_firmware.py` confere:

- sintaxe dos dois firmwares;
- pinagem da ignição e do comando;
- tempos de segurança (10 s de contagem, 2 s de ignição, 500 ms de timeout);
- protocolo LoRa;
- relé ativo em baixo e gates nascendo desligados;
- scripts de bancada.

O `test_simulacao.py` roda as duas estações juntas no PC, com relógio virtual e
rádio half-duplex: disparo completo, aborto, reinício do comando, reset do
SX1278 e perda de pacotes. Não substitui o teste nas placas.

## Na bancada

Os scripts ficam em `test/bancada/` e vão para a placa junto com os módulos que eles importam. Use carga dummy no lugar do ignitor.

| Script | Placa | O que testa |
|---|---|---|
| `mp_teste_rele.py` | ESP32 | módulo relé, Q2 e intertravamento |
| `mp_teste_transistor.py` | ESP32 | cadeia Q1/Q2, ordem de arme e desarme |
| `mp_teste_comum.py` | apoio | buzzer, botão, OLED e telas |
| `mp_lora_radio.py` | apoio | rádio SX1278 |
| `mp_logo_serra.py` | apoio | bitmap da logo para o OLED |
| `mp_ativar_10s.py` | ESP32 | cadeia inteira de ignição por 10 s, sem LoRa |
| `mp_gate_q1_fixo.py` | ESP32 | gate do Q1 fixo em 3,3 V para medir Vgs/Vds |
| `mp_osciloscopio_q1.py` | ESP32 | pulsos no gate do Q1 para o osciloscópio |
| `mp_pwm_q1.py` | ESP32 | PWM no gate do Q1 para o osciloscópio |

## Estresse LoRa

Os scripts de `test/estresse/` gravam um firmware de teste como `main.py` nas duas
placas (o relé não é acionado), monitoram os seriais e salvam os logs em `logs/`.
Precisam de `mpremote` e `pyserial`. Depois do teste, grave o firmware de novo.

```bash
python test/estresse/run_stress.py --a COM13 --b COM7 --driver native --minutes 30
python test/estresse/analyze.py logs/<carimbo>_<driver>
```

`--a` é a porta do comando e `--b` a da ignição.

## Antes de energizar

1. Antenas LoRa conectadas.
2. Carga dummy no lugar do ignitor.
3. Botão solto e J8 aberto na ignição.
4. Fonte limitada ou fusível no laço de disparo.
