import hashlib
import hmac
import secrets


class Seguranca:
    ITERACOES = 600000

    @classmethod
    def gerar_hash(cls, senha):
        if not isinstance(senha, str) or len(senha) < 8:
            raise ValueError("A senha precisa ter pelo menos 8 caracteres.")
        salt = secrets.token_bytes(16)
        resumo = hashlib.pbkdf2_hmac("sha256", senha.encode(), salt, cls.ITERACOES)
        return f"pbkdf2_sha256${cls.ITERACOES}${salt.hex()}${resumo.hex()}"

    @staticmethod
    def verificar(senha, armazenado):
        if not armazenado:
            return False
        algoritmo, iteracoes, salt, esperado = armazenado.split("$")
        if algoritmo != "pbkdf2_sha256":
            return False
        resumo = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(salt), int(iteracoes))
        return hmac.compare_digest(resumo.hex(), esperado)
