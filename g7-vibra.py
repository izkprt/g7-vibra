#!/usr/bin/env python3
"""Rumble bridge for the GameSir G7 Pro on its 2.4 GHz dongle in HID mode (3537:6701).
Ponte de vibracao para o GameSir G7 Pro no dongle 2.4 GHz em modo HID (3537:6701).

Reads the real controller, creates a virtual Xbox controller and forwards rumble.
Le o controle real, cria um controle de Xbox virtual e repassa a vibracao.

Packet format / formato do pacote: github.com/broroeror/deadband/issues/115
"""
import errno
import fcntl
import glob
import os
import select
import signal
import struct
import sys
import time

NOME_VIRTUAL = "GameSir G7 Pro (g7-vibra)"

MENSAGENS = {
    "en": {
        "ajuda": "Usage:\n"
                 "  sudo python3 g7-vibra.py --test   shake each motor for 1 s and exit\n"
                 "  sudo python3 g7-vibra.py          run the bridge (Ctrl+C to stop)",
        "forte": "Strong motor ...",
        "fraco": "Weak motor ...",
        "ligada": "Bridge running. You can start the game.",
        "desligada": "Bridge stopped.",
        "esperando": "Waiting for the controller in 3537:6701 mode ...",
        "desconectado": "Controller disconnected.",
        "ocupado": "Another program is holding the controller. "
                   "Is another g7-vibra running? Retrying ...",
        "nao_achei": "Controller not found in 3537:6701 mode. Check: lsusb | grep 3537",
        "permissao": "No permission for {}. Run with sudo.",
    },
    "pt": {
        "ajuda": "Uso:\n"
                 "  sudo python3 g7-vibra.py --teste  vibra cada motor por 1 s e sai\n"
                 "  sudo python3 g7-vibra.py          liga a ponte (Ctrl+C para sair)",
        "forte": "Motor forte ...",
        "fraco": "Motor fraco ...",
        "ligada": "Ponte ligada. Pode abrir o jogo.",
        "desligada": "Ponte desligada.",
        "esperando": "Esperando o controle em modo 3537:6701 ...",
        "desconectado": "Controle desconectado.",
        "ocupado": "Outro programa esta usando o controle. "
                   "Ha outro g7-vibra aberto? Tentando de novo ...",
        "nao_achei": "Nao achei o controle em modo 3537:6701. Confira: lsusb | grep 3537",
        "permissao": "Sem permissao em {}. Rode com sudo.",
    },
}


def idioma(ambiente):
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if ambiente.get(var):
            return "pt" if ambiente[var].lower().startswith("pt") else "en"
    return "en"


def msg(chave):
    return MENSAGENS[idioma(os.environ)][chave]


HID_ID = ":00003537:00006701"
ASSINATURA = bytes.fromhex("050f09218502a1020997")  # vibracao no descritor HID

EV_SYN, EV_KEY, EV_ABS, EV_FF, EV_UINPUT = 0, 1, 3, 0x15, 0x0101
SYN_DROPPED = 3
FF_RUMBLE, FF_GAIN = 0x50, 0x60
UI_FF_UPLOAD, UI_FF_ERASE = 1, 2

# A B X Y LB RB View Menu Xbox L3 R3 Share
BOTOES = [0x130, 0x131, 0x133, 0x134, 0x136, 0x137,
          0x13A, 0x13B, 0x13C, 0x13D, 0x13E, 167]
# eixo real -> (eixo virtual, minimo, maximo, fuzz, flat)
EIXOS = {
    0x00: (0x00, -32768, 32767, 16, 128),  # X
    0x01: (0x01, -32768, 32767, 16, 128),  # Y
    0x02: (0x03, -32768, 32767, 16, 128),  # Z     -> RX
    0x05: (0x04, -32768, 32767, 16, 128),  # RZ    -> RY
    0x0A: (0x02, 0, 1023, 0, 0),           # BRAKE -> Z  (LT)
    0x09: (0x05, 0, 1023, 0, 0),           # GAS   -> RZ (RT)
    0x10: (0x10, -1, 1, 0, 0),             # direcional
    0x11: (0x11, -1, 1, 0, 0),
}

EVENTO = struct.Struct("@llHHi")
TAM_EFEITO = 48
TAM_UPLOAD = 8 + 2 * TAM_EFEITO
TAM_ERASE = 12


def _ioc(direcao, tipo, nr, tam):
    return (direcao << 30) | (tam << 16) | (ord(tipo) << 8) | nr


UI_DEV_CREATE = _ioc(0, "U", 1, 0)
UI_DEV_DESTROY = _ioc(0, "U", 2, 0)
UI_DEV_SETUP = _ioc(1, "U", 3, 92)
UI_ABS_SETUP = _ioc(1, "U", 4, 28)
UI_SET_EVBIT = _ioc(1, "U", 100, 4)
UI_SET_KEYBIT = _ioc(1, "U", 101, 4)
UI_SET_FFBIT = _ioc(1, "U", 107, 4)
UI_BEGIN_FF_UPLOAD = _ioc(3, "U", 200, TAM_UPLOAD)
UI_END_FF_UPLOAD = _ioc(1, "U", 201, TAM_UPLOAD)
UI_BEGIN_FF_ERASE = _ioc(3, "U", 202, TAM_ERASE)
UI_END_FF_ERASE = _ioc(1, "U", 203, TAM_ERASE)
EVIOCGRAB = _ioc(1, "E", 0x90, 4)
EVIOCGKEY = _ioc(2, "E", 0x18, 96)


def eviocgabs(eixo):
    return _ioc(2, "E", 0x40 + eixo, 24)


def achar_controle():
    """Devolve (/dev/hidrawN, /dev/input/eventM) ou None."""
    for base in glob.glob("/sys/class/hidraw/hidraw*"):
        try:
            with open(base + "/device/uevent") as f:
                if HID_ID not in f.read():
                    continue
            with open(base + "/device/report_descriptor", "rb") as f:
                if ASSINATURA not in f.read():
                    continue
        except OSError:
            continue
        eventos = glob.glob(base + "/device/input/input*/event*")
        if eventos:
            return ("/dev/" + os.path.basename(base),
                    "/dev/input/" + os.path.basename(eventos[0]))
    return None


def pacote(forte, fraco):
    """forte e fraco de 0 a 100. O controle para sozinho depois de 1 s."""
    return bytes([2, 3, 0, 0, forte, fraco, 100 if forte or fraco else 0, 0, 0])


def para_100(valor):
    return 0 if valor <= 0 else max(1, min(100, round(valor * 100 / 0xFFFF)))


class Motores:
    INTERVALO, REPETIR = 0.008, 0.5

    def __init__(self, escrever, relogio=time.monotonic):
        self.escrever, self.relogio = escrever, relogio
        self.efeitos = {}  # id -> (forte, fraco, duracao em s; 0 = sem fim)
        self.tocando = {}  # id -> instante final, ou None
        self.ganho = 0xFFFF
        self.ultimo, self.quando = (0, 0), -1.0

    def tocar(self, ident, vezes):
        if vezes <= 0 or ident not in self.efeitos:
            self.tocando.pop(ident, None)
            return
        dur = self.efeitos[ident][2]
        self.tocando[ident] = self.relogio() + dur * vezes if dur else None

    def apagar(self, ident):
        self.efeitos.pop(ident, None)
        self.tocando.pop(ident, None)

    def atualizar(self):
        """Envia o que for preciso; devolve em quantos segundos voltar (ou None)."""
        agora = self.relogio()
        for i in [i for i, fim in self.tocando.items() if fim is not None and fim <= agora]:
            del self.tocando[i]
        ativos = [self.efeitos[i] for i in self.tocando]
        alvo = tuple(para_100(min(0xFFFF, sum(e[k] for e in ativos)) * self.ganho / 0xFFFF)
                     for k in (0, 1))
        passou = agora - self.quando
        if alvo != self.ultimo or (any(alvo) and passou >= self.REPETIR):
            if passou < self.INTERVALO:
                return self.INTERVALO - passou
            self.escrever(pacote(*alvo))
            self.ultimo, self.quando, passou = alvo, agora, 0.0
        prazos = [fim - agora for fim in self.tocando.values() if fim is not None]
        if any(alvo):
            prazos.append(self.REPETIR - passou)
        return max(0.001, min(prazos)) if prazos else None


def converter(valor, faixa, minimo, maximo):
    lo, hi = faixa
    if hi <= lo:
        return valor
    valor = max(lo, min(hi, valor))
    return minimo + round((valor - lo) * (maximo - minimo) / (hi - lo))


def criar_virtual():
    fd = os.open("/dev/uinput", os.O_RDWR | os.O_NONBLOCK)
    try:
        for ev in (EV_KEY, EV_ABS, EV_FF):
            fcntl.ioctl(fd, UI_SET_EVBIT, ev)
        for b in BOTOES:
            fcntl.ioctl(fd, UI_SET_KEYBIT, b)
        for f in (FF_RUMBLE, FF_GAIN):
            fcntl.ioctl(fd, UI_SET_FFBIT, f)
        for cod, lo, hi, fuzz, flat in EIXOS.values():
            fcntl.ioctl(fd, UI_ABS_SETUP, struct.pack("@H2x6i", cod, 0, lo, hi, fuzz, flat, 0))
        fcntl.ioctl(fd, UI_DEV_SETUP, struct.pack(
            "@4H80sI", 3, 0x045E, 0x0B12, 0x0509, NOME_VIRTUAL.encode(), 16))
        fcntl.ioctl(fd, UI_DEV_CREATE)
    except BaseException:
        os.close(fd)
        raise
    return fd


def estado_atual(ev, faixas):
    """Eventos com a posicao atual de tudo (inicio ou perda de eventos)."""
    teclas = fcntl.ioctl(ev, EVIOCGKEY, bytes(96))
    saida = [EVENTO.pack(0, 0, EV_KEY, b, teclas[b // 8] >> (b % 8) & 1) for b in BOTOES]
    for real, (virt, lo, hi, _, _) in EIXOS.items():
        if real in faixas:
            v = struct.unpack("@6i", fcntl.ioctl(ev, eviocgabs(real), bytes(24)))[0]
            saida.append(EVENTO.pack(0, 0, EV_ABS, virt, converter(v, faixas[real], lo, hi)))
    return b"".join(saida) + EVENTO.pack(0, 0, EV_SYN, 0, 0)


def tratar_virtual(ui, m):
    """Pedidos de vibracao feitos pelos jogos."""
    while True:
        try:
            dados = os.read(ui, EVENTO.size)
        except BlockingIOError:
            return
        _, _, tipo, cod, valor = EVENTO.unpack(dados)
        if tipo == EV_UINPUT and cod == UI_FF_UPLOAD:
            buf = bytearray(TAM_UPLOAD)
            struct.pack_into("@I", buf, 0, valor & 0xFFFFFFFF)
            fcntl.ioctl(ui, UI_BEGIN_FF_UPLOAD, buf)
            tipo_ef, ident = struct.unpack_from("@Hh", buf, 8)
            dur, = struct.unpack_from("@H", buf, 8 + 10)
            forte, fraco = struct.unpack_from("@HH", buf, 8 + 16)
            ok = tipo_ef == FF_RUMBLE
            if ok:
                m.efeitos[ident] = (forte, fraco, dur / 1000)
            struct.pack_into("@i", buf, 4, 0 if ok else -errno.EINVAL)
            fcntl.ioctl(ui, UI_END_FF_UPLOAD, buf)
        elif tipo == EV_UINPUT and cod == UI_FF_ERASE:
            buf = bytearray(TAM_ERASE)
            struct.pack_into("@I", buf, 0, valor & 0xFFFFFFFF)
            fcntl.ioctl(ui, UI_BEGIN_FF_ERASE, buf)
            m.apagar(struct.unpack_from("@I", buf, 8)[0])
            struct.pack_into("@i", buf, 4, 0)
            fcntl.ioctl(ui, UI_END_FF_ERASE, buf)
        elif tipo == EV_FF and cod == FF_GAIN:
            m.ganho = max(0, min(0xFFFF, valor))
        elif tipo == EV_FF:
            m.tocar(cod, valor)


def ponte(hidraw, evento):
    hid = ev = ui = None
    try:
        hid = os.open(hidraw, os.O_WRONLY)
        ev = os.open(evento, os.O_RDONLY | os.O_NONBLOCK)
        faixas = {}
        for real in EIXOS:
            info = struct.unpack("@6i", fcntl.ioctl(ev, eviocgabs(real), bytes(24)))
            faixas[real] = info[1:3]
        fcntl.ioctl(ev, EVIOCGRAB, 1)  # os jogos recebem so o virtual
        ui = criar_virtual()
        os.write(ui, estado_atual(ev, faixas))
        m = Motores(lambda p: os.write(hid, p))
        print(msg("ligada"), flush=True)
        try:
            espera = None
            while True:
                prontos, _, _ = select.select([ev, ui], [], [], espera)
                if ev in prontos:
                    dados = os.read(ev, EVENTO.size * 64)
                    saida = []
                    for _, _, tipo, cod, valor in EVENTO.iter_unpack(dados):
                        if tipo == EV_SYN and cod == SYN_DROPPED:
                            saida.append(estado_atual(ev, faixas))
                        elif tipo == EV_SYN and cod == 0:
                            saida.append(EVENTO.pack(0, 0, EV_SYN, 0, 0))
                        elif tipo == EV_KEY and cod in BOTOES and valor != 2:
                            saida.append(EVENTO.pack(0, 0, EV_KEY, cod, valor))
                        elif tipo == EV_ABS and cod in EIXOS:
                            virt, lo, hi, _, _ = EIXOS[cod]
                            saida.append(EVENTO.pack(0, 0, EV_ABS, virt,
                                                     converter(valor, faixas[cod], lo, hi)))
                    if saida:
                        os.write(ui, b"".join(saida))
                if ui in prontos:
                    tratar_virtual(ui, m)
                espera = m.atualizar()
        finally:
            try:
                os.write(hid, pacote(0, 0))
            except OSError:
                pass
    finally:
        if ui is not None:
            try:
                fcntl.ioctl(ui, UI_DEV_DESTROY)
            except OSError:
                pass
        for fd in (ui, ev, hid):
            if fd is not None:
                os.close(fd)


def teste():
    achado = achar_controle()
    if not achado:
        sys.exit(msg("nao_achei"))
    fd = os.open(achado[0], os.O_WRONLY)
    try:
        for nome, p in (("forte", pacote(100, 0)), ("fraco", pacote(0, 100))):
            print(msg(nome), flush=True)
            os.write(fd, p)
            time.sleep(1.5)
        os.write(fd, pacote(0, 0))
    finally:
        os.close(fd)


def main():
    if sys.argv[1:] in (["--test"], ["--teste"]):
        return teste()
    if sys.argv[1:]:
        sys.exit(msg("ajuda"))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    ultima = None

    def avisar(chave):
        nonlocal ultima
        if chave != ultima:
            print(msg(chave), flush=True)
            ultima = chave

    while True:
        achado = achar_controle()
        if achado:
            try:
                ponte(*achado)
            except OSError as e:
                if e.errno == errno.EBUSY:
                    avisar("ocupado")
                elif e.errno in (errno.ENODEV, errno.EIO, errno.ENOENT, errno.EPIPE):
                    ultima = None
                    avisar("desconectado")
                else:
                    raise
        else:
            avisar("esperando")
        time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n" + msg("desligada"))
    except PermissionError as e:
        sys.exit(msg("permissao").format(e.filename))
