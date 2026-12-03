import os
import psycopg
from psycopg.rows import dict_row


class Banco:
    def __init__(self):
        self.conexao = psycopg.connect(
            host=os.getenv("DB_HOST", "127.0.0.1"),
            port=os.getenv("DB_PORT", "5432"),
            dbname=os.getenv("DB_NAME", "banco_academico"),
            user=os.getenv("DB_USER", "estudante"),
            password=os.getenv("DB_PASSWORD", "senha_local"),
            connect_timeout=5, autocommit=True, row_factory=dict_row)
        self.conexao.execute("SET TIME ZONE 'UTC'")
        self.conexao.execute("SET lock_timeout = '5s'")
        self.criar_tabelas()

    def criar_tabelas(self):
        with self.conexao.transaction():
            self.conexao.execute("""CREATE TABLE IF NOT EXISTS contas (
                id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                nome TEXT NOT NULL CHECK(length(trim(nome)) > 0),
                senha_hash TEXT)""")
            # Preserva as contas antigas, que não tinham senha.
            self.conexao.execute("ALTER TABLE contas ADD COLUMN IF NOT EXISTS senha_hash TEXT")
            self.conexao.execute("""CREATE TABLE IF NOT EXISTS movimentacoes (
                id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                conta_id BIGINT NOT NULL REFERENCES contas(id),
                tipo TEXT NOT NULL CHECK(tipo IN ('credito', 'debito')),
                valor_centavos BIGINT NOT NULL CHECK(valor_centavos > 0),
                solicitacao_id TEXT NOT NULL UNIQUE,
                data_hora TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp())""")
            self.conexao.execute("""CREATE INDEX IF NOT EXISTS idx_movimentacoes_conta_data
                ON movimentacoes(conta_id, data_hora)""")

            # Guarda o pedido completo. A chave impede repetir depósitos e transferências.
            self.conexao.execute("""CREATE TABLE IF NOT EXISTS operacoes (
                id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                chave TEXT NOT NULL UNIQUE CHECK(length(trim(chave)) > 0),
                tipo TEXT NOT NULL CHECK(tipo IN ('deposito', 'transferencia')),
                origem_id BIGINT NOT NULL REFERENCES contas(id),
                destino_id BIGINT REFERENCES contas(id),
                valor_centavos BIGINT NOT NULL CHECK(valor_centavos > 0),
                data_hora TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
                CHECK ((tipo = 'deposito' AND destino_id IS NULL)
                    OR (tipo = 'transferencia' AND destino_id IS NOT NULL
                        AND destino_id <> origem_id)))""")
            # As movimentações antigas continuam válidas e preservadas.
            self.conexao.execute("""ALTER TABLE movimentacoes
                ADD COLUMN IF NOT EXISTS operacao_id BIGINT REFERENCES operacoes(id)""")

    def fechar(self):
        self.conexao.close()
