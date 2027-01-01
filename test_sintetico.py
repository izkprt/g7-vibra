#!/usr/bin/env python3
"""End-to-end synthetic test: fake controller -> real bridge -> fake game.
Teste sintetico de ponta a ponta: controle falso -> ponte real -> jogo falso.

Needs access to /dev/uinput, not a controller. / Precisa do /dev/uinput, nao do controle.
Close Steam and games first: they open every new controller and may send their own rumble.
Feche a Steam e os jogos antes: eles abrem todo controle novo e podem mandar vibracao propria.
"""
import errno
import fcntl
import glob
import importlib.util
import multiprocessing
import os
import pathlib
import select
import struct
import tempfile
import time
import unittest

spec = importlib.util.spec_from_file_location(
    "g7vibra", pathlib.Path(__file__).with_name("g7-vibra.py"))
g7 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g7)

NOME_FALSO = f"g7-vibra teste real {os.getpid()}"
g7.NOME_VIRTUAL = f"g7-vibra teste virtual {os.getpid()}"  # nao confundir com o servico
EVIOCSFF = g7._ioc(1, "E", 0x80, g7.TAM_EFEITO)
EVIOCRMFF = g7._ioc(1, "E", 0x81, 4)
# eixo real -> (minimo, maximo, repouso)
FAIXAS = {0: (0, 65535, 32768), 1: (0, 65535, 32768), 2: (0, 65535, 32768),
          5: (0, 65535, 32768), 9: (0, 255, 0), 10: (0, 255, 0),
          16: (-1, 1, 0), 17: (-1, 1, 0)}


def esperar(cond, oque, limite=5):
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        r = cond()
        if r:
            return r
        time.sleep(0.01)
    raise AssertionError(f"tempo esgotado: {oque}")


def no_de(nome):
    """/dev/input/eventN do dispositivo, quando ja der para abrir."""
    for arq in glob.glob("/sys/class/input/input*/name"):
        try:
            if pathlib.Path(arq).read_text().strip() != nome:
                continue
        except OSError:
            continue
        for ev in glob.glob(os.path.dirname(arq) + "/event*"):
            no = "/dev/input/" + os.path.basename(ev)
            if os.access(no, os.R_OK | os.W_OK):
                return no
    return None


def criar_falso():
    fd = os.open("/dev/uinput", os.O_RDWR | os.O_NONBLOCK)
    for ev in (g7.EV_KEY, g7.EV_ABS):
        fcntl.ioctl(fd, g7.UI_SET_EVBIT, ev)
    for b in g7.BOTOES:
        fcntl.ioctl(fd, g7.UI_SET_KEYBIT, b)
    for cod, (lo, hi, meio) in FAIXAS.items():
        fcntl.ioctl(fd, g7.UI_ABS_SETUP, struct.pack("@H2x6i", cod, meio, lo, hi, 0, 0, 0))
    fcntl.ioctl(fd, g7.UI_DEV_SETUP, struct.pack("@4H80sI", 3, 0, 0, 1, NOME_FALSO.encode(), 0))
    fcntl.ioctl(fd, g7.UI_DEV_CREATE)
    return fd


def rodar_ponte(hidraw, evento):
    try:
        g7.ponte(hidraw, evento)
    except OSError as e:
        os._exit(e.errno)


@unittest.skipUnless(os.access("/dev/uinput", os.R_OK | os.W_OK), "sem acesso ao /dev/uinput")
class Sintetico(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        fifo = pasta.name + "/hidraw"
        os.mkfifo(fifo)
        self.hid = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, self.hid)
        self.real = criar_falso()
        self.addCleanup(self.desconectar)
        evento = esperar(lambda: no_de(NOME_FALSO), "controle falso")
        self.proc = multiprocessing.get_context("fork").Process(
            target=rodar_ponte, args=(fifo, evento))
        self.proc.start()
        self.addCleanup(self.encerrar)
        self.jogo = os.open(esperar(lambda: no_de(g7.NOME_VIRTUAL), "controle virtual"),
                            os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(self.fechar_jogo)
        fcntl.ioctl(self.jogo, g7.EVIOCGRAB, 1)  # nada do teste chega a Steam ou ao sistema
        time.sleep(0.1)
        self.ler(self.jogo, g7.EVENTO.size * 64, 0)

    def encerrar(self):
        if self.proc.is_alive():
            self.proc.terminate()
        self.proc.join(5)

    def desconectar(self):
        if self.real is not None:
            # DESTROY explicito: o processo da ponte herdou uma copia deste fd
            fcntl.ioctl(self.real, g7.UI_DEV_DESTROY)
            os.close(self.real)
            self.real = None

    def fechar_jogo(self):
        if self.jogo is not None:
            os.close(self.jogo)
            self.jogo = None

    def ler(self, fd, tam, limite=2):
        if not select.select([fd], [], [], limite)[0]:
            return b""
        return os.read(fd, tam)

    def mexer(self, tipo, cod, valor):
        """Mexe no controle falso e devolve os botoes e eixos que o jogo recebeu."""
        os.write(self.real, g7.EVENTO.pack(0, 0, tipo, cod, valor)
                 + g7.EVENTO.pack(0, 0, g7.EV_SYN, 0, 0))
        dados = self.ler(self.jogo, g7.EVENTO.size * 64)
        return [e[2:] for e in g7.EVENTO.iter_unpack(dados) if e[2] in (g7.EV_KEY, g7.EV_ABS)]

    def enviar_efeito(self, forte, fraco, ms):
        buf = bytearray(g7.TAM_EFEITO)
        struct.pack_into("@HhHHHHH", buf, 0, g7.FF_RUMBLE, -1, 0, 0, 0, ms, 0)
        struct.pack_into("@HH", buf, 16, forte, fraco)
        fcntl.ioctl(self.jogo, EVIOCSFF, buf)
        return struct.unpack_from("@h", buf, 2)[0]

    def pedir(self, cod, valor):
        os.write(self.jogo, g7.EVENTO.pack(0, 0, g7.EV_FF, cod, valor))

    def pacotes(self, segundos):
        """Pacotes que chegaram ao controle, com o instante de cada um."""
        inicio, saida = time.monotonic(), []
        while (falta := inicio + segundos - time.monotonic()) > 0:
            dados = self.ler(self.hid, 9, falta)
            if dados:
                saida.append((time.monotonic() - inicio, dados))
        return saida

    def test_botoes(self):
        for b in g7.BOTOES:
            for v in (1, 0):
                self.assertEqual(self.mexer(g7.EV_KEY, b, v), [(g7.EV_KEY, b, v)])

    def test_eixos(self):
        for real, (virt, vlo, vhi, _, _) in g7.EIXOS.items():
            lo, hi, meio = FAIXAS[real]
            for v, esperado in ((hi, vhi), (lo, vlo), (meio, 0)):
                if v == lo == meio:
                    continue
                with self.subTest(eixo=real, valor=v):
                    self.assertEqual(self.mexer(g7.EV_ABS, real, v),
                                     [(g7.EV_ABS, virt, esperado)])

    def test_vibracao_repete_e_para(self):
        self.pedir(self.enviar_efeito(0xFFFF, 0x8000, 1200), 1)
        p = self.pacotes(1.6)
        self.assertEqual([x for _, x in p], [g7.pacote(100, 50)] * 3 + [g7.pacote(0, 0)])
        self.assertLess(p[0][0], 0.2)
        self.assertAlmostEqual(p[-1][0], 1.2, delta=0.2)

    def test_ganho_parar_e_apagar(self):
        ident = self.enviar_efeito(0xFFFF, 0, 0)  # sem fim
        self.pedir(g7.FF_GAIN, 0x8000)
        self.pedir(ident, 1)
        self.assertEqual([x for _, x in self.pacotes(0.2)], [g7.pacote(50, 0)])
        self.pedir(ident, 0)
        self.assertEqual([x for _, x in self.pacotes(0.2)], [g7.pacote(0, 0)])
        self.pedir(ident, 1)
        self.assertEqual([x for _, x in self.pacotes(0.2)], [g7.pacote(50, 0)])
        fcntl.ioctl(self.jogo, EVIOCRMFF, ident)
        self.assertEqual([x for _, x in self.pacotes(0.2)], [g7.pacote(0, 0)])

    def test_jogo_fecha_no_meio(self):
        """O jogo cai sem parar o efeito: o controle nao pode ficar vibrando."""
        self.pedir(self.enviar_efeito(0xFFFF, 0xFFFF, 0), 1)
        self.assertEqual([x for _, x in self.pacotes(0.2)], [g7.pacote(100, 100)])
        self.fechar_jogo()
        self.assertEqual([x for _, x in self.pacotes(0.8)], [g7.pacote(0, 0)])

    def test_controle_desconecta(self):
        self.pedir(self.enviar_efeito(0xFFFF, 0, 0), 1)
        self.assertEqual([x for _, x in self.pacotes(0.2)], [g7.pacote(100, 0)])
        self.desconectar()
        self.proc.join(5)
        self.assertEqual(self.proc.exitcode, errno.ENODEV)
        self.assertEqual([x for _, x in self.pacotes(0.2)], [g7.pacote(0, 0)])
        esperar(lambda: not no_de(g7.NOME_VIRTUAL), "controle virtual sumir")


if __name__ == "__main__":
    unittest.main()
