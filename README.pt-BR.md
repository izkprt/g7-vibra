# g7-vibra

Vibração no Linux para o **GameSir G7 Pro** no dongle 2.4 GHz quando ele fica preso no modo HID (`3537:6701`).

[Read in English](README.md)

## Serve para você?

Com o controle ligado e conectado pelo dongle:

```bash
lsusb | grep 3537
```

| ID | Significado |
|---|---|
| `3537:6701` | Modo HID pelo dongle. Os botões funcionam, a vibração não. **Este projeto é para você.** |
| `3537:1022` | Outro modo HID. Segure **Share + Menu** por 3 a 5 segundos; no controle testado, isso trocou para `6701`. |
| `3537:109c` | Modo Xbox, atendido pelo driver `xpad` do kernel. Se ele ficar aqui com o controle ligado e os botões respondendo, você não precisa disto. |

Bluetooth e cabo não são suportados.

## Por que acontece

Nesse modo, o controle aparece como um controle HID genérico. Ele declara que aceita vibração, mas o `hid-generic` não usa esse recurso, então os jogos e a Steam são informados de que o controle não vibra.

No controle testado, o dongle aparecia como `109c`, o `xpad` carregava e depois ele voltava como `6701` (uma das vezes em 2 segundos). Os atalhos de botões não o mantiveram em `109c`.

## Como funciona

O `g7-vibra.py` é um único arquivo em Python, sem dependências:

1. acha o controle em `6701` e o reserva, para os jogos não receberem cada comando duas vezes;
2. cria um controle de Xbox virtual pelo `uinput`, com vibração;
3. repassa botões e eixos para o virtual, e a vibração dos jogos para o real.

Não usa rede nem grava configurações no controle. Ao parar, o controle virtual some e tudo volta a ser como era. O formato do pacote de vibração está no [README em inglês](README.md#rumble-packet).

## Uso

Testar os motores (forte e depois fraco):

```bash
sudo python3 g7-vibra.py --teste
```

Ligar a ponte (Ctrl+C para sair):

```bash
sudo python3 g7-vibra.py
```

Iniciar com o PC (systemd) ou remover:

```bash
sudo bash instalar-g7-vibra.sh
sudo bash instalar-g7-vibra.sh --remover
```

Depois, reinicie a Steam. Se aparecerem dois controles, use o **GameSir G7 Pro (ponte com vibracao)**.

## Situação

Experimental. Testado em **um** controle, no CachyOS com kernel 7.4.0-6 e dongle na versão USB 1.57. O `--teste` e o `fftest` funcionaram. Ainda falta confirmar em um jogo e confirmar o instalador.

Não suporta vibração nos gatilhos, giroscópio nem os quatro botões extras. Relatos de outros controles e firmwares são bem-vindos; inclua a saída do `lsusb | grep 3537`.

## Créditos

O comando de vibração foi descoberto e publicado na [issue #115 do Deadband](https://github.com/broroeror/deadband/issues/115), junto com uma ponte em C que usa a mesma ideia. Esta é uma implementação separada em Python, baseada naquela descrição e escrita com ajuda do Claude (IA).

Sem vínculo com a GameSir ou a Microsoft. Licença [MIT](LICENSE).
