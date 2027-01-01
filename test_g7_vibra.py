#!/usr/bin/env python3
"""Testes da logica, sem controle conectado."""
import importlib.util
import pathlib
import unittest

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


if __name__ == "__main__":
    unittest.main()
