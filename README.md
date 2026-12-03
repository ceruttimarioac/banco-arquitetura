# Banco — projeto de arquitetura

Projeto acadêmico em Python com PostgreSQL. Permite cadastrar contas, fazer login, simular depósitos, transferir valores e consultar saldo atual, saldo em uma data e histórico.

## Como executar

Tenha Python, Git e Docker com Docker Compose instalados. No Windows, deixe o Docker Desktop aberto.

Clone o repositório e crie um ambiente virtual:

```powershell
git clone [https://github.com/ceruttimarioac/banco-arquitetura.git](https://github.com/ceruttimarioac/banco-arquitetura.git)
cd banco-arquitetura
python -m venv .venv
```

No PowerShell, execute:

```powershell
docker compose up -d --wait
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Não é necessário ativar o ambiente virtual usando esses comandos.

No Linux ou macOS, use `.venv/bin/python` no lugar de `.\.venv\Scripts\python.exe`.

## Configuração do banco

O `compose.yml` inicia o PostgreSQL 17 com a configuração abaixo:

| Configuração | Valor |
|---|---|
| Host | `127.0.0.1` |
| Porta | `5432` |
| Banco | `banco_academico` |
| Usuário | `estudante` |
| Senha | `senha_local` |

O Docker cria o banco na primeira inicialização. Ao abrir a aplicação, as tabelas e o índice são criados automaticamente, sem executar scripts SQL manualmente.

As credenciais são apenas para uso local acadêmico.

### Alterar a conexão

A aplicação aceita estas variáveis de ambiente:

- `DB_HOST`
- `DB_PORT`
- `DB_NAME`
- `DB_USER`
- `DB_PASSWORD`

Exemplo no PowerShell:

```powershell
$env:DB_HOST = "127.0.0.1"
$env:DB_PORT = "5432"
$env:DB_NAME = "banco_academico"
$env:DB_USER = "estudante"
$env:DB_PASSWORD = "senha_local"

.\.venv\Scripts\python.exe app.py
```

As variáveis da aplicação não alteram a configuração do PostgreSQL. Os dados informados precisam corresponder ao banco existente.

Se a porta `5432` estiver ocupada, altere o mapeamento no `compose.yml` para:

```yaml
ports:
  - "127.0.0.1:5433:5432"
```

Depois, execute:

```powershell
docker compose up -d --wait
$env:DB_PORT = "5433"
.\.venv\Scripts\python.exe app.py
```

Alterar `POSTGRES_DB`, `POSTGRES_USER` ou `POSTGRES_PASSWORD` no Compose não reconfigura um banco já inicializado no volume.

### Comandos úteis

Verificar o banco:

```powershell
docker compose ps
```

Consultar os logs:

```powershell
docker compose logs postgres
```

Acessar o PostgreSQL pelo terminal:

```powershell
docker compose exec postgres psql -U estudante -d banco_academico
```

Dentro do `psql`, use `\dt` para listar as tabelas e `\q` para sair.

Encerrar o contêiner sem apagar os dados:

```powershell
docker compose down
```

Os dados ficam no volume `postgres_dados`. Não use `docker compose down -v` se quiser preservá-los. O volume não substitui backup.

## Como usar

1. Crie uma conta e guarde o número gerado.
2. Entre usando o número da conta e a senha.
3. Faça um depósito simulado para adicionar saldo.
4. Para testar uma transferência, crie outra conta e use o número dela como destino.
5. Consulte o saldo ou o histórico pelo menu.

### Valores

Use `10,50` ou `10.50` para representar R$ 10,50.

Sem separador, o valor está em centavos: `1050` representa R$ 10,50. Não use separador de milhar.

### Identificador do pedido

O identificador permite reconhecer uma operação já concluída e evitar sua duplicação.

- Nova operação: use um novo identificador.
- Repetição da mesma tentativa: use o mesmo identificador e os mesmos dados.
- Mesmo identificador com dados diferentes: o sistema rejeita o pedido.

Exemplo: `transferencia-001`.

### Saldo por data

Informe a data e o horário em UTC, no formato:

```text
AAAA-MM-DD HH:MM:SS
```

Pressione Enter sem informar uma data para consultar o saldo atual.

## Testes

Execute os comandos na raiz do projeto:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s testes -p "testes_*.py" -v
```

Para verificar a compilação, tratando os avisos dessa etapa como erros:

```powershell
.\.venv\Scripts\python.exe -W error -m compileall -q app.py banco.py conta_service.py seguranca.py testes
```

A verificação de compilação não substitui os testes de execução.

### Testes com PostgreSQL

Os testes de integração precisam da variável `TEST_DATABASE_URL`. Use um banco separado para testes, com permissão para criar schemas.

Crie o banco de testes apenas uma vez:

```powershell
docker compose exec postgres createdb -U estudante banco_testes
```

Configure a conexão e execute os testes:

```powershell
$env:TEST_DATABASE_URL = "postgresql://estudante:senha_local@127.0.0.1:5432/banco_testes"

.\.venv\Scripts\python.exe -m unittest discover -s testes -p "testes_*.py" -v
```

Se alterou a porta do PostgreSQL, ajuste também a URL.

Os testes de integração criam e removem um schema exclusivo no banco informado. Sem essa variável, eles são marcados como ignorados, e os demais testes continuam disponíveis.

## Estrutura

| Arquivo | Responsabilidade |
|---|---|
| `app.py` | Interface no terminal e validação das entradas. |
| `conta_service.py` | Sessão e regras de depósitos, transferências e consultas. |
| `banco.py` | Conexão e criação das tabelas. |
| `seguranca.py` | Geração e verificação dos hashes das senhas. |
| `compose.yml` | Configuração do PostgreSQL no Docker. |
| `testes/` | Testes de segurança e operações. |
| `arquitetura.md` | Decisões técnicas e limitações da solução. |

## Escopo

Os depósitos são simulados. O projeto demonstra validações, transações, bloqueios de contas e proteção contra pedidos duplicados.

Não implementa alta disponibilidade, backup automático ou infraestrutura bancária de produção. As decisões e limitações estão descritas em `arquitetura.md`.
