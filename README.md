# Refatoração arquitetural com IA

**Os três projetos foram refatorados e validados.** A skill `refactor-arch`
executa análise, auditoria com confirmação humana e transformação para MVC.
A [confirmação da Fase 3](reports/approval.md) foi recebida após a publicação
dos planos no commit `6d6dfbc`.

Entrega: skill idêntica nos três projetos, código MVC, auditorias originais,
resolução dos findings, testes reproduzíveis e logs de aplicações rodando.
O enunciado original não é versionado neste fork.

## Análise Manual

Leitura semântica dos três projetos no commit-base
`6d1ce6248c3e956801010a89d8bdaab48029bf30`, antes da construção da skill.
Caminhos nas tabelas são relativos ao respectivo projeto nesse commit.
Cada problema inclui classificação e justificativa. Relatórios completos
acrescentam evidências, recomendações e critérios de aceitação.

### Projeto 1 — code-smells-project

| ID | Severidade | Problema e relevância | Arquivo/linhas no commit-base |
|---|---|---|---|
| P1-F01 | CRITICAL | SQL Injection em autenticação e busca. Entrada pode alterar predicados de autenticação e consulta. | `models.py:105-113`<br>`models.py:285-299` |
| P1-F02 | CRITICAL | Segredo hardcoded e exposto no health. Qualquer cliente lê segredo; debug público agrava exposição. | `app.py:6-9`<br>`controllers.py:264-290` |
| P1-F03 | CRITICAL | Senhas em texto claro e nas respostas. Leitura de usuários ou do banco revela credenciais. | `models.py:72-103`<br>`models.py:122-130`<br>`database.py:75-83` |
| P1-F04 | CRITICAL | Admin sem autorização e execução de SQL arbitrário. Cliente anônimo pode ler ou destruir dados. | `app.py:47-78` |
| P1-F05 | HIGH | Conexão SQLite global mutável sem teardown. Transações e estado de requests podem interferir; lifecycle não fecha conexão. | `database.py:4-12`<br>`database.py:84-86` |
| P1-F06 | HIGH | Pedido sem rollback e reserva de estoque segura. Itens duplicados/quantidades negativas podem violar estoque; erro pode deixar transação parcial aberta. | `models.py:133-169` |
| P1-F07 | HIGH | Controllers com regras e efeitos de domínio. Fluxo de negócio depende de Flask e se dispersa entre controller e model. | `controllers.py:24-58`<br>`controllers.py:188-216`<br>`controllers.py:237-252` |
| P1-F08 | MEDIUM | Consultas N+1 ao listar pedidos. Custo de consultas cresce com pedidos e itens. | `models.py:171-232` |
| P1-F09 | MEDIUM | Validação inconsistente e tipos sem checagem. Entradas malformadas geram 500 ou gravam dados inconsistentes. | `controllers.py:24-58`<br>`controllers.py:64-93`<br>`controllers.py:111-125` |
| P1-F10 | MEDIUM | Erros repetidos expõem detalhes internos. Falhas internas vazam detalhes SQL e respostas tornam-se inconsistentes. | `controllers.py:5-22`<br>`controllers.py:60-61`<br>`app.py:77-78` |
| P1-F11 | LOW | Faixas de desconto sem nomes. A política comercial fica difícil de localizar e revisar. | `models.py:256-262` |
| P1-F12 | LOW | Serialização de produto duplicada. Alterar representação exige edições múltiplas suscetíveis a divergência. | `models.py:12-22`<br>`models.py:31-41`<br>`models.py:304-314` |

### Projeto 2 — ecommerce-api-legacy

| ID | Severidade | Problema e relevância | Arquivo/linhas no commit-base |
|---|---|---|---|
| P2-F01 | CRITICAL | Segredos hardcoded e dados de cartão no log. Logs expõem dados sensíveis e credenciais ficam no histórico. | `src/utils.js:1-7`<br>`src/AppManager.js:43-46` |
| P2-F02 | CRITICAL | Pseudo-hash base64 e senha padrão. Proteção de senhas é inexistente e valores diferentes podem colidir. | `src/utils.js:17-22`<br>`src/AppManager.js:66-69`<br>`src/AppManager.js:18-18` |
| P2-F03 | CRITICAL | AppManager concentra todas as camadas. Viola separação MVC completamente e impede isolar domínio e persistência. | `src/AppManager.js:4-139` |
| P2-F04 | CRITICAL | Operações administrativas e exclusão públicas. Anônimo acessa dados financeiros, exclui qualquer usuário ou associa matrícula à identidade de terceiro. | `src/AppManager.js:40-40`<br>`src/AppManager.js:73-80`<br>`src/AppManager.js:131-137` |
| P2-F05 | HIGH | Checkout sem unidade transacional. Falha após matrícula ou pagamento deixa persistência inconsistente; requisições podem intercalar operações. | `src/AppManager.js:50-74` |
| P2-F06 | HIGH | Exclusão permite órfãos. Relatórios e dados financeiros perdem vínculo de origem. | `src/AppManager.js:12-16`<br>`src/AppManager.js:131-135` |
| P2-F07 | MEDIUM | Relatório com N+1 e callbacks aninhados. Quantidade de consultas e complexidade de controle crescem com os registros. | `src/AppManager.js:83-126` |
| P2-F08 | MEDIUM | Corpo sem validação de tipos. Entrada card numérica lança exceção em callback e pode derrubar o processo. | `src/AppManager.js:29-46` |
| P2-F09 | MEDIUM | Erros SQLite ignorados ou classificados incorretamente. Pode haver sucesso falso, resposta incorreta ou exceção sem handler. | `src/AppManager.js:37-38`<br>`src/AppManager.js:57-60`<br>`src/AppManager.js:92-93`<br>`src/AppManager.js:133-135` |
| P2-F10 | MEDIUM | Cache global sem limite ou ciclo de vida. Memória retida cresce com usuários distintos e estado residual dificulta isolamento. | `src/utils.js:9-15`<br>`src/utils.js:25-25`<br>`src/AppManager.js:59-59` |
| P2-F11 | LOW | Nomes opacos no fluxo de checkout. Leitura e manutenção exigem reconstruir o significado de cada nome. | `src/AppManager.js:29-33` |
| P2-F12 | LOW | Estado e import sem uso. Estado morto sugere fonte de verdade inexistente e confunde leitores. | `src/AppManager.js:2-2`<br>`src/utils.js:9-10`<br>`src/utils.js:25-25` |

### Projeto 3 — task-manager-api

| ID | Severidade | Problema e relevância | Arquivo/linhas no commit-base |
|---|---|---|---|
| P3-F01 | CRITICAL | MD5 de senha e hash no DTO público. Hash fraco vaza ao cliente e facilita ataque offline. | `models/user.py:16-32`<br>`routes/user_routes.py:85-86`<br>`routes/user_routes.py:207-210` |
| P3-F02 | CRITICAL | Autenticação fictícia e privilégios controlados pelo cliente. Não há fronteira real de identidade ou privilégio; cliente escolhe papel administrativo. | `routes/user_routes.py:44-78`<br>`routes/user_routes.py:119-122`<br>`routes/user_routes.py:207-211` |
| P3-F03 | CRITICAL | Configuração com segredos fixos e debug público. Configuração insegura e exposição de credenciais se serviço for utilizado. | `app.py:11-13`<br>`app.py:33-34`<br>`services/notification_service.py:7-10` |
| P3-F04 | HIGH | Rotas acumulam acesso a dados e regras. Camadas nominais não permitem testar regras sem contexto Flask/DB. | `routes/task_routes.py:94-155`<br>`routes/report_routes.py:12-101`<br>`routes/user_routes.py:44-91` |
| P3-F05 | MEDIUM | N+1 em listagens e relatórios. Custo cresce com cardinalidade mesmo com organização em pastas. | `routes/task_routes.py:16-59`<br>`routes/report_routes.py:53-64`<br>`routes/report_routes.py:158-165`<br>`routes/user_routes.py:11-23` |
| P3-F06 | MEDIUM | Tipos e conteúdo não validados consistentemente. JSON de tipos inesperados e filtros textuais podem gerar 500. | `routes/task_routes.py:94-114`<br>`routes/task_routes.py:140-144`<br>`routes/task_routes.py:260-264`<br>`routes/report_routes.py:192-204` |
| P3-F07 | MEDIUM | Uso de APIs legacy/deprecated. Acumula dívida de compatibilidade e warnings; migração de datas descuidada pode quebrar comparações. | `routes/user_routes.py:29-29`<br>`routes/task_routes.py:67-67`<br>`models/user.py:14-14`<br>`models/task.py:16-17` |
| P3-F08 | LOW | Imports sem uso e agrupados. Ruído dificulta entender dependências reais. | `app.py:7-7`<br>`models/task.py:3-3`<br>`utils/helpers.py:3-7` |
| P3-F09 | LOW | DTO e cálculo de atraso duplicados. Mudança de representação ou política pode divergir entre endpoints. | `routes/task_routes.py:17-39`<br>`routes/task_routes.py:69-81`<br>`routes/user_routes.py:162-185`<br>`models/task.py:21-36` |

## Construção da Skill

A pasta `.claude/skills/refactor-arch/` foi copiada integralmente para cada
projeto. `SKILL.md` orquestra três fases sequenciais; seis referências Markdown
mantêm o conhecimento separado das instruções e um helper faz inventário sem
importar ou executar a aplicação.

| Recurso | Conteúdo |
|---|---|
| `SKILL.md` | Fases 1/2/3; pausa explícita após o relatório; validação e reauditoria |
| `references/project-analysis.md` | Heurísticas de linguagem, framework, banco, domínio e arquitetura |
| `references/anti-patterns.md` | 15 padrões, todas as severidades, evidências e falsos positivos |
| `references/audit-template.md` | Finding com arquivo/linhas, impacto, recomendação e aceitação |
| `references/mvc-guidelines.md` | Responsabilidades, composição, domínio, persistência e JSON como view |
| `references/refactoring-playbook.md` | 12 transformações com exemplos antes/depois e migrações |
| `references/validation.md` | Boot, contratos, segurança, atomicidade, consultas e rollback |
| `scripts/inventory.py` | Inventário auxiliar somente leitura, sem dependências externas |

O catálogo cobre SQL Injection, segredos, God Class, senhas inseguras,
autorização, transações, estado global, regras em handlers, N+1, validação,
erros, APIs deprecated, números mágicos, nomes/imports e duplicação.
A skill adapta transformações à stack detectada; não converte frameworks e não
atribui MVC apenas pela presença de pastas. O helper reconhece linguagens
adicionais, mas sua detecção é heurística e requer leitura semântica do agente.

Desafios resolvidos: o diretório ecommerce é um LMS; o Task Manager já tinha
pastas mas concentrava regras em handlers; SQLAlchemy/UTC exigiam migração
compatível com dados históricos. Na revisão de dependências, confirmou-se a
descontinuação de `node-sqlite3`: o adaptador final usa `node:sqlite`, Node 24+,
e preserva o contrato dos repositories. A descoberta foi incorporada às três
cópias das referências, mantendo portabilidade.

**Ferramenta usada nesta execução: Codex**, seguindo os SKILL.md e referências.
Não houve invocação separada de Claude Code; os comandos abaixo para esse CLI
são instruções de reprodução. Uma avaliação independente inicial, sem ler as
auditorias preparadas, confirmou detecção de stack, problemas e respeito à pausa.

## Resultados

### Auditoria original e validação final

| Projeto | Fontes/linhas antes | CRITICAL | HIGH | MEDIUM | LOW | Findings | Testes da aplicação | Contratos HTTP |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| code-smells-project | 4 / 780 | 4 | 3 | 3 | 2 | 12 | 15 | 19/19 |
| ecommerce-api-legacy | 3 / 180 | 4 | 2 | 4 | 2 | 12 | 11 | 3/3 |
| task-manager-api | 15 / 1158 | 3 | 1 | 3 | 2 | 9 | 10 | 22/22 |

**33 findings originais; 36 testes das aplicações + 5 do inventário aprovados;
44 contratos originais cobertos; 3/3 entry points iniciados por subprocesso.**
Os testes das aplicações fazem requisições HTTP reais em loopback e bancos
temporários. O SQL administrativo arbitrário permanece registrado como rota,
com recusa 403 esperada. Acesso autorizado comprova sucesso nas demais rotas.

| Evidência | Arquivos |
|---|---|
| Auditorias imutáveis no commit-base | [Projeto 1](reports/audit-project-1.md), [Projeto 2](reports/audit-project-2.md), [Projeto 3](reports/audit-project-3.md) |
| Resolução finding → implementação → teste | [Validação da Fase 3](reports/phase-3-validation.md) |
| Resumo automático, versões e 44 contratos | [phase-3-validation.json](reports/phase-3-validation.json) |
| Logs das suítes | [Flask e-commerce](reports/validation-project-1.log), [Node LMS](reports/validation-project-2.log), [Task Manager](reports/validation-project-3.log) |
| Chamadas HTTP (sem senhas/tokens) | [Projeto 1](reports/http-project-1.json), [Projeto 2](reports/http-project-2.json), [Projeto 3](reports/http-project-3.json) |
| Boot dos entry points reais | [boot-smoke.json](reports/boot-smoke.json), [log](reports/validation-boot.log) |
| Baseline executado em cópias legadas descartáveis | [baseline-http.json](reports/baseline-http.json) |
| Dependências npm | [Antes: 13 vulnerabilidades](reports/npm-audit-before.json), [depois: 0](reports/npm-audit-after.json) |

Não se afirma ausência absoluta de code smells ou certificação de segurança.
O resultado se limita aos casos e evidências registrados. O npm audit mede a
árvore npm consultada; não é uma auditoria de toda a aplicação ou do runtime.

### Estrutura antes/depois

| Projeto | Antes | Depois implementado |
|---|---|---|
| Flask e-commerce | app/controllers/models/database horizontais | `app.py` factory; `store/config`, `models/` por domínio, `services/`, controllers, routes e erros centrais |
| Express LMS | app, God Object AppManager, utils misturado | factory/bootstrap; config; models/repositories; serviços de checkout/relatório; controllers; router; segurança e erros |
| Flask Task Manager | models/routes/services/utils, regras nas rotas | factory/config; models preservados; repositories; services por domínio; controllers; views/serializers; rotas finas e auth |

O inventário original permanece ligado ao SHA auditado; os arquivos
`reports/inventory-after-project-*.json` descrevem o estado final, incluindo testes.

### Segurança, integridade e performance

- Queries parametrizadas e validação comum para create/update; erros públicos sanitizados.
- Senhas novas com scrypt/salt; nenhuma senha/hash nos DTOs. Legado Flask recebe
  rehash apenas após verificação bem-sucedida, ou na migração offline do e-commerce.
- Tokens Flask assinados e expirados, com usuário/papel consultado no servidor.
  No LMS, operações administrativas exigem credencial forte de ambiente; checkout
  existente exige a senha da identidade informada. Cadastro público não promove admin.
- Pedidos/checkout atômicos, rollback sob falhas injetadas, referências protegidas,
  estoque sem overselling e cancelamento que devolve estoque uma única vez.
- Consultas de pedidos: **2 SELECTs para 10 pedidos**, contra crescimento por
  pedido/item no legado. Relatório LMS: **7 → 1** no baseline registrado, mantendo
  uma consulta com 20 matrículas. Task list: **17 → 2**; summary: **19 → 6**.
  As massas antes/depois diferem; o teste de escala final comprova contagem constante.

### Checklist por projeto

| Verificação | Projeto 1 | Projeto 2 | Projeto 3 |
|---|---|---|---|
| Stack, domínio, fontes e linhas auditados | [x] | [x] | [x] |
| >=5 findings, >=1 crítico/alto, >=2 médios e >=2 baixos | [x] | [x] | [x] |
| Template, severidades e linhas no SHA original | [x] | [x] | [x] |
| APIs deprecated revisadas e substituídas quando aplicável | [x] | [x] | [x] |
| Relatório apresentado e confirmação humana recebida | [x] | [x] | [x] |
| Config, models, routes/views, controllers/services e erros separados | [x] | [x] | [x] |
| Boot HTTP real após refatoração | [x] | [x] | [x] |
| Todos os contratos originais e alterações de segurança testados | [x] | [x] | [x] |
| Regressão negativa, segurança e integridade verificadas | [x] | [x] | [x] |
| Reauditoria, resultados e limitações documentados | [x] | [x] | [x] |

## Como Executar

### Pré-requisitos e dependências

Git, Python 3.12 (runtime validado), Node.js **24+** e npm. Cada API Flask tem
ambiente separado e lock de versões resolvidas; o LMS não exige driver SQLite
nativo ou compilador. Para executar a skill por slash command, instalar e
autenticar Claude Code; em Codex, solicitar leitura explícita do SKILL.md.

Na raiz do repositório:

```bash
python3 -m venv code-smells-project/.venv
code-smells-project/.venv/bin/pip install -r code-smells-project/requirements.lock.txt
python3 -m venv task-manager-api/.venv
task-manager-api/.venv/bin/pip install -r task-manager-api/requirements.lock.txt
npm --prefix ecommerce-api-legacy ci
```

### Iniciar as aplicações

Executar cada bloco em seu próprio terminal, a partir da raiz do repositório.
Configuração é por ambiente; `.env.example` é referência e não é carregado
implicitamente. Não versionar chaves privadas ou usar senhas de demonstração em produção.

```bash
cd code-smells-project
export SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export PORT=5000
.venv/bin/python app.py
```

```bash
cd ecommerce-api-legacy
export ADMIN_TOKEN="$(node -e 'console.log(require("crypto").randomBytes(32).toString("hex"))')"
export DEMO_SEED=1
export DEMO_PASSWORD="$(node -e 'console.log(require("crypto").randomBytes(12).toString("hex"))')"
npm start
```

```bash
cd task-manager-api
export SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export PORT=5001
.venv/bin/python app.py
```

Health Flask: `GET /health`. Readiness LMS: `GET /api/admin/financial-report`
com `Authorization: Bearer <ADMIN_TOKEN>`. O modo demo do LMS cria dois cursos
e um usuário apenas se necessário; não apaga dados e não efetua cobranças reais.

Provisionar administrador Flask em terminal que tenha o mesmo SECRET_KEY e DB:

```bash
export ADMIN_PASSWORD="$(python3 -c 'import secrets; print(secrets.token_hex(12))')"
.venv/bin/flask --app 'app:create_app()' create-admin admin@example.com
```

O comando vale dentro de qualquer um dos projetos Flask. Fazer login usando
`email/senha` no e-commerce ou `email/password` no Task Manager e usar o token
retornado em `Authorization: Bearer <token>`. Cadastros comuns usam `POST
/usuarios` ou `POST /users`. Schemas e permissões estão no [guia de contratos](docs/contracts.md).

### Executar a skill nos três projetos

Partindo da raiz, executar um bloco por vez:

```bash
cd code-smells-project
claude "/refactor-arch"
```

```bash
cd ecommerce-api-legacy
claude "/refactor-arch"
```

```bash
cd task-manager-api
claude "/refactor-arch"
```

Alternativa no Codex: abrir o projeto e pedir **"Leia
.claude/skills/refactor-arch/SKILL.md e siga suas três fases neste projeto"**.
A Fase 2 sempre apresenta novo relatório e aguarda revisão antes de outra
refatoração. Não se pressupõe descoberta automática da pasta `.claude` pelo Codex.

### Reproduzir a validação final

```bash
python3 scripts/run_validation.py
python3 scripts/validate_delivery.py
```

O primeiro executa suítes, registra HTTP real, inicia os três entry points e
confere os 44 contratos originais; o segundo confere skill, referências,
severidades, contagens e linhas históricas, além dos resultados finais.
Todos usam bancos descartáveis e geram logs sem credenciais em `reports/`.
Para executar apenas um projeto Flask: dentro dele, `.venv/bin/python -W
error::DeprecationWarning -m unittest discover -s tests -v`. Para Node: `npm test`.

O baseline antigo pode ser reexecutado por `python3 scripts/capture_baseline.py`.
Ele extrai o SHA original, instala o lock npm antigo **somente na cópia
descartável**, usa os ambientes Python locais e nunca inicia o legado com dados
de produção. A instalação antiga pode exibir avisos; não usar esse lock no app final.

## Dados legados e limites

- E-commerce: com o app **parado**, executar `.venv/bin/python -m store.migration
  /caminho/loja.db`. Cria backup protegido `.pre-mvc.bak`, preserva IDs e troca
  senhas plaintext por hash. Duplicidades/órfãos/valores inválidos abortam sem
  substituir o original. Não sobrescreve backup existente. Teste automatizado
  verifica preservação e falha segura. Proteger também os backups antigos.
- Task Manager: schema/IDs originais são mantidos; MD5 é aceito **somente para
  verificar e rehash no login**. Não há novas senhas em MD5. A compatibilidade
  transitória deve ser removida após reset/migração dos usuários legados.
  Senhas novas e alterações usam o Padrão 6 com mínimo de 12 caracteres; 11
  caracteres são rejeitados e 12 são aceitos na superfície HTTP testada.
  Timestamps SQLite seguem a convenção histórica de UTC naive, explicitada em
  `utc_now()`, para evitar comparar aware com naive. `datetime.utcnow()` foi removido.
- LMS original usava banco em memória: dados de uma instância encerrada não
  podem ser recuperados. O app final usa `DATABASE` persistente; importação de
  exportações externas exige saneamento prévio. Pseudo-hashes antigos não
  identificam a senha original com segurança; usar `RESET_PASSWORD` e
  `node scripts/reset-password.js email@example.com` em ambiente administrativo.
- Pagamento é simulador injetável; notificações são uma porta injetável sem SMTP
  configurado. Não há gateway de cobrança ou envio de e-mail real nesta entrega.
- SQLite síncrono no LMS e serialização das transações atendem ao exercício;
  workloads maiores devem avaliar workers/banco servidor. Listagens preservam
  contratos legados sem paginação; tokens Flask não têm lista de revogação.
  O catálogo de produtos é público; usuários/pedidos exigem identidade e
  autorização por proprietário ou administrador. Não se alega segurança total.

## Referências oficiais

- [Skills do Claude Code](https://code.claude.com/docs/en/skills).
- [SQLAlchemy — Query.get legacy](https://docs.sqlalchemy.org/en/20/orm/queryguide/query.html#sqlalchemy.orm.Query.get).
- [Python — datetime.utcnow deprecated](https://docs.python.org/3.12/library/datetime.html#datetime.datetime.utcnow).
- [node-sqlite3 descontinuado pelo mantenedor](https://github.com/TryGhost/node-sqlite3).
- [API SQLite do Node](https://nodejs.org/api/sqlite.html).
