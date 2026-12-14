# Fritzing

Diagramas de montagem em protoboard das duas estações, feitos para serem
fáceis de ler por membros novos.

| Arquivo | Conteúdo |
| --- | --- |
| `ESTACAO DE COMANDO.fzz` | ESP32 DevKit V1, RA-02, OLED, botão, LEDs, buzzer e alimentação |
| `ESTACAO DE IGNICAO.fzz` | ESP32 DevKit V1, RA-02, módulo relé, Q1/Q2, J12, buzzer e alimentação |

Abra o `.fzz` no Fritzing e use a aba **Protoboard**. É a vista de montagem,
com os módulos e os fios coloridos. A aba Esquemático fica vazia de propósito:
o esquemático elétrico oficial é o do KiCad em `hardware/kicad/`.

## Cores dos fios

| Cor | Uso |
| --- | --- |
| vermelho | +5 V, VIN e o laço de disparo |
| preto | GND |
| laranja | +3,3 V |
| verde | SPI do RA-02 |
| azul | I2C do OLED (só na comando) |
| cinza | sinais de botão, LEDs, buzzer e relé |

## Capacitores

C1, C2 e C3 usam o mesmo part de cerâmica no protoboard; só muda o valor:

| Ref | Valor |
| --- | --- |
| C1 | 100 µF |
| C2 | 10 µF |
| C3 | 100 nF |

Os valores aparecem junto da referência no protoboard.

## Como editar

Os módulos estão soltos sobre a área de trabalho, sem protoboard física. Para
mover um módulo, arraste o componente; os fios ligados a ele acompanham. Se
precisar refazer uma ligação, apague o fio e ligue novamente do pino de origem
ao pino de destino.

As parts usadas estão em `parts/`; veja `parts/README.md` para a origem de cada
uma. As versões antigas, feitas com Raspberry Pi Pico, estão em `legado/`.

## Validação

O arquivo `.fzz` é um zip com um `.fz` e as parts. Para conferir se o XML está
bem formado:

```powershell
python scripts/check_repo.py
```

O KiCad continua sendo a fonte elétrica oficial. Se a pinagem mudar, atualize
primeiro o firmware/KiCad e depois este diagrama.
