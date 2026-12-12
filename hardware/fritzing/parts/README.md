# Parts do Fritzing

Parts usadas nos diagramas de protoboard. O Fritzing abre `.fzpz` pelo menu
**Arquivo → Abrir** (ou arrastando o arquivo para a janela).

## Baixadas

| Arquivo | Origem |
| --- | --- |
| `DOIT_ESP32_DevKit_v1_improved.fzpz` | Fórum do Fritzing, tópico *Doit esp32 devkit v1* (part melhorada por vanepp), 30 pinos |
| `OLED_096_128x64_I2C_SSD1306.fzpz` | Fórum do Fritzing, tópico *OLED 128x64 I2C Monochrome Display SSD1306* |

## Extraídas dos `.fzz` antigos

Estavam embutidas nos arquivos do Pico e foram separadas para poderem ser
reutilizadas:

`RA-02.fzpz`, `Relay_1ch_5V.fzpz`, `TP4056.fzpz`, `Buzzer.fzpz`,
`Pushbutton_Illuminated.fzpz`, `Toggle_Switch.fzpz`, `Battery_1x18650.fzpz`,
`Battery_2x18650.fzpz`, `Battery_4x18650.fzpz`, `LED_Red.fzpz`,
`LED_Yellow.fzpz`, `LED_Blue.fzpz`.

## Criadas para este projeto

Blocos simples para deixar o diagrama legível:

| Arquivo | Uso |
| --- | --- |
| `Power_1S_5V.fzpz` | bloco “1S 18650 + TP4056 + boost 5 V” |
| `Connector_2pin.fzpz` | J1, J12 e o ignitor |
| `Battery_2S.fzpz` | pack 2S 6,0–8,4 V da ignição |
| `Boost_5V.fzpz` | bloco avulso de boost (opcional) |
| `RA02_schematic.fzpz` | símbolo alternativo do RA-02 para esquemático (não usado no protoboard) |

As parts do Fritzing têm licença própria (a biblioteca oficial é CC BY-SA).
As parts criadas aqui seguem a licença do repositório.
