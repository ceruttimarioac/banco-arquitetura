import unittest
from seguranca import Seguranca


class TesteSeguranca(unittest.TestCase):
    def test_hash_e_verificacao(self):
        primeiro = Seguranca.gerar_hash("exemplo123")
        segundo = Seguranca.gerar_hash("exemplo123")
        self.assertNotEqual(primeiro, segundo)
        self.assertNotIn("exemplo123", primeiro)
        self.assertTrue(Seguranca.verificar("exemplo123", primeiro))
        self.assertFalse(Seguranca.verificar("errada", primeiro))
        self.assertFalse(Seguranca.verificar("exemplo123", None))

    def test_senha_curta(self):
        with self.assertRaises(ValueError):
            Seguranca.gerar_hash("curta")


if __name__ == "__main__":
    unittest.main()
