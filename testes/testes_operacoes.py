"""Execute: python -m unittest -v testes_operacoes

Testes unitários não precisam de PostgreSQL ativo.
Para testar também transações reais, configure TEST_DATABASE_URL com a conexão
DE UM BANCO DE TESTES. Os testes criam e removem um schema exclusivo nesse banco.
Exemplo de URL: postgresql://estudante:senha_local@127.0.0.1:5432/banco_testes
"""
import os
import unittest
from unittest.mock import MagicMock, patch
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from app import Aplicacao
from banco import Banco
from conta_service import ContaService


class TesteEntradas(unittest.TestCase):
    def test_valores_validos(self):
        for texto, esperado in [("10,50", 1050), ("10.50", 1050), ("10,5", 1050),
                                ("1050", 1050), (" 001 ", 1), ("0,01", 1)]:
            with self.subTest(texto=texto):
                self.assertEqual(Aplicacao.converter_valor(texto), esperado)

    def test_valores_invalidos(self):
        for texto in ["abc", "", " ", "0", "0,00", "-10", "1,234", "1.000,00",
                      "1.2.3", "NaN", "inf", "1e3", "R$ 10", "9" * 100]:
            with self.subTest(texto=texto):
                with self.assertRaises(ValueError):
                    Aplicacao.converter_valor(texto)

    def test_numero_conta_valido(self):
        self.assertEqual(Aplicacao.converter_numero_conta(" 0012 "), 12)

    def test_numero_conta_invalido(self):
        for texto in ["abc", "", "0", "-1", "1.5", "1,5", "9" * 100]:
            with self.subTest(texto=texto):
                with self.assertRaises(ValueError):
                    Aplicacao.converter_numero_conta(texto)

    @patch("builtins.input", side_effect=["abc", "0", "10,50"])
    @patch("builtins.print")
    def test_pede_valor_novamente(self, imprimir, entrada):
        self.assertEqual(Aplicacao(None)._ler_valor(), 1050)
        self.assertEqual(entrada.call_count, 3)

    @patch("builtins.input", side_effect=["31/02/2026", "2026-02-30 12:00:00", ""])
    @patch("builtins.print")
    def test_data_invalida_nao_encerra_programa(self, imprimir, entrada):
        self.assertIsNone(Aplicacao._ler_data())
        self.assertEqual(entrada.call_count, 3)


class TesteOperacoes(unittest.TestCase):
    def setUp(self):
        self.banco = MagicMock()
        self.conexao = self.banco.conexao
        self.servico = ContaService(self.banco)
        self.servico._conta = {"id": 2, "nome": "Origem"}
        self.conexao.execute.return_value.fetchone.return_value = {"id": 50}
        self.servico._pedido_anterior = MagicMock(return_value=None)
        self.servico._bloquear_contas = MagicMock()
        self.servico._saldo_da_conta = MagicMock(return_value=1000)
        self.servico._registrar_movimentacao = MagicMock()

    def test_deposito(self):
        self.assertEqual(self.servico.depositar(500, "dep-1"), (50, True))
        self.servico._bloquear_contas.assert_called_once_with(2, None)
        self.servico._registrar_movimentacao.assert_called_once_with(2, "credito", 500, 50)
        self.servico._saldo_da_conta.assert_not_called()

    def test_transferencia(self):
        self.assertEqual(self.servico.transferir(3, 400, "transf-1"), (50, True))
        self.servico._bloquear_contas.assert_called_once_with(2, 3)
        self.assertEqual(self.servico._registrar_movimentacao.call_args_list,
                         [unittest.mock.call(2, "debito", 400, 50),
                          unittest.mock.call(3, "credito", 400, 50)])

    def test_transferir_saldo_exato(self):
        self.assertEqual(self.servico.transferir(3, 1000, "exato"), (50, True))

    def test_saldo_insuficiente_nao_grava(self):
        with self.assertRaisesRegex(ValueError, "Saldo insuficiente"):
            self.servico.transferir(3, 1001, "sem-saldo")
        self.servico._registrar_movimentacao.assert_not_called()
        self.conexao.execute.assert_not_called()

    def test_sem_saldo_nao_transfere(self):
        self.servico._saldo_da_conta.return_value = 0
        with self.assertRaisesRegex(ValueError, "Saldo insuficiente"):
            self.servico.transferir(3, 1, "zero")
        self.servico._registrar_movimentacao.assert_not_called()

    def test_propria_conta(self):
        with self.assertRaisesRegex(ValueError, "própria conta"):
            self.servico.transferir(2, 100, "propria")
        self.conexao.transaction.assert_not_called()

    def test_destinos_invalidos(self):
        for destino in [0, -1, "abc", "3", 3.5, True, None, 2 ** 63]:
            with self.subTest(destino=destino):
                with self.assertRaises(ValueError):
                    self.servico.transferir(destino, 100, "destino")
        self.servico._registrar_movimentacao.assert_not_called()

    def test_valores_invalidos_nos_dois_processos(self):
        for valor in [0, -1, "abc", "100", 1.5, True, None, 2 ** 63]:
            for tipo in ["deposito", "transferencia"]:
                with self.subTest(valor=valor, tipo=tipo):
                    with self.assertRaises(ValueError):
                        if tipo == "deposito":
                            self.servico.depositar(valor, "valor")
                        else:
                            self.servico.transferir(3, valor, "valor")
        self.conexao.transaction.assert_not_called()

    def test_chaves_invalidas_nos_dois_processos(self):
        for chave in ["", "   ", None, 123, "a" * 101]:
            with self.subTest(chave=chave):
                with self.assertRaises(ValueError):
                    self.servico.depositar(100, chave)
                with self.assertRaises(ValueError):
                    self.servico.transferir(3, 100, chave)
        self.servico._registrar_movimentacao.assert_not_called()

    def test_sem_login(self):
        self.servico.sair()
        with self.assertRaisesRegex(ValueError, "login"):
            self.servico.depositar(100, "login")
        with self.assertRaisesRegex(ValueError, "login"):
            self.servico.transferir(3, 100, "login")

    def test_repeticao_nao_movimenta_novamente(self):
        self.servico._pedido_anterior.return_value = 50
        self.assertEqual(self.servico.depositar(100, "repetido"), (50, False))
        self.assertEqual(self.servico.transferir(3, 100, "repetido"), (50, False))
        self.servico._registrar_movimentacao.assert_not_called()
        self.servico._saldo_da_conta.assert_not_called()

    def test_falha_no_segundo_lancamento_propaga_erro(self):
        self.servico._registrar_movimentacao.side_effect = [None, RuntimeError("falha")]
        with self.assertRaisesRegex(RuntimeError, "falha"):
            self.servico.transferir(3, 100, "falha")
        # A exceção chega ao contexto da transação, responsável pelo rollback.
        saida = self.conexao.transaction.return_value.__exit__
        self.assertEqual(saida.call_args.args[0], RuntimeError)


class TesteConsultasDeProtecao(unittest.TestCase):
    def setUp(self):
        self.conexao = MagicMock()
        banco = MagicMock(conexao=self.conexao)
        self.servico = ContaService(banco)

    def test_bloqueia_em_ordem_crescente(self):
        self.conexao.execute.return_value.fetchone.return_value = {"id": 1}
        self.servico._bloquear_contas(9, 2)
        numeros = [chamada.args[1][0] for chamada in self.conexao.execute.call_args_list]
        self.assertEqual(numeros, [2, 9])

    def test_conta_inexistente(self):
        self.conexao.execute.return_value.fetchone.return_value = None
        with self.assertRaisesRegex(ValueError, "não encontrada"):
            self.servico._bloquear_contas(2, 9)

    def test_chave_repetida_com_mesmos_dados(self):
        anterior = {"id": 7, "tipo": "transferencia", "origem_id": 2,
                    "destino_id": 3, "valor_centavos": 100}
        self.conexao.execute.return_value.fetchone.return_value = anterior
        self.assertEqual(self.servico._pedido_anterior("x", "transferencia", 2, 3, 100), 7)

    def test_chave_repetida_com_dados_diferentes(self):
        anterior = {"id": 7, "tipo": "transferencia", "origem_id": 2,
                    "destino_id": 3, "valor_centavos": 100}
        for tipo, origem, destino, valor in [("deposito", 2, None, 100),
                                            ("transferencia", 8, 3, 100),
                                            ("transferencia", 2, 4, 100),
                                            ("transferencia", 2, 3, 200)]:
            with self.subTest(tipo=tipo, origem=origem, destino=destino, valor=valor):
                self.conexao.execute.return_value.fetchone.return_value = anterior
                with self.assertRaisesRegex(ValueError, "dados diferentes"):
                    self.servico._pedido_anterior("x", tipo, origem, destino, valor)

    def test_chave_antiga_nao_e_reutilizada(self):
        self.conexao.execute.return_value.fetchone.side_effect = [None, {"id": 5}]
        with self.assertRaisesRegex(ValueError, "antiga"):
            self.servico._pedido_anterior("antiga", "deposito", 2, None, 100)


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "Configure TEST_DATABASE_URL para testar PostgreSQL real.")
class TesteIntegracaoPostgreSQL(unittest.TestCase):
    def setUp(self):
        self.conexao = psycopg.connect(os.environ["TEST_DATABASE_URL"],
                                      autocommit=True, row_factory=dict_row)
        self.addCleanup(self.conexao.close)
        self.schema = "teste_" + uuid4().hex
        self.conexao.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(self.schema)))
        self.addCleanup(self._remover_schema)
        self.conexao.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema)))
        banco = Banco.__new__(Banco)
        banco.conexao = self.conexao
        banco.criar_tabelas()
        self.origem = self._criar_conta("Origem")
        self.destino = self._criar_conta("Destino")
        self.servico = ContaService(banco)
        self.servico._conta = {"id": self.origem, "nome": "Origem"}

    def _remover_schema(self):
        self.conexao.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(self.schema)))

    def _criar_conta(self, nome):
        return self.conexao.execute("INSERT INTO contas(nome) VALUES (%s) RETURNING id",
                                    (nome,)).fetchone()["id"]

    def _saldos(self):
        return (self.servico._saldo_da_conta(self.origem),
                self.servico._saldo_da_conta(self.destino))

    def test_depositar_e_transferir_saldo_exato(self):
        self.servico.depositar(1000, "deposito")
        self.servico.transferir(self.destino, 1000, "transferencia")
        self.assertEqual(self._saldos(), (0, 1000))
        self.assertEqual(len(self.servico.consultar_historico()), 2)

    def test_saldo_insuficiente_preserva_as_duas_contas(self):
        self.servico.depositar(1000, "deposito")
        with self.assertRaises(ValueError):
            self.servico.transferir(self.destino, 1001, "transferencia")
        self.assertEqual(self._saldos(), (1000, 0))

    def test_repeticoes_nao_duplicam_dinheiro(self):
        pedido, _ = self.servico.depositar(1000, "deposito")
        self.assertEqual(self.servico.depositar(1000, "deposito"), (pedido, False))
        pedido, _ = self.servico.transferir(self.destino, 1000, "transferencia")
        self.assertEqual(self.servico.transferir(self.destino, 1000, "transferencia"), (pedido, False))
        self.assertEqual(self._saldos(), (0, 1000))

    def test_mesma_chave_com_valor_diferente(self):
        self.servico.depositar(1000, "deposito")
        with self.assertRaisesRegex(ValueError, "dados diferentes"):
            self.servico.depositar(2000, "deposito")
        self.assertEqual(self._saldos(), (1000, 0))

    def test_destino_inexistente(self):
        self.servico.depositar(1000, "deposito")
        with self.assertRaisesRegex(ValueError, "não encontrada"):
            self.servico.transferir(9223372036854775807, 100, "transferencia")
        self.assertEqual(self._saldos(), (1000, 0))

    def test_erro_no_credito_desfaz_debito_e_pedido(self):
        self.servico.depositar(1000, "deposito")
        registrar_original = self.servico._registrar_movimentacao

        def falhar_no_destino(conta, tipo, valor, operacao):
            if conta == self.destino:
                raise RuntimeError("Falha simulada no crédito")
            registrar_original(conta, tipo, valor, operacao)

        with patch.object(self.servico, "_registrar_movimentacao", side_effect=falhar_no_destino):
            with self.assertRaises(RuntimeError):
                self.servico.transferir(self.destino, 400, "transferencia")
        self.assertEqual(self._saldos(), (1000, 0))
        pedido = self.conexao.execute("SELECT id FROM operacoes WHERE chave = %s",
                                      ("transferencia",)).fetchone()
        self.assertIsNone(pedido)
        # A mesma chave pode ser usada porque a tentativa anterior foi desfeita.
        self.servico.transferir(self.destino, 400, "transferencia")
        self.assertEqual(self._saldos(), (600, 400))


if __name__ == "__main__":
    unittest.main(verbosity=2)
