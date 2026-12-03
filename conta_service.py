from uuid import uuid4

from seguranca import Seguranca


class ContaService:
    LIMITE = 9223372036854775807

    def __init__(self, banco):
        self.banco = banco
        self._conta = None

    def cadastrar(self, nome, senha):
        if not isinstance(nome, str) or not nome.strip():
            raise ValueError("Informe o nome.")
        if not isinstance(senha, str) or not senha.strip():
            raise ValueError("Informe uma senha que não contenha apenas espaços.")
        senha_hash = Seguranca.gerar_hash(senha)
        return self.banco.conexao.execute(
            "INSERT INTO contas(nome, senha_hash) VALUES (%s, %s) RETURNING id, nome",
            (nome.strip(), senha_hash)
        ).fetchone()

    @classmethod
    def validar_numero_conta(cls, numero):
        if type(numero) is not int or not 0 < numero <= cls.LIMITE:
            raise ValueError("Número da conta inválido. Informe um inteiro positivo dentro do limite permitido.")

    def entrar(self, numero, senha):
        self.sair()
        self.validar_numero_conta(numero)
        if not isinstance(senha, str) or not senha:
            raise ValueError("Informe a senha.")
        conta = self.banco.conexao.execute(
            "SELECT id, nome, senha_hash FROM contas WHERE id = %s", (numero,)
        ).fetchone()
        if conta is None or not Seguranca.verificar(senha, conta["senha_hash"]):
            raise ValueError("Conta ou senha inválida.")
        self._conta = {"id": conta["id"], "nome": conta["nome"]}
        return dict(self._conta)

    def sair(self):
        self._conta = None

    def _numero(self):
        if self._conta is None:
            raise ValueError("Faça login primeiro.")
        return self._conta["id"]

    def _saldo_da_conta(self, numero, ate=None):
        sql = """SELECT COALESCE(SUM(CASE WHEN tipo = 'credito' THEN valor_centavos
            ELSE -valor_centavos END), 0) AS saldo
            FROM movimentacoes WHERE conta_id = %s"""
        parametros = [numero]
        if ate is not None:
            sql += " AND data_hora <= %s"
            parametros.append(ate)
        return int(self.banco.conexao.execute(sql, parametros).fetchone()["saldo"])

    def consultar_saldo(self, ate=None):
        return self._saldo_da_conta(self._numero(), ate)

    @classmethod
    def _validar_pedido(cls, valor, chave):
        if type(valor) is not int or not 0 < valor <= cls.LIMITE:
            raise ValueError("Informe um valor positivo em centavos dentro do limite permitido.")
        if not isinstance(chave, str) or not chave.strip():
            raise ValueError("Informe o identificador do pedido.")
        if len(chave.strip()) > 100:
            raise ValueError("O identificador deve ter no máximo 100 caracteres.")
        return chave.strip()

    def depositar(self, valor_centavos, chave):
        return self._executar_operacao("deposito", valor_centavos, chave)

    def transferir(self, destino, valor_centavos, chave):
        self._numero()
        self.validar_numero_conta(destino)
        if destino == self._numero():
            raise ValueError("Não é permitido transferir para a própria conta.")
        return self._executar_operacao("transferencia", valor_centavos, chave, destino)

    def _bloquear_contas(self, origem, destino):
        numeros = [origem] if destino is None else sorted([origem, destino])
        # Sempre bloqueia na mesma ordem, evitando que transferências opostas
        # segurem uma conta enquanto esperam indefinidamente pela outra.
        for numero in numeros:
            conta = self.banco.conexao.execute(
                "SELECT id FROM contas WHERE id = %s FOR UPDATE", (numero,)
            ).fetchone()
            if conta is None:
                raise ValueError("Conta de origem ou destino não encontrada.")

    def _pedido_anterior(self, chave, tipo, origem, destino, valor):
        conexao = self.banco.conexao
        # Serializa pedidos com a mesma chave, inclusive de contas diferentes.
        # O bloqueio é liberado automaticamente ao terminar a transação.
        conexao.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (chave,))
        anterior = conexao.execute(
            "SELECT * FROM operacoes WHERE chave = %s", (chave,)
        ).fetchone()
        if anterior is not None:
            if (anterior["tipo"] != tipo or anterior["origem_id"] != origem
                    or anterior["destino_id"] != destino
                    or anterior["valor_centavos"] != valor):
                raise ValueError("Identificador já utilizado com dados diferentes.")
            return anterior["id"]
        # Não permite reutilizar identificadores dos lançamentos do sistema antigo.
        antigo = conexao.execute(
            "SELECT id FROM movimentacoes WHERE solicitacao_id = %s", (chave,)
        ).fetchone()
        if antigo is not None:
            raise ValueError("Identificador já usado em uma movimentação antiga. Consulte o histórico.")
        return None

    def _registrar_movimentacao(self, conta, tipo, valor, operacao):
        # Cada lançamento tem sua própria chave interna. O identificador digitado
        # pelo usuário fica em operacoes e representa o pedido inteiro.
        self.banco.conexao.execute("""INSERT INTO movimentacoes
            (conta_id, tipo, valor_centavos, solicitacao_id, operacao_id)
            VALUES (%s, %s, %s, %s, %s)""",
            (conta, tipo, valor, str(uuid4()), operacao))

    def _executar_operacao(self, tipo, valor, chave, destino=None):
        origem = self._numero()
        chave = self._validar_pedido(valor, chave)
        conexao = self.banco.conexao
        # Se qualquer etapa falhar, o PostgreSQL desfaz o pedido inteiro:
        # nunca pode sair dinheiro da origem sem entrar no destino.
        with conexao.transaction():
            anterior = self._pedido_anterior(chave, tipo, origem, destino, valor)
            if anterior is not None:
                return anterior, False
            self._bloquear_contas(origem, destino)
            if tipo == "transferencia" and self._saldo_da_conta(origem) < valor:
                raise ValueError("Saldo insuficiente. A transferência não foi realizada.")
            operacao = conexao.execute("""INSERT INTO operacoes
                (chave, tipo, origem_id, destino_id, valor_centavos)
                VALUES (%s, %s, %s, %s, %s) RETURNING id""",
                (chave, tipo, origem, destino, valor)).fetchone()["id"]
            if tipo == "deposito":
                self._registrar_movimentacao(origem, "credito", valor, operacao)
            else:
                self._registrar_movimentacao(origem, "debito", valor, operacao)
                self._registrar_movimentacao(destino, "credito", valor, operacao)
            return operacao, True

    def consultar_historico(self):
        return self.banco.conexao.execute("""SELECT m.id, m.tipo, m.valor_centavos,
            m.data_hora, o.tipo AS operacao_tipo, o.origem_id, o.destino_id
            FROM movimentacoes m LEFT JOIN operacoes o ON o.id = m.operacao_id
            WHERE m.conta_id = %s ORDER BY m.data_hora, m.id""",
            (self._numero(),)).fetchall()
