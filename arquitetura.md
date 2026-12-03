# Arquitetura

## Objetivo e estrutura

A solução reorganiza o sistema bancário em módulos pequenos, separando interface, regras de negócio, segurança e acesso aos dados. Para o trabalho acadêmico, o objetivo é demonstrar movimentações consistentes, consulta de saldo ao longo do tempo e uma estrutura simples de manter.

```text
Usuário → Aplicacao → ContaService → Banco → PostgreSQL no Docker
                          ↓
                      Seguranca
```

- `Aplicacao`: cadastro, login, menus e validação das entradas.
- `ContaService`: sessão, depósitos, transferências, saldo e histórico.
- `Banco`: conexão e criação das tabelas.
- `Seguranca`: geração e verificação dos hashes das senhas.

Python permite uma implementação direta, e o PostgreSQL oferece transações e bloqueios para proteger os dados financeiros. O Docker facilita reproduzir o ambiente local. Uma única aplicação dividida em módulos evita a complexidade desnecessária de serviços separados neste projeto.

## Integridade e segurança

Os valores são armazenados em centavos, com `int` no Python e `BIGINT` no banco, sem `float`. Depósitos geram entradas; transferências geram uma saída na origem e uma entrada no destino. Os tipos internos `credito` e `debito` são mantidos nos lançamentos.

A origem é sempre a conta autenticada. O usuário informa o destino, e o serviço valida valor positivo, existência das contas, saldo disponível e impede transferências para a própria conta. Letras em campos numéricos e outras entradas inválidas recebem mensagens de orientação.

A transferência ocorre em uma única transação: se qualquer etapa falhar, o pedido e seus lançamentos são desfeitos. As contas são bloqueadas com `FOR UPDATE`, em ordem crescente de número, para organizar escritas concorrentes e reduzir o risco de impasse entre transferências opostas.

Cada pedido tem um identificador único. A repetição com o mesmo identificador e os mesmos dados não movimenta o dinheiro novamente; dados diferentes com a mesma chave são rejeitados. Na interface atual, esse identificador é informado pelo usuário, para demonstrar o mecanismo. Uma nova chave representa uma nova operação.

As senhas utilizam PBKDF2-HMAC-SHA256 com 600.000 iterações e salt aleatório. As consultas são parametrizadas, e os horários são tratados em UTC. Sair da conta apaga a sessão da aplicação. Contas antigas sem hash são preservadas, mas não podem fazer login.

## Dados e consultas

| Tabela | Responsabilidade |
|---|---|
| `contas` | Identificação da conta, nome e hash da senha. |
| `operacoes` | Identificador único do pedido, tipo, origem, destino, valor e horário. |
| `movimentacoes` | Entradas e saídas vinculadas às contas e, para novos lançamentos, às operações. |

Uma conta possui várias movimentações. Um depósito gera um lançamento; uma transferência gera dois lançamentos ligados à mesma operação. Os registros antigos são preservados.

O saldo é calculado pelas entradas menos as saídas. Para consultar uma posição passada, são considerados apenas os lançamentos até o horário informado. Esse horário corresponde ao registro no sistema, não a uma data de movimentação retroativa. O índice em `movimentacoes(conta_id, data_hora)` apoia as consultas por conta e período.

## Falhas, desempenho e limites

As transações evitam transferências incompletas. Em falhas de conexão, o programa informa o problema e orienta consultar o histórico antes de repetir o pedido. A repetição da mesma tentativa deve reutilizar seu identificador.

A escolha de calcular o saldo pelos lançamentos mantém uma única fonte para o histórico financeiro, mas aumenta o trabalho das consultas conforme o histórico cresce. Os bloqueios protegem a consistência, mas fazem operações sobre a mesma conta aguardarem. O comportamento sob alta demanda precisa ser medido com testes de carga; o projeto não comprova desempenho de produção.

Se o PostgreSQL ficar indisponível, as operações que dependem dele não podem continuar. Não há alta disponibilidade, recuperação automática, backup automático, recuperação de senha ou limitação persistente de tentativas de login. O volume Docker preserva os dados entre recriações do contêiner, mas não substitui backup.

Depósitos são simulados e não possuem integração com uma fonte externa de dinheiro. Quem tem as credenciais do banco pode acessar os dados fora do menu. Para produção, seriam necessários controles de acesso mais restritos, gestão de segredos, proteção das conexões, monitoramento, backups testados e uma estratégia de disponibilidade.

## Testes, documentação e atendimento ao enunciado

Os testes unitários cobrem entradas inválidas, depósitos, transferências, saldo insuficiente e pedidos repetidos. Os testes de integração incluídos usam PostgreSQL para verificar os lançamentos e o desfazimento da transferência em caso de falha. A existência dos testes não substitui sua execução no ambiente final.

O projeto contempla a implementação em Python, o registro de créditos e débitos, a consulta de saldo em determinado momento e mecanismos de consistência e concorrência. A disponibilidade contínua e a capacidade sob alta demanda permanecem limitações explicitadas, não garantias implementadas.

Para concluir a entrega, é necessário publicar o código e toda a documentação em um repositório público no GitHub, manter o README com configuração, execução local e testes, e validar a versão final sem erros ou avisos. Este documento descreve a versão com depósitos e transferências e deve acompanhar os arquivos atualizados dessa versão.