# ARCHITECTURE AUDIT REPORT — ecommerce-api-legacy

## Fase 1 — Análise

- Base: `6d1ce6248c3e956801010a89d8bdaab48029bf30`. Caminhos e linhas relativos à raiz de `ecommerce-api-legacy/` nesse commit.
- Stack: JavaScript / Express ^4.18.2 declarado, 4.22.1 no lock; sqlite3 ^5.1.6 declarado, 5.1.7 no lock. Runtime da aplicação não executado.
- Domínio: LMS: usuários, cursos, matrículas, pagamentos, checkout simulado e relatório financeiro.
- Arquitetura: God Object AppManager inicializa schema/seed, registra rotas, coordena checkout, executa SQL e monta relatórios; utils mistura configuração, cache e hash.
- Banco: SQLite; tabelas: audit_logs, courses, enrollments, payments, users.
- Escopo: 3 arquivos fonte / 180 linhas físicas. Inclui arquivos init vazios e seed; exclui skill, dependências, ambientes, git e bancos gerados.
- Entry point: `src/app.js`.
- Método: leitura semântica do código e inventário estático reproduzível em [inventory-project-2.json](inventory-project-2.json).
- Limites: nenhuma dependência instalada ou aplicação iniciada nesta fase. Não há resultados de boot, regressão ou CLI Claude Code; skill aplicada por leitura e raciocínio do agente Codex.

## Resumo

| CRITICAL | HIGH | MEDIUM | LOW | Total |
|---|---|---|---|---|
| 4 | 2 | 4 | 2 | 12 |

## Findings

### P2-F01 — [CRITICAL] Segredos hardcoded e dados de cartão no log (AP02)

- Arquivo: `src/utils.js:1-7`; `src/AppManager.js:43-46`.
- Evidência: Config contém credenciais/chave literais e checkout imprime cartão e chave.
- Impacto: Logs expõem dados sensíveis e credenciais ficam no histórico.
- Recomendação: Config por ambiente apenas quando necessária; remover log sensível (T02).
- Aceitação: Captura de logs no checkout não contém cartão, chave ou senha; nenhuma credencial literal em config.

### P2-F02 — [CRITICAL] Pseudo-hash base64 e senha padrão (AP04)

- Arquivo: `src/utils.js:17-22`; `src/AppManager.js:66-69`; `src/AppManager.js:18-18`.
- Evidência: badCrypto repete fragmento base64, descarta quase todo resultado; checkout aplica senha padrão se ausente e seed usa plaintext.
- Impacto: Proteção de senhas é inexistente e valores diferentes podem colidir.
- Recomendação: Hash com salt (scrypt) e senha obrigatória para cadastro; migrar/resetar legado (T04).
- Aceitação: Mesmo password gera salts distintos; senhas diferentes verificam corretamente; ausência não cria usuário padrão.

### P2-F03 — [CRITICAL] AppManager concentra todas as camadas (AP03)

- Arquivo: `src/AppManager.js:4-139`.
- Evidência: Classe reúne DB/schema, rotas, pagamentos, matrículas e relatório financeiro.
- Impacto: Viola separação MVC completamente e impede isolar domínio e persistência.
- Recomendação: Separar composition root, routes, controllers, serviços e repositories por domínio (T03).
- Aceitação: App importável sem listen; caso de checkout testa com repository/gateway injetados.

### P2-F04 — [CRITICAL] Operações administrativas e exclusão públicas (AP05)

- Arquivo: `src/AppManager.js:40-40`; `src/AppManager.js:73-80`; `src/AppManager.js:131-137`.
- Evidência: Relatório financeiro e DELETE não têm autorização; checkout usa usuário existente apenas por email, sem verificar senha.
- Impacto: Anônimo acessa dados financeiros, exclui qualquer usuário ou associa matrícula à identidade de terceiro.
- Recomendação: Autenticação verificável, autorização admin e identidade do checkout derivada do principal autenticado (T05).
- Aceitação: Anônimo/usuário comum recebem 401/403; checkout não assume identidade de terceiro pelo email.

### P2-F05 — [HIGH] Checkout sem unidade transacional (AP06)

- Arquivo: `src/AppManager.js:50-74`.
- Evidência: Usuário, matrícula, pagamento e auditoria são inseridos em callbacks sem BEGIN/rollback.
- Impacto: Falha após matrícula ou pagamento deixa persistência inconsistente; requisições podem intercalar operações.
- Recomendação: Unidade de trabalho transacional serializada por checkout, gateway simulado injetado (T06).
- Aceitação: Falhas injetadas em cada etapa e checkouts concorrentes não deixam escritas parciais.

### P2-F06 — [HIGH] Exclusão permite órfãos (AP06)

- Arquivo: `src/AppManager.js:12-16`; `src/AppManager.js:131-135`.
- Evidência: Schema não declara foreign keys; exclusão remove usuário e mantém matrículas/pagamentos.
- Impacto: Relatórios e dados financeiros perdem vínculo de origem.
- Recomendação: Foreign keys habilitadas e política explícita de restrição ou cascata transacional (T06).
- Aceitação: Excluir usuário com relações respeita política documentada; PRAGMA foreign_key_check não retorna órfãos.

### P2-F07 — [MEDIUM] Relatório com N+1 e callbacks aninhados (AP09)

- Arquivo: `src/AppManager.js:83-126`.
- Evidência: Busca matrículas por curso, usuário e pagamento por matrícula em loops.
- Impacto: Quantidade de consultas e complexidade de controle crescem com os registros.
- Recomendação: Consultas em lote/JOIN e montagem determinística do relatório (T08).
- Aceitação: Receita não duplica em JOIN; cursos vazios permanecem; query count não cresce por matrícula.

### P2-F08 — [MEDIUM] Corpo sem validação de tipos (AP10)

- Arquivo: `src/AppManager.js:29-46`.
- Evidência: Checa somente truthiness de alguns campos e chama startsWith em card sem exigir string; senha/email não são validados.
- Impacto: Entrada card numérica lança exceção em callback e pode derrubar o processo.
- Recomendação: Schema/validador de request, IDs positivos e strings com limites (T09).
- Aceitação: card numérico, corpo nulo/lista, email inválido e ID inválido geram 400 sem queda.

### P2-F09 — [MEDIUM] Erros SQLite ignorados ou classificados incorretamente (AP11)

- Arquivo: `src/AppManager.js:37-38`; `src/AppManager.js:57-60`; `src/AppManager.js:92-93`; `src/AppManager.js:133-135`.
- Evidência: Erro de banco pode virar 404; auditoria/exclusão ignoram err; enrollments.length é acessado sem conferir erro.
- Impacto: Pode haver sucesso falso, resposta incorreta ou exceção sem handler.
- Recomendação: Promisificar callbacks com propagação centralizada e mapear erros (T10).
- Aceitação: Erro de consulta/inserção é 500 sanitizado, sem sucesso falso ou unhandled exception.

### P2-F10 — [MEDIUM] Cache global sem limite ou ciclo de vida (AP07)

- Arquivo: `src/utils.js:9-15`; `src/utils.js:25-25`; `src/AppManager.js:59-59`.
- Evidência: Objeto global recebe uma chave por usuário sem limite/TTL e não há consumidor de leitura na aplicação.
- Impacto: Memória retida cresce com usuários distintos e estado residual dificulta isolamento.
- Recomendação: Remover cache sem uso ou encapsular dependência com capacidade e expiração (T07).
- Aceitação: Muitas operações de usuários distintos não acumulam estado ilimitado; testes não compartilham cache residual.

### P2-F11 — [LOW] Nomes opacos no fluxo de checkout (AP14)

- Arquivo: `src/AppManager.js:29-33`.
- Evidência: Variáveis u/e/p/cid/cc representam entidades e dados sensíveis em fluxo longo.
- Impacto: Leitura e manutenção exigem reconstruir o significado de cada nome.
- Recomendação: Renomear internamente; preservar usr/eml/pwd/c_id/card no contrato (T12).
- Aceitação: Payload legado continua aceito e código usa nomes do domínio.

### P2-F12 — [LOW] Estado e import sem uso (AP14)

- Arquivo: `src/AppManager.js:2-2`; `src/utils.js:9-10`; `src/utils.js:25-25`.
- Evidência: totalRevenue é importado/exportado e inicializado, mas não participa do cálculo financeiro.
- Impacto: Estado morto sugere fonte de verdade inexistente e confunde leitores.
- Recomendação: Remover estado/import morto e manter receita derivada de pagamentos (T12).
- Aceitação: Relatório mantém receita correta sem global totalRevenue.

## APIs deprecated

Nenhuma chamada a API deprecated confirmada nesses três arquivos. Buffer.from é API suportada; seu uso para pseudo-hash é inseguro, não deprecated. Express e sqlite3 têm versões resolvidas no package-lock, sem instalação executada.

## Contratos e plano para a Fase 3

Criar factory Express importável; aguardar inicialização do banco antes de listen; config, repositories de usuários/cursos/matrículas/pagamentos, serviço de checkout, controllers, routers e middleware central de erros. Manter POST /api/checkout e seus campos usr/eml/pwd/c_id/card, GET /api/admin/financial-report e DELETE /api/users/:id. Mudanças propostas: exigir senha de novos usuários, proteger admin/delete com credencial verificável de ambiente, derivar identidade de usuário existente de autenticação em vez de email fornecido, remover log de cartão/chave e definir exclusão restrita quando houver vínculo financeiro. Preservar simulador de pagamento explicitamente como demonstração, sem cobrança real. Testar sucesso, recusa, rollback, concorrência e relatório. Seed só em modo demonstrativo explícito; banco de teste descartável; migração/reset de senhas legadas. O legado usa banco em memória: dados desaparecem ao encerrar o processo; não prometer backup de uma instância já encerrada.

### Inventário HTTP atual

Métodos implícitos HEAD/OPTIONS não contam como contratos explícitos. Paths abaixo são literais do fonte; não constituem validação de execução.

| Método | Path | Localização |
|---|---|---|
| POST | `/api/checkout` | `src/AppManager.js:28` |
| GET | `/api/admin/financial-report` | `src/AppManager.js:80` |
| DELETE | `/api/users/:id` | `src/AppManager.js:131` |

### Validação planejada e rollback

Após confirmação, criar testes de caracterização com banco temporário, executar boot HTTP real e todos os métodos/paths, casos de sucesso/erro e os testes de aceitação por finding. Registrar versões instaladas e saídas reais. Revisar diff por domínio, medir queries, injetar falhas transacionais e reauditar. Preservar auditoria original e anexar resolução/testes. Backup antes de migrar dados; reversão por commit próprio, sem force-push nem reset de trabalho do usuário.

## Confirmação

Status: **AGUARDANDO_CONFIRMACAO**.

Pergunta: **Confirma a Fase 3 deste plano de refatoração?**

Resposta humana: pendente. A solicitação inicial de implementar a tarefa não foi registrada como revisão dos relatórios ainda inexistentes.

Refatoração, boot e regressão: **NÃO EXECUTADOS nesta fase**.


## Resultado da Fase 3

**CONCLUÍDA após confirmação humana “sim”.** O checkpoint pendente acima é
registro histórico da Fase 2, antes da resposta do usuário. Ver
[confirmação](approval.md), [resolução de todos os findings e limitações](phase-3-validation.md)
e [resultados automáticos](phase-3-validation.json).
