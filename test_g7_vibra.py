#!/usr/bin/env python3
"""Logic tests, no controller needed. / Testes da logica, sem controle."""
import contextlib
import errno
import importlib.util
import io
import pathlib
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location(
    "g7vibra", pathlib.Path(__file__).with_name("g7-vibra.py"))
g7 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g7)


class Testes(unittest.TestCase):
    def setUp(self):
        self.t, self.enviados = 0.0, []
        self.m = g7.Motores(lambda p: self.enviados.append((self.t, p)), lambda: self.t)

    def rodar(self):
        for _ in range(100):
            espera = self.m.atualizar()
            if espera is None:
                return
            self.t += espera
        self.fail("a vibracao nao terminou")

    def test_repete_e_para(self):
        self.m.efeitos[0] = (0xFFFF, 0, 1.2)
        self.m.tocar(0, 1)
        self.rodar()
        self.assertEqual(len(self.enviados), 4)
        self.assertEqual(self.enviados[0][1], g7.pacote(100, 0))
        self.assertEqual(self.enviados[-1][1], g7.pacote(0, 0))
        self.assertAlmostEqual(self.enviados[-1][0], 1.2, places=2)

    def test_ganho(self):
        self.m.ganho = 0x8000
        self.m.efeitos[0] = (0xFFFF, 0xFFFF, 0)
        self.m.tocar(0, 1)
        self.m.atualizar()
        self.assertEqual(self.enviados[0][1], g7.pacote(50, 50))

    def test_apagar_para(self):
        self.m.efeitos[0] = (0xFFFF, 0, 0)
        self.m.tocar(0, 1)
        self.m.atualizar()
        self.t = 0.1
        self.m.apagar(0)
        self.m.atualizar()
        self.assertEqual(self.enviados[-1][1], g7.pacote(0, 0))

    def test_eixos(self):
        c = g7.converter
        self.assertEqual(c(0, (0, 65535), -32768, 32767), -32768)
        self.assertEqual(c(32768, (0, 65535), -32768, 32767), 0)
        self.assertEqual(c(65535, (0, 65535), -32768, 32767), 32767)

    def test_idiomas(self):
        self.assertEqual(g7.MENSAGENS["en"].keys(), g7.MENSAGENS["pt"].keys())
        self.assertEqual(g7.idioma({"LANG": "pt_BR.UTF-8"}), "pt")
        self.assertEqual(g7.idioma({"LANG": "en_US.UTF-8"}), "en")
        self.assertEqual(g7.idioma({"LC_ALL": "C", "LANG": "pt_BR.UTF-8"}), "en")
        self.assertEqual(g7.idioma({}), "en")

    def test_controle_ocupado_nao_encerra(self):
        """Outra ponte aberta: avisa uma vez e continua tentando."""
        tentativas = []

        def ocupado(*_):
            tentativas.append(1)
            if len(tentativas) == 3:
                raise KeyboardInterrupt
            raise OSError(errno.EBUSY, "busy")

        saida = io.StringIO()
        with mock.patch.multiple(g7, ponte=ocupado, achar_controle=lambda: ("a", "b")), \
                mock.patch.object(g7.time, "sleep"), \
                mock.patch.object(g7.sys, "argv", ["g7-vibra.py"]), \
                contextlib.redirect_stdout(saida), \
                self.assertRaises(KeyboardInterrupt):
            g7.main()
        self.assertEqual(saida.getvalue().strip(), g7.msg("ocupado"))


if __name__ == "__main__":
    unittest.main()
