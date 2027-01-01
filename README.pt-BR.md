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

A [issue #88 do Deadband](https://github.com/broroeror/deadband/issues/88) mediu a causa provável em outro G7 Pro com o mesmo firmware de dongle (1.57): os pacotes de inicialização que o `xpad` envia quando o controle conecta o levam para o modo HID. Os logs do controle testado aqui combinam com isso. Segundo a mesma issue, um perfil com um botão mapeado para uma tecla de teclado também mantém o dongle em `6701` enquanto está ativo.

## Como funciona

O `g7-vibra.py` é um único arquivo em Python, sem dependências:

1. acha o controle em `6701` e o reserva, para os jogos não receberem cada comando duas vezes;
2. cria um controle de Xbox virtual pelo `uinput`, com vibração;
3. repassa botões e eixos para o virtual, e a vibração dos jogos para o real.

Não usa rede nem grava configurações no controle. Ao parar, o controle virtual some e tudo volta a ser como era.

### Pacote de vibração

Nove bytes, escritos no `hidraw` do controle:

| Byte | Valor | Significado |
|---|---|---|
| 0 | `0x02` | ID do relatório |
| 1 | `0x03` | motores usados: `0x03` para os dois punhos, `0x0F` para os quatro |
| 2, 3 | 0-100 | motores dos gatilhos esquerdo e direito (a ponte envia 0) |
| 4 | 0-100 | motor forte |
| 5 | 0-100 | motor fraco |
| 6 | 0-100 | duração, em passos de 10 ms |
| 7, 8 | `0x00` | atraso e repetições |

O controle para sozinho depois dessa duração, então a ponte reenvia o pacote a cada 0,5 s enquanto o efeito toca.

### Motores dos gatilhos

O G7 Pro tem quatro motores: dois nos punhos e dois nos gatilhos. Os quatro responderam a esse pacote no controle testado, um de cada vez, com o byte 1 em `0x0F`.

A ponte só aciona os punhos. O efeito de vibração padrão do Linux (`FF_RUMBLE`) leva dois valores, forte e fraco, então o jogo não tem como pedir os gatilhos pelo controle virtual.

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
sudo bash install.sh
sudo bash install.sh --remove
```

Depois, reinicie a Steam. Se aparecerem dois controles, use o **GameSir G7 Pro (g7-vibra)**.

Feche qualquer ponte aberta em um terminal antes de instalar. Para ver o que o serviço está fazendo: `journalctl -u g7-vibra -e`.

As mensagens aparecem em português ou inglês, conforme o idioma do sistema.

O `sudo` é necessário para criar o controle virtual e falar com o dongle. O instalador copia o script para uma pasta do root, e o serviço roda sem acesso à rede nem à `/home`.

## Se não vibrar

- Confira o modo com `lsusb | grep 3537`. Tem que ser `6701` com o controle ligado. `109c` sem os botões responderem costuma indicar que o controle está desligado ou dormindo.
- Rode o `--teste`. Se vibrar nele e não no jogo, confira as opções de vibração do jogo e da Steam, e se o jogo está usando o controle virtual.
- Confira a intensidade da vibração salva no perfil do controle. O [g7ctl](https://github.com/questionablesyntax/g7ctl) constatou que níveis abaixo de 25% não são perceptíveis.

## Situação

Experimental. Testado em **um** controle, no CachyOS com kernel 7.4.0-6 e dongle na versão USB 1.57. Funcionaram o `--teste`, o `fftest`, um jogo real (Black Myth: Wukong, na Steam) e o instalador. Os quatro motores responderam ao pacote enviado direto ao controle. Ainda falta confirmar o início automático depois de reiniciar o PC.

A ponte não suporta vibração nos gatilhos, giroscópio nem os quatro botões extras como botões separados. Relatos de outros controles e firmwares são bem-vindos; inclua a saída do `lsusb | grep 3537`.

## Testes

Não precisam do controle:

```bash
python3 test_g7_vibra.py
python3 test_sintetico.py
```

O primeiro confere só a lógica. O segundo roda a ponte real entre um controle falso e um jogo falso, e confere botões, eixos, tempo da vibração, ganho, jogo que fecha no meio da vibração e controle que desconecta. Precisa de acesso ao `/dev/uinput`. Feche a Steam e os jogos antes: eles abrem todo controle novo e podem mandar vibração própria.

## Alternativas

- [GameSir Native Linux](https://github.com/RetroGamerGER/gamesir-native-linux): driver experimental de kernel, com mais recursos.
- [Deadband](https://github.com/broroeror/deadband): aplicativo de configuração para controles GameSir.
- A SDL 3.6 adiciona suporte ao G7 Pro. A mudança analisada para este projeto lista o `1022` por Bluetooth, não o `6701`.

## Créditos

O comando de vibração foi descoberto e publicado na [issue #115 do Deadband](https://github.com/broroeror/deadband/issues/115), junto com uma ponte em C que usa a mesma ideia. Esta é uma implementação separada em Python, baseada naquela descrição e escrita com ajuda do Claude (IA).

Sem vínculo com a GameSir ou a Microsoft. Licença [MIT](LICENSE).
