from datetime import datetime, timezone
from getpass import getpass
import re

import psycopg
from banco import Banco
from conta_service import ContaService


class Aplicacao:
    def __init__(self, servico):
        self.servico = servico

    @staticmethod
    def formatar_reais(valor):
        reais, centavos = divmod(abs(valor), 100)
        sinal = "-" if valor < 0 else ""
        return f"{sinal}R$ {reais},{centavos:02d}"

    @staticmethod
    def converter_valor(texto):
        texto = texto.strip()
        # Preserva a regra original: sem separador, o valor está em centavos.
        if re.fullmatch(r"[0-9]+", texto):
            digitos = texto
        elif re.fullmatch(r"[0-9]+[.,][0-9]{1,2}", texto):
            reais, centavos = re.split(r"[.,]", texto)
            digitos = reais + centavos.ljust(2, "0")
        else:
            raise ValueError("Valor inválido. Use 10,50 ou 10.50, sem separador de milhar. "
                             "Sem separador, 1050 representa R$ 10,50.")
        digitos = digitos.lstrip("0") or "0"
        if len(digitos) > 19:
            raise ValueError("O valor ultrapassa o limite permitido.")
        valor = int(digitos)
        if not 0 < valor <= ContaService.LIMITE:
            raise ValueError("O valor deve ser positivo e estar dentro do limite permitido.")
        return valor

    @staticmethod
    def converter_numero_conta(texto):
        texto = texto.strip()
        if not re.fullmatch(r"[0-9]+", texto):
            raise ValueError("Número de conta inválido. Digite somente números inteiros positivos.")
        digitos = texto.lstrip("0") or "0"
        if len(digitos) > 19:
            raise ValueError("Número da conta fora do limite permitido.")
        numero = int(digitos)
        ContaService.validar_numero_conta(numero)
        return numero

    def _ler_valor(self):
        while True:
            try:
                return self.converter_valor(input("Valor (10,50 ou 10.50; sem separador = centavos): "))
            except ValueError as erro:
                print(erro)

    def _ler_numero_conta(self, mensagem="Número da conta: "):
        while True:
            try:
                return self.converter_numero_conta(input(mensagem))
            except ValueError as erro:
                print(erro)

    @staticmethod
    def _ler_chave():
        while True:
            chave = input("Identificador único do pedido (até 100 caracteres): ").strip()
            if 1 <= len(chave) <= 100:
                return chave
            print("Informe um identificador com 1 a 100 caracteres.")

    @staticmethod
    def _ler_data():
        while True:
            texto = input("Até UTC (AAAA-MM-DD HH:MM:SS), ou Enter para atual: ").strip()
            if not texto:
                return None
            try:
                if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}", texto):
                    raise ValueError()
                return datetime.strptime(texto, "%Y-%m-%d %H:%M:%S").replace(
                    tzinfo=timezone.utc, microsecond=999999)
            except ValueError:
                print("Data inválida. Use AAAA-MM-DD HH:MM:SS com uma data e horário existentes.")

    def executar(self):
        while True:
            print("\n=== ACESSO ===\n1 - Acessar conta\n2 - Criar conta\n0 - Encerrar programa")
            opcao = input("Opção: ").strip()
            try:
                if opcao == "0":
                    return
                elif opcao == "1":
                    numero = self._ler_numero_conta()
                    conta = self.servico.entrar(numero, getpass("Senha: "))
                    try:
                        self._menu_conta(conta)
                    finally:
                        self.servico.sair()
                elif opcao == "2":
                    self._cadastrar()
                else:
                    print("Opção inválida. Digite 0, 1 ou 2.")
            except ValueError as erro:
                print(erro)
            except psycopg.Error:
                self.servico.sair()
                print("Falha no banco. Confira a conexão e o histórico antes de repetir pedidos.")

    def _cadastrar(self):
        while True:
            nome = input("Nome: ").strip()
            if nome:
                break
            print("O nome não pode ficar vazio.")
        while True:
            senha = getpass("Senha (mínimo 8 caracteres): ")
            if len(senha) < 8 or not senha.strip():
                print("Use pelo menos 8 caracteres; a senha não pode conter apenas espaços.")
                continue
            if senha != getpass("Confirme a senha: "):
                print("As senhas não conferem. Digite novamente.")
                continue
            break
        conta = self.servico.cadastrar(nome, senha)
        del senha
        print(f"\nConta criada!\nNúmero da conta: {conta['id']}\nNome: {conta['nome']}")
        input("Pressione Enter para voltar ao login...")

    def _menu_conta(self, conta):
        while True:
            print(f"\n=== Conta {conta['id']} - {conta['nome']} ===")
            print("1 - Depositar\n2 - Transferir\n3 - Saldo\n4 - Histórico\n0 - Sair da conta")
            opcao = input("Opção: ").strip()
            try:
                if opcao == "0":
                    return
                elif opcao == "1":
                    valor = self._ler_valor()
                    chave = self._ler_chave()
                    numero, criado = self.servico.depositar(valor, chave)
                    self._mostrar_resultado(numero, criado)
                elif opcao == "2":
                    destino = self._ler_numero_conta("Número da conta de destino: ")
                    if destino == conta["id"]:
                        print("Não é permitido transferir para a própria conta.")
                        continue
                    valor = self._ler_valor()
                    chave = self._ler_chave()
                    numero, criado = self.servico.transferir(destino, valor, chave)
                    self._mostrar_resultado(numero, criado)
                elif opcao == "3":
                    print(self.formatar_reais(self.servico.consultar_saldo(self._ler_data())))
                elif opcao == "4":
                    self._mostrar_historico()
                else:
                    print("Opção inválida. Digite 0, 1, 2, 3 ou 4.")
            except ValueError as erro:
                print(erro)

    @staticmethod
    def _mostrar_resultado(numero, criado):
        situacao = "realizada com sucesso" if criado else "já realizada; não foi repetida"
        print(f"Operação {numero}: {situacao}.")

    def _mostrar_historico(self):
        itens = self.servico.consultar_historico()
        if not itens:
            print("Nenhuma movimentação.")
        for item in itens:
            if item["operacao_tipo"] == "deposito":
                descricao = "Depósito"
            elif item["operacao_tipo"] == "transferencia":
                if item["tipo"] == "debito":
                    descricao = f"Transferência enviada para conta {item['destino_id']}"
                else:
                    descricao = f"Transferência recebida da conta {item['origem_id']}"
            else:
                descricao = "Crédito antigo" if item["tipo"] == "credito" else "Débito antigo"
            print(f"{item['id']} | {item['data_hora']} | {descricao} | "
                  f"{self.formatar_reais(item['valor_centavos'])}")


def main():
    banco = None
    try:
        banco = Banco()
        Aplicacao(ContaService(banco)).executar()
    except (KeyboardInterrupt, EOFError):
        print("\nPrograma encerrado.")
    except psycopg.Error:
        print("Falha no PostgreSQL. Confira a conexão e o histórico antes de repetir pedidos.")
    finally:
        if banco is not None:
            banco.fechar()


if __name__ == "__main__":
    main()
