# Criação de Skills — Refatoração Arquitetural Automatizada

Ao longo do curso você aprendeu o que são Skills e como elas permitem que um agente de IA atue como um especialista em tarefas específicas. Agora imagine o seguinte cenário: você herdou 3 projetos legados com problemas de arquitetura, segurança e qualidade de código. Revisar e corrigir tudo manualmente levaria dias.

Neste desafio, você vai criar uma Skill que automatiza esse processo — analisando, auditando e refatorando qualquer projeto para o padrão MVC, independente da tecnologia.

## Objetivo

Você deve entregar uma Skill capaz de:

- Analisar uma codebase detectando linguagem, framework e arquitetura atual
- Identificar anti-patterns e code smells, classificando por severidade com arquivo e linha exatos
- Gerar um relatório de auditoria estruturado com todos os achados
- Refatorar o projeto para o padrão MVC (Model-View-Controller), eliminando os problemas encontrados
- Validar o resultado garantindo que a aplicação continua funcionando após as mudanças

A skill deve ser agnóstica de tecnologia, funcionando com diferentes linguagens e frameworks.

## Contexto

### Definição de Severidades

Para padronizar a sua auditoria e os relatórios gerados pela IA, utilize a seguinte escala de classificação baseada em problemas de MVC e SOLID:

- **CRITICAL:** Falhas graves de arquitetura ou segurança que impedem o funcionamento correto, expõem dados sensíveis (ex: credenciais hardcoded, SQL Injection) ou violam completamente a separação de responsabilidades (ex: "God Class" contendo banco de dados, lógicas complexas e roteamento no mesmo arquivo).
- **HIGH:** Fortes violações do padrão MVC ou princípios SOLID que dificultam muito a manutenção e testes (ex: lógicas de negócio pesadas presas dentro de Controllers, forte acoplamento sem Injeção de Dependência, ou uso de estado global mutável em toda a aplicação).
- **MEDIUM:** Problemas de padronização, duplicação de código ou gargalos de performance moderada (ex: Queries N+1 no banco de dados, uso inadequado de middlewares, validações ausentes nas rotas).
- **LOW:** Melhorias de legibilidade, nomenclatura de variáveis ruins, ou "magic numbers" soltos pelo código.

### Exemplo de Uso no CLI

```bash
# Executar a skill no projeto com problemas
cd code-smells-project
claude "/refactor-arch"
```

```
================================
PHASE 1: PROJECT ANALYSIS
================================
Language:      Python
Framework:      Flask 3.1.1
Dependencies:  flask-cors
Domain:        E-commerce API (produtos, pedidos, usuários)
Architecture:  Monolítica — tudo em 4 arquivos, sem separação de camadas
Source files:  4 files analyzed
DB tables:     produtos, usuarios, pedidos, itens_pedido
================================
```

```
================================
ARCHITECTURE AUDIT REPORT
================================
Project: code-smells-project
Stack:   Python + Flask
Files:   4 analyzed | ~800 lines of code

## Summary
CRITICAL: 4 | HIGH: 5 | MEDIUM: 2 | LOW: 3

## Findings

### [CRITICAL] God Class / God Method
File: models.py:1-350
Description: Arquivo único contém toda lógica de negócio, queries SQL, validação e formatação para 4 domínios diferentes.
Impact: Impossível testar em isolamento, qualquer mudança afeta tudo.
Recommendation: Separar em models e controllers por domínio.

### [CRITICAL] Hardcoded Credentials
File: app.py:8
Description: SECRET_KEY hardcoded como 'minha-chave-super-secreta-123'
...

================================
Total: 14 findings
================================

Phase 2 complete. Proceed with refactoring (Phase 3)? [y/n]
> y
```

```
[... refatoração executada ...]

================================
PHASE 3: REFACTORING COMPLETE
================================
## New Project Structure
src/
├── config/settings.py
├── models/
│   ├── produto_model.py
│   └── usuario_model.py
├── views/
│   └── routes.py
├── controllers/
│   ├── produto_controller.py
│   └── pedido_controller.py
├── middlewares/error_handler.py
└── app.py (composition root)

## Validation
  ✓ Application boots without errors
  ✓ All endpoints respond correctly
  ✓ Zero anti-patterns remaining
================================
```

## Tecnologias obrigatórias

- **Ferramenta:** uma das três opções abaixo (não são aceitas outras ferramentas):
  - Claude Code
  - Gemini CLI
  - OpenAI Codex
- **Recurso:** Custom Skills (ou o equivalente na ferramenta escolhida)
- **Formato dos arquivos de referência:** Markdown
- **Projetos-alvo:** Python/Flask (2 projetos) e Node.js/Express (1 projeto) (fornecidos no repositório base)

> **Nota sobre a ferramenta:** Os exemplos deste documento usam o Claude Code (`.claude/skills/`) como referência, pois é a ferramenta utilizada no curso. Se você optar por Gemini CLI ou Codex, adapte o nome da pasta e o comando de invocação conforme a convenção dela — o conceito de skill e a estrutura interna (SKILL.md + arquivos de referência) permanecem os mesmos.

## Requisitos

### 1. Análise Manual dos Projetos

Antes de criar a skill, você deve entender os problemas que ela vai resolver.

**Tarefas:**

- Analisar o projeto `code-smells-project/` (Python/Flask — API de E-commerce)
- Analisar o projeto `ecommerce-api-legacy/` (Node.js/Express — LMS API com fluxo de checkout)
- Analisar o projeto `task-manager-api/` (Python/Flask — API de Task Manager)

Para cada projeto, identificar e documentar no mínimo 5 problemas, incluindo pelo menos:

- 1 de severidade CRITICAL ou HIGH
- 2 de severidade MEDIUM
- 2 de severidade LOW

Documentar os achados na seção "Análise Manual" do seu `README.md`

> **Dica:** Não precisa encontrar todos os problemas — foque nos que têm maior impacto arquitetural. Use os projetos como insumo para entender quais padrões sua skill precisa detectar.

> **Por que 3 projetos?** Dois são Python/Flask (com níveis de organização diferentes) e um é Node.js/Express. Sua skill precisa funcionar nos 3 para provar que é verdadeiramente agnóstica de tecnologia — lidando tanto com código completamente desestruturado quanto com projetos que já possuem alguma separação de camadas.

### 2. Criação da Skill

Agora que você conhece os problemas, crie uma skill que os detecte, gere um relatório de auditoria e corrija automaticamente.

**Tarefas:**

Criar a skill dentro do projeto `code-smells-project/` e implementar o SKILL.md com 3 fases sequenciais:

- **Fase 1 — Análise:** Detectar stack, mapear arquitetura atual, imprimir resumo
- **Fase 2 — Auditoria:** Cruzar código contra catálogo de anti-patterns, gerar relatório, pedir confirmação
- **Fase 3 — Refatoração:** Reestruturar para o padrão MVC, validar que funciona

Criar arquivos de referência em Markdown que forneçam à skill o conhecimento necessário para executar as 3 fases. Os arquivos devem cobrir **obrigatoriamente** as seguintes áreas de conhecimento:

| Área de conhecimento | O que deve conter |
|---|---|
| Análise de projeto | Heurísticas para detecção de linguagem, framework, banco de dados e mapeamento de arquitetura |
| Catálogo de anti-patterns | Anti-patterns com sinais de detecção e classificação de severidade |
| Template de relatório | Formato padronizado do relatório de auditoria (Fase 2) |
| Guidelines de arquitetura | Regras do padrão MVC alvo (camadas Models, Views/Routes e Controllers, responsabilidades de cada uma) |
| Playbook de refatoração | Padrões concretos de transformação para cada anti-pattern (com exemplos de código) |

> **Nota:** Você tem liberdade para organizar os arquivos de referência como preferir — pode usar os nomes e a quantidade de arquivos que fizer sentido para sua skill. O importante é que todas as 5 áreas de conhecimento estejam cobertas. O nome da skill (`refactor-arch`) e o arquivo `SKILL.md` são obrigatórios e não devem ser alterados. O path da skill segue a convenção da ferramenta escolhida (no Claude Code, por exemplo, é `.claude/skills/refactor-arch/`).

**Requisitos da skill:**

- Deve ser agnóstica de tecnologia — deve funcionar corretamente nos 3 projetos fornecidos, independente da stack ou nível de organização
- O catálogo de anti-patterns deve conter no mínimo 8 anti-patterns com severidade distribuída (CRITICAL, HIGH, MEDIUM, LOW)
- O catálogo deve incluir detecção de APIs deprecated — identificar uso de APIs obsoletas e recomendar o equivalente moderno
- O playbook deve ter no mínimo 8 padrões de transformação com exemplos de código antes/depois
- A Fase 2 deve pausar e pedir confirmação antes de modificar qualquer arquivo
- A Fase 3 deve validar o resultado (boot da aplicação + endpoints funcionando)

### 3. Execução da Skill

Execute sua skill nos 3 projetos e valide que ela funciona em todas as stacks.

#### Projeto 1 — code-smells-project (Python/Flask)

Invocar a skill no Claude Code:

```bash
claude "/refactor-arch"
```

> **Nota:** O comando acima é o exemplo com Claude Code. Se você estiver usando Gemini CLI ou Codex, utilize o comando equivalente para invocar uma skill na sua ferramenta.

- Verificar que a Fase 1 detecta corretamente a stack e imprime o resumo
- Verificar que a Fase 2 encontra no mínimo 5 dos problemas documentados na sua análise manual
- Confirmar a execução da Fase 3
- Verificar que a Fase 3:
  - Cria a estrutura de diretórios baseada em MVC
  - A aplicação inicia sem erros
  - Os endpoints originais continuam respondendo
- Salvar o relatório de auditoria (output da Fase 2) em `reports/audit-project-1.md`
- Commitar o código refatorado do projeto no repositório

#### Projeto 2 — ecommerce-api-legacy (Node.js/Express)

Prove que sua skill é reutilizável em outro projeto de backend, mas com stack diferente.

- Copiar a pasta `.claude/skills/refactor-arch/` para dentro de `ecommerce-api-legacy/`
- Invocar a skill:

```bash
cd ../ecommerce-api-legacy
claude "/refactor-arch"
```

- Verificar que as 3 fases executam corretamente neste projeto
- Salvar o relatório em `reports/audit-project-2.md`
- Commitar o código refatorado do projeto no repositório

#### Projeto 3 — task-manager-api (Python/Flask)

Agora o teste com um projeto Python/Flask que já possui alguma organização de camadas (models, routes, services, utils).

- Copiar a pasta `.claude/skills/refactor-arch/` para dentro de `task-manager-api/`
- Invocar a skill:

```bash
cd ../task-manager-api
claude "/refactor-arch"
```

- Verificar que:
  - A Fase 1 detecta corretamente Python/Flask como stack e identifica o domínio de Task Manager
  - A Fase 2 identifica problemas mesmo em um projeto parcialmente organizado
  - A Fase 3 melhora a estrutura sem quebrar a aplicação (todos os endpoints devem continuar respondendo)
- Salvar o relatório em `reports/audit-project-3.md`
- Commitar o código refatorado do projeto no repositório

> **Nota:** Este projeto já possui alguma separação de camadas, mas isso não significa que a arquitetura está adequada. A skill deve identificar tanto problemas de código (segurança, performance, qualidade) quanto oportunidades de melhoria arquitetural. Se houver mudanças estruturais necessárias, a skill deve propô-las e executá-las.

#### Validação

Para cada projeto refatorado, valide o seguinte checklist:

```markdown
## Checklist de Validação

### Fase 1 — Análise
- [ ] Linguagem detectada corretamente
- [ ] Framework detectado corretamente
- [ ] Domínio da aplicação descrito corretamente
- [ ] Número de arquivos analisados condiz com a realidade

### Fase 2 — Auditoria
- [ ] Relatório segue o template definido nos arquivos de referência
- [ ] Cada finding tem arquivo e linhas exatos
- [ ] Findings ordenados por severidade (CRITICAL → LOW)
- [ ] Mínimo de 5 findings identificados
- [ ] Detecção de APIs deprecated incluída (se aplicável)
- [ ] Skill pausa e pede confirmação antes da Fase 3

### Fase 3 — Refatoração
- [ ] Estrutura de diretórios segue padrão MVC
- [ ] Configuração extraída para módulo de config (sem hardcoded)
- [ ] Models criados para abstrair dados
- [ ] Views/Routes separadas para visualização ou roteamento
- [ ] Controllers concentram o fluxo da aplicação
- [ ] Error handling centralizado
- [ ] Entry point claro
- [ ] Aplicação inicia sem erros
- [ ] Endpoints originais respondem corretamente
```

> **Dica:** Se a skill não detectou problemas suficientes ou a refatoração falhou, ajuste os arquivos de referência e execute novamente. É normal precisar de 2-4 iterações.

## Entregável

Repositório público no GitHub (fork do repositório base) contendo:

- Skill completa em `.claude/skills/refactor-arch/` (dentro dos 3 projetos)
- Código refatorado dos 3 projetos (resultado da execução da Fase 3, commitado no repositório)
- Relatórios de auditoria em `reports/` (3 arquivos)
- `README.md` atualizado

### Estrutura do repositório

Faça um fork do repositório base contendo os três projetos com code smells.

> **Nota:** A estrutura abaixo usa Claude Code como exemplo (`.claude/skills/`). Se estiver usando outra ferramenta, adapte os caminhos conforme a convenção dela.

```
desafio-skills/
├── README.md                              # Sua documentação
│
├── code-smells-project/                   # Projeto 1 — Python/Flask (API de E-commerce)
│   ├── .claude/
│   │   └── skills/
│   │       └── refactor-arch/             # ← SUA SKILL AQUI
│   │           ├── SKILL.md
│   │           └── (arquivos de referência)
│   ├── app.py
│   ├── controllers.py
│   ├── models.py
│   ├── database.py
│   └── requirements.txt
│
├── ecommerce-api-legacy/                  # Projeto 2 — Node.js/Express (LMS API com checkout)
│   ├── .claude/
│   │   └── skills/
│   │       └── refactor-arch/             # ← CÓPIA DA SKILL
│   │           └── ...
│   ├── src/
│   │   ├── app.js
│   │   ├── AppManager.js
│   │   └── utils.js
│   ├── api.http
│   └── package.json
│
├── task-manager-api/                      # Projeto 3 — Python/Flask (API de Task Manager)
│   ├── .claude/
│   │   └── skills/
│   │       └── refactor-arch/             # ← CÓPIA DA SKILL
│   │           └── ...
│   ├── app.py
│   ├── database.py
│   ├── seed.py
│   ├── requirements.txt
│   ├── models/
│   ├── routes/
│   ├── services/
│   └── utils/
│
└── reports/                               # Relatórios gerados
    ├── audit-project-1.md                 # Saída da Fase 2 no projeto 1
    ├── audit-project-2.md                 # Saída da Fase 2 no projeto 2
    └── audit-project-3.md                 # Saída da Fase 2 no projeto 3
```

**O que você vai criar:**

- `.claude/skills/refactor-arch/` — A skill completa (SKILL.md + arquivos de referência)
- Código refatorado dos 3 projetos — resultado da execução da Fase 3, commitado no repositório
- `reports/audit-project-{1,2,3}.md` — Relatório de auditoria de cada projeto
- `README.md` — Documentação do seu processo

**O que já vem pronto:**

- `code-smells-project/` — API de E-commerce Python/Flask com code smells intencionais
- `ecommerce-api-legacy/` — LMS API Node.js/Express (com fluxo de checkout) e problemas de implementação
- `task-manager-api/` — API de Task Manager Python/Flask com organização parcial e problemas de segurança/qualidade

> **Dica:** Cada projeto contém problemas intencionais de diferentes severidades (CRITICAL, HIGH, MEDIUM, LOW), incluindo falhas de segurança, violações arquiteturais e problemas de qualidade de código. Parte do desafio é identificá-los por conta própria através da análise manual do código.

### README.md deve conter

**A) Seção "Análise Manual":**

- Lista dos problemas identificados manualmente em cada projeto
- Classificação por severidade
- Justificativa de por que cada problema é relevante

**B) Seção "Construção da Skill":**

- Decisões de design: como estruturou o SKILL.md e os arquivos de referência
- Quais anti-patterns incluiu no catálogo e por quê
- Como garantiu que a skill é agnóstica de tecnologia
- Desafios encontrados e como resolveu

**C) Seção "Resultados":**

- Resumo dos relatórios de auditoria dos 3 projetos (quantos findings por severidade em cada)
- Comparação antes/depois da estrutura de cada projeto
- Checklist de validação preenchido para cada projeto
- Screenshots ou logs mostrando as aplicações rodando após refatoração
- Observações sobre como a skill se comportou em stacks diferentes

**D) Seção "Como Executar":**

- Pré-requisitos (a ferramenta escolhida — Claude Code, Gemini CLI ou Codex — instalada e configurada)
- Comandos para executar a skill em cada projeto
- Como validar que a refatoração funcionou

### Ordem de execução sugerida

**1. Analisar os projetos manualmente**

Leia o código dos três projetos e documente os problemas encontrados.

**2. Criar a skill**

Escreva o SKILL.md e os arquivos de referência.

**3. Executar nos 3 projetos**

```bash
# Projeto 1
cd code-smells-project
claude "/refactor-arch"

# Projeto 2
cd ../ecommerce-api-legacy
claude "/refactor-arch"

# Projeto 3
cd ../task-manager-api
claude "/refactor-arch"
```

Salve a saída da Fase 2 de cada projeto em `reports/audit-project-{1,2,3}.md`.

**4. Iterar**

Se a skill não detectou problemas suficientes ou a refatoração falhou, ajuste os arquivos de referência e execute novamente. É normal precisar de 2-4 iterações.

## Critérios de Aceite

A skill deve atingir os seguintes mínimos em **todos os 3 projetos**:

| Critério | Requisito |
|---|---|
| Fase 1 detecta stack corretamente | OBRIGATÓRIO (3/3 projetos) |
| Fase 2 encontra >= 5 findings | OBRIGATÓRIO (3/3 projetos) |
| Fase 2 inclui pelo menos 1 CRITICAL ou HIGH | OBRIGATÓRIO (3/3 projetos) |
| Fase 3 aplicação funciona após refatoração | OBRIGATÓRIO (3/3 projetos) |

**IMPORTANTE:** Todos os critérios devem ser atingidos nos 3 projetos, não apenas em um!

> **Sobre o projeto 3 (task-manager-api):** Este projeto já possui alguma organização. "aplicação funciona" significa que a API inicia sem erros e todos os endpoints continuam respondendo corretamente.

## Referências

- [Claude Code: Skills](https://docs.anthropic.com/en/docs/claude-code/skills) — Documentação oficial sobre como criar e estruturar Skills
- [Claude Code: Overview](https://docs.anthropic.com/en/docs/claude-code/overview) — Visão geral do Claude Code e suas capacidades
- [The Complete Guide to Building Skills for Claude (PDF)](https://resources.anthropic.com/hubfs/The-Complete-Guide-to-Building-Skill-for-Claude.pdf) — Guia completo da Anthropic sobre construção de Skills
- [Equipping Agents for the Real World with Agent Skills](https://claude.com/blog/equipping-agents-for-the-real-world-with-agent-skills) — Blog oficial da Anthropic sobre Agent Skills

---

## Dicas Finais

- **Comece pela análise manual** — entender os problemas profundamente é essencial para criar uma skill que os detecte.
- **O SKILL.md é um prompt** — ele instrui o agente sobre o que fazer, enquanto os arquivos de referência fornecem o conhecimento de domínio.
- **Seja específico nos sinais de detecção** — "código ruim" não ajuda; "query SQL dentro de loop for" é acionável.
- **Teste incrementalmente** — não tente criar a skill perfeita de primeira.
- **A skill deve ser copiável** — se ela só funciona em um projeto específico, está acoplada demais. Teste nos 3 projetos para validar.
- **Projetos diferentes exigem adaptação** — a Fase 3 de um projeto já parcialmente organizado não vai ter as mesmas transformações de um monolito. Sua skill deve se adaptar ao contexto.
- **Pedir confirmação na Fase 2 é obrigatório** — o humano deve revisar o relatório antes de qualquer modificação.
- **Consulte as referências do curso** — revise a documentação oficial da ferramenta escolhida e os materiais das aulas para relembrar a estrutura e anatomia de uma skill.

---

## Estado desta entrega

As Fases 1 (análise) e 2 (auditoria estática) foram concluídas nos três projetos. A Fase 3 foi implementada e revalidada com verificações seguras em cópias temporárias nos três projetos. A revalidação isolada adicional mais recente confirmou: Projeto 1 — 26 testes, boot e dois probes HTTP seguros; Projeto 2 — instalação isolada de 191 pacotes, 18 testes, boot e dois probes HTTP seguros; Projeto 3 — 19 testes, boot e dois probes HTTP seguros. As verificações incluem health 200 e uma rota protegida sem autenticação retornando 401 em cada app. Os relatórios preservam separadamente evidências anteriores, incluindo os smokes mais amplos de 16/24 verificações HTTP (Projeto 1), três probes na execução anterior do Projeto 2 e 28 requisições/23 pares de rota (Projeto 3). As Fases 3 permanecem **INCOMPLETE nos três projetos**: migração/rotação operacional não verificada no Projeto 1; hash legado em banco persistente desconhecido no Projeto 2; contas dormentes com MD5 de estado desconhecido no Projeto 3. Não foram acessados bancos operacionais, credenciais persistentes ou serviços externos de pagamento/SMTP. Não há commit.

### Análise Manual

A lista abaixo resume problemas verificados no código-fonte original; a análise expandida, evidências e justificativas estão em [`reports/manual-audit.md`](reports/manual-audit.md). Não executei as rotas administrativas destrutivas ou de SQL arbitrário.

- **Projeto 1 — `code-smells-project` (Python/Flask, SQLite):** CRITICAL — execução de SQL arbitrário em rota HTTP (`app.py:59-78`); CRITICAL — reset de todas as tabelas (`app.py:47-57`); HIGH — SQL concatenado em operações comuns/login (`models.py:47-60` e outras); MEDIUM — quantidades negativas podem gerar pedido com total negativo e aumentar estoque (`models.py:139-166`); MEDIUM — pedido composto sem rollback explícito em falha intermediária (`models.py:148-168`); LOW — condição de lista vazia redundante (`controllers.py:198-201`); LOW — import não utilizado (`models.py:1-2`).
- **Projeto 2 — `ecommerce-api-legacy` (Node.js/Express, SQLite):** HIGH — checkout associa conta existente sem prova de identidade (`src/AppManager.js:28-42, 66-78`); HIGH — aprovação de pagamento simulada por prefixo (`src/AppManager.js:45-61`); HIGH — dados de pagamento/configuração em logs (`src/AppManager.js:40-47`); MEDIUM — gravações relacionadas sem transação (`src/AppManager.js:50-61`); MEDIUM — relatório com consultas por inscrição e sem limite (`src/AppManager.js:80-129`); LOW — import não utilizado (`src/AppManager.js:1-3`); LOW — listener acoplado ao módulo da aplicação (`src/app.js:1-30`).
- **Projeto 3 — `task-manager-api` (Python/Flask, Flask-SQLAlchemy, SQLite):** HIGH — payload pode alterar `role`/`active` sem autorização observável (`routes/user_routes.py:42-79, 92-125`); HIGH — senhas com MD5 (`models/user.py:27-32`); HIGH — serialização de usuário inclui senha/hash (`models/user.py:16-25` e callsites); MEDIUM — listagem ilimitada de tarefas com consultas por linha (`routes/task_routes.py:11-63`); MEDIUM — resumo carrega conjuntos completos e consulta tarefas por usuário (`routes/report_routes.py:12-101`); LOW — regra de atraso duplicada apesar de existir no modelo (`models/task.py:50-61` e rotas); LOW — imports não utilizados (`routes/task_routes.py:7`, `routes/report_routes.py:8`).

**Reauditoria estática complementar do checkout atual — Projeto 1 (2026-12-23):** além do snapshot original acima, foram identificados três findings MEDIUM novos — email de cadastro sem unicidade (`database.py:17-25`, `models.py:89-116`), atualização de produto que permite nome vazio (`controllers.py:26-63, 88-96`) e valores monetários calculados/armazenados em ponto flutuante (`controllers.py:46-53`, `database.py:7-50`, `services.py:52-71`) — e um LOW de falsa resposta 200 em corrida de atualização/exclusão (`controllers.py:88-103`, `models.py:52-65`). F-8 (paginação ausente além do limite fixo) permanece MEDIUM parcial; F-5 e F-11 continuam bloqueios operacionais HIGH sem comprovação. Contagem atual, incluindo carry-overs: 0 CRITICAL, 2 HIGH, 4 MEDIUM e 1 LOW; os 11 achados originais do Projeto 1 permanecem contagem histórica separada. Evidência e cenários completos em [`reports/audit-project-1.md`](reports/audit-project-1.md). Nenhum teste ou probe foi executado nesta reauditoria complementar.

**Reauditoria estática complementar do checkout atual — Projeto 2 (2026-12-23):** F-4 permanece HIGH e operacionalmente pendente (estado de hashes legados não confirmado); F-11 HIGH é bloqueio antes de injetar processador real, pois cobrança externa ocorre dentro da transação e não é revertida pelo rollback SQLite; F-12 MEDIUM identifica que limites do relatório não limitam toda a agregação/classificação SQL; F-13 MEDIUM identifica ponto flutuante binário nos valores monetários; F-14 LOW registra retenção sem purga de sessões expiradas/revogadas; F-15 LOW registra enumeração de e-mail pelo status 409 documentado. Contagem atual incluindo F-4: 0 CRITICAL, 2 HIGH, 2 MEDIUM e 2 LOW; F-10 permanece resolvido. Evidência e cenários completos em [`reports/audit-project-2.md`](reports/audit-project-2.md). Nenhum teste, boot, query, checkout ou pagamento foi executado nesta reauditoria complementar.

**Reauditoria estática complementar do checkout atual — Projeto 3 (2026-12-24):** F-2 HIGH permanece carry-over (contas persistentes com hashes MD5 dormentes não foram verificadas); F-12 MEDIUM registra responsabilidades de caso de uso, ORM, transação e DTO concentradas em `controllers.py`; F-13 MEDIUM identifica métodos de notificação sem chamada no fluxo de produção; F-14 MEDIUM registra corrida de email duplicado que pode virar HTTP 500; F-15 LOW registra `datetime.utcnow()` deprecated; F-16 LOW registra helpers/validadores órfãos e regra de senha obsoleta não usada pelo fluxo atual. Contagem atual incluindo F-2: 0 CRITICAL, 1 HIGH, 3 MEDIUM e 2 LOW; os 11 findings do snapshot original permanecem históricos. Evidências e compatibilidade em [`reports/audit-project-3.md`](reports/audit-project-3.md). Nenhum teste, boot, request ou acesso a banco persistente foi executado nesta reauditoria complementar; nenhuma alteração de código de aplicação foi feita.

### Construção da Skill

A skill distribuída está em `.claude/skills/refactor-arch/` nos três projetos; as árvores incluídas nesta entrega foram comparadas e são idênticas. O [`SKILL.md`](code-smells-project/.claude/skills/refactor-arch/SKILL.md) orquestra três fases sequenciais: (1) análise somente leitura da stack, dependências, camadas, rotas e comandos de validação; (2) auditoria somente leitura com evidências, cenários, severidade e relatório; (3) refatoração e validação apenas depois de aprovação humana explícita e específica para aquele projeto. A Fase 2 termina no gate: autorização geral ou autorização para outro projeto não libera mudanças neste projeto.

As cinco referências dão suporte a essa execução: [`project-analysis.md`](code-smells-project/.claude/skills/refactor-arch/references/project-analysis.md) delimita escopo e coleta evidências; [`anti-pattern-catalog.md`](code-smells-project/.claude/skills/refactor-arch/references/anti-pattern-catalog.md) organiza 12 padrões e a escala CRITICAL/HIGH/MEDIUM/LOW; [`report-template.md`](code-smells-project/.claude/skills/refactor-arch/references/report-template.md) padroniza o relatório e seus critérios de aceite; [`mvc-guidelines.md`](code-smells-project/.claude/skills/refactor-arch/references/mvc-guidelines.md) descreve responsabilidades e dependências entre camadas; e [`refactoring-playbook.md`](code-smells-project/.claude/skills/refactor-arch/references/refactoring-playbook.md) apresenta 12 transformações ilustrativas antes/depois. Os exemplos cobrem SQL parametrizado, extração de regras, transações, serialização sem credenciais, KDF de senha, consultas limitadas, validação, configuração segura, tradução de erros, limpeza de código e verificação de APIs deprecated; não são patches automáticos e exigem adaptação às versões e contratos do alvo.

MVC é usado como modelo de responsabilidades, não como imposição de nomes de diretório: transporte/rota → controller → service → repository/model → persistência. A skill aplica esse raciocínio a Flask com SQLite, Flask-SQLAlchemy/ORM e Express com SQLite. Ela exige verificar uma API suspeita contra a versão declarada ou instalada e fonte oficial antes de chamá-la de deprecated; quando a versão ou fonte não pode ser confirmada, registra a limitação sem transformar a suspeita em finding. Também diferencia inspeção estática de prova runtime, exige referências arquivo/linha, evita findings especulativos ou duplicados e proíbe reproduzir segredos.

As auditorias originais foram estáticas. As revalidações exercitaram código, testes seguros, boot e endpoints nos três projetos, mas isso não é uma execução da skill em runtime nem permite declarar que a skill foi testada como artefato executável. No Projeto 2, a execução independente anterior passou 18/18 testes (incluindo limites de cadastro 11/12 e login scrypt existente com senhas de 8 e 11 caracteres) e usou três probes; a revalidação isolada adicional mais recente também passou 18/18 e usou dois probes seguros. O escopo, os limites e a procedência das evidências estão registrados nos relatórios individuais; as Fases 3 continuam INCOMPLETE pelos bloqueios operacionais descritos abaixo.

### Resultados

| Projeto | Stack | Critical | High | Medium | Low | Total | Relatório |
|---|---|---:|---:|---:|---:|---:|---|
| 1 — `code-smells-project` | Python / Flask / SQLite | 2 | 4 | 3 | 2 | 11 | [`audit-project-1.md`](reports/audit-project-1.md) |
| 2 — `ecommerce-api-legacy` | Node.js / Express / SQLite | 0 | 4 | 3 | 2 | 9 | [`audit-project-2.md`](reports/audit-project-2.md) |
| 3 — `task-manager-api` | Python / Flask / Flask-SQLAlchemy / SQLite | 0 | 4 | 5 | 2 | 11 | [`audit-project-3.md`](reports/audit-project-3.md) |

#### Evidência da revalidação independente anterior — 2026-12-23

| Projeto | Testes / verificações recentes | Boot e smoke HTTP seguros | Escopo não coberto nesta revalidação |
|---|---|---|---|
| 1 — `code-smells-project` | 23 testes passaram; 4 probes HTTP. | `python app.py`, loopback e SQLite temporário; `/health` → 200, `/` sem token → 401, `POST /login` com `{}` → 400, `POST /usuarios` com `{}` → 400. O banner informou 5000, mas o listener observado foi `127.0.0.1:54676`. | A fixture de SQL destrutivo foi tornada inerte somente na cópia temporária; durante o smoke TCP não foram enviados fluxos válidos de escrita nem chamadas a rotas administrativas perigosas, e nenhuma migração operacional foi feita. A suíte usou ambiente de teste isolado. 24 verificações HTTP são evidência anterior separada. |
| 2 — `ecommerce-api-legacy` | A primeira tentativa de `npm ci` com `--prefix` a partir de `code-smells-project` falhou com `EUSAGE` (npm informou que o pacote raiz `ecommerce-phase3.iX9fv7@1.0.0` não constava no lockfile); a instalação corrigida na cópia temporária do Ecommerce instalou 191 pacotes. `npm test`: 18 passaram, 0 falharam, 0 skipped. | `node /tmp/ecommerce-phase3-smoke.js` iniciou `createApp` com SQLite em memória, seeds de teste, `environment=test` e pagamentos desabilitados; listener em `127.0.0.1` com porta efêmera. Smoke: `GET /api/health` → 200, relatório financeiro anônimo → 401, `DELETE /api/users/1` anônimo → 401. O DELETE só testou rejeição de autenticação, não excluiu dados. | Checkout não foi executado; nenhum pagamento externo, banco persistente, dado real ou credencial externa foi usado. Hashes legados em banco persistente continuam desconhecidos; verificação local não resolve esse bloqueio operacional. |
| 3 — `task-manager-api` | 19 testes passaram; testes em memória confirmaram cadastro/alteração: 11 caracteres → 400, 12 → aceito; após alteração a senha anterior falha. | `python app.py` em loopback com segredo e SQLite temporários; `/health` → 200, `/` sem autenticação → 401, `/tasks` sem autenticação → 401, `POST /login` com JSON vazio → 400. Listener observado em `127.0.0.1:54663`. | Limites da senha foram verificados pela suíte, não por requests TCP. Não foram rodados `init-db`/`seed.py`, SMTP nem DELETE bem-sucedido. 28 requisições HTTP são evidência anterior separada. |

#### Revalidação isolada adicional do checkout atual — 2026-12-23

| Projeto | Testes e instalação | Boot e probes HTTP seguros | Limites desta execução |
|---|---|---|---|
| 1 — `code-smells-project` | `python -m unittest -v`: **26 passaram**, 0 falharam; cerca de 5,1 s. Um `ResourceWarning` de conexão SQLite em teste não afetou a suíte. | Entry point `python app.py`, loopback `127.0.0.1:43101`, debug desabilitado, chave dummy e banco SQLite temporário. `GET /health` → **200** (`status: ok`, `database: connected`); `GET /relatorios/vendas` sem autenticação → **401**. | Foram apenas dois probes nesta execução. Não houve chamada às rotas administrativas, escrita válida, migração ou acesso a banco/segredo persistente. Os smokes anteriores permanecem separados nos relatórios. |
| 2 — `ecommerce-api-legacy` | `npm ci --no-audit --no-fund`: **191 pacotes**; `npm test`: **18 passaram**, 0 falharam, 0 skipped. A instalação exibiu avisos de dependências transitivas deprecated e `install-scripts` relativo a `sqlite3@5.1.7`; boot e testes passaram. | `NODE_ENV=production`, loopback `127.0.0.1:43102`, SQLite `:memory:`, seeds desabilitados e pagamentos desabilitados. `GET /api/health` → **200**; `GET /api/admin/financial-report?limit=1` sem autenticação → **401**. | Dois probes nesta execução; o DELETE anônimo 401 da revalidação anterior permanece registrado separadamente. Não houve checkout, seed, pagamento externo nem banco persistente; hashes legados continuam desconhecidos. |
| 3 — `task-manager-api` | `python -m unittest -v`: **19 passaram**, 0 falharam; cerca de 3,7 s. Os avisos de `datetime.utcnow()` reapareceram sem falhas. | Entry point `python app.py`, loopback `127.0.0.1:43103`, SQLite `sqlite://`, chave dummy e debug desabilitado. `GET /health` → **200**; `GET /tasks` sem bearer → **401**. | Dois probes nesta execução; os quatro probes anteriores e o smoke de 28 requisições permanecem como evidência separada. Não houve inicialização de banco persistente, seed, escrita válida ou chamada SMTP. |

Estas três execuções confirmam testes, boot local e apenas os contratos HTTP indicados, em instâncias temporárias; não encerram os bloqueios operacionais nem a Fase 3. As contagens da tabela acima são findings únicos dos snapshots de auditoria originais; não representam o número de riscos ainda abertos. O Projeto 2 recebeu um finding HIGH adicional na revisão atual (autorização do relatório financeiro), além dos quatro HIGH originais. Cada relatório preserva o snapshot inicial e separa dele as revisões e validações posteriores. Os planos de validação não foram executados na Fase 2. No Projeto 3, a busca atual não encontrou `Model.query.get()` nos arquivos inspecionados; as chamadas atuais usam `db.session.get()`. `datetime.utcnow()` permanece e gerou avisos de depreciação no runtime Python 3.14.6. Nenhuma depreciação foi afirmada sem verificação aplicável à versão.

### Comparação arquitetural: baseline, estado atual e pendências

A auditoria original permanece como baseline. A tabela distingue esse snapshot das implementações atuais e explicita o que ainda não foi demonstrado operacionalmente.

| Projeto | Antes (snapshot auditado) | Estado atual / pendências |
|---|---|---|
| 1 — E-commerce Flask | `app.py` misturava composição, rotas administrativas e inicialização; `controllers.py` misturava HTTP, validação e fluxo; `models.py` combinava SQL, regras e relatórios; `database.py` mantinha conexão global. | Refatoração incremental com factory/configuração e separação de rotas, controllers, services, models e database; SQL parametrizado e transação no pedido. Rotas perigosas respondem 410 sem acessar persistência. Revalidação isolada adicional mais recente: 26 testes, boot em cópia temporária e dois probes seguros (`/health` 200; relatório de vendas sem token 401). O relatório preserva os smokes anteriores de 4, 16 e 24 verificações HTTP. Migração de credenciais legadas e rotação de segredo/sessões operacionais não verificadas; Fase 3 INCOMPLETE. |
| 2 — LMS Express | `AppManager.js` concentrava handlers, SQLite, checkout, pagamentos e relatórios; `utils.js` reunia configuração/helpers/estado; `app.js` também iniciava o listener. | Estrutura separada em configuração, routes, controllers, services, repositories, database e server. Pagamentos ficam desabilitados por padrão e o modo demo é restrito a `development`/`test`. Revalidação isolada adicional mais recente: `npm ci` instalou 191 pacotes e 18/18 testes passaram; boot em `NODE_ENV=production`, SQLite `:memory:`, sem seeds e pagamento desabilitado; `/api/health` 200 e relatório financeiro anônimo 401. O relatório preserva o smoke anterior de três probes e a tentativa histórica de npm que falhou antes do retry. Avisos de instalação de `sqlite3@5.1.7` foram observados apesar do sucesso dos testes/boot. Hashes legados em banco persistente são desconhecidos. Fase 3 INCOMPLETE. |
| 3 — Task Manager Flask | Há `models/`, `routes/`, `services/` e `utils/`, mas rotas acumulavam validação, ORM, regras, serialização, loops e commits; configuração/startup ficavam em `app.py`. | Implementação atual inclui autenticação/autorização, serialização allowlist, paginação e validação compartilhada de senha nova com mínimo de 12 caracteres em cadastro e alteração. Revalidação isolada adicional mais recente: 19 testes passaram, incluindo limites 11/12 em cadastro/alteração; boot temporário e `/health` 200, `/tasks` sem bearer 401. O relatório preserva os quatro probes anteriores e o smoke de 28 requisições HTTP. A situação de contas dormentes com hashes MD5 em bases persistentes é desconhecida; Fase 3 INCOMPLETE. `datetime.utcnow()` segue como manutenção pendente. |

### Observações entre stacks

Os três projetos compartilham riscos que atravessam linguagens: entrada não confiável precisa ser validada; identidade e autorização devem ser verificadas no servidor; respostas e logs não devem revelar credenciais ou dados de pagamento; gravações relacionadas exigem consistência transacional; e coleções crescentes precisam de limites. A aplicação desses controles, porém, depende do acesso a dados e do ciclo de vida de cada stack: Flask/SQLite usa a composição e a conexão da aplicação; Express/SQLite separa handlers e persistência por módulos JavaScript; Flask-SQLAlchemy acrescenta semântica ORM e dependência de versão. Por isso, a skill trata MVC como fronteiras de responsabilidade comuns, não como uma receita única de diretórios ou APIs.

### Checklist dos critérios de aceite e evidências

| Critério | Projeto 1 — `code-smells-project` | Projeto 2 — `ecommerce-api-legacy` | Projeto 3 — `task-manager-api` |
|---|---|---|---|
| Fase 1 identifica stack e escopo | [x] Python / Flask / SQLite, conforme relatório | [x] Node.js / Express / SQLite, conforme relatório | [x] Python / Flask / Flask-SQLAlchemy / SQLite, conforme relatório |
| Fase 2 documenta ao menos 5 findings e um CRITICAL/HIGH | [x] 11 findings; 2 CRITICAL e 4 HIGH | [x] 9 findings; 4 HIGH | [x] 11 findings; 4 HIGH |
| Fase 3: evidência de funcionamento no escopo validado | [x] Revalidação isolada adicional: 26 testes, boot temporário e 2 probes seguros (`/health` 200; relatório de vendas anônimo 401). Smokes anteriores de 4, 16 e 24 verificações permanecem separados. Migração/rotação operacional não verificada; gate **INCOMPLETE**. | [x] Revalidação isolada adicional: 191 pacotes instalados, 18/18 testes, boot em `NODE_ENV=production` com SQLite in-memory e 2 probes seguros (health 200; relatório financeiro anônimo 401). DELETE anônimo 401 foi verificado em execução anterior e não excluiu dados. Hashes persistentes desconhecidos; gate **INCOMPLETE**. | [x] Revalidação isolada adicional: 19 testes, boot temporário, 2 probes seguros (`/health` 200; `/tasks` sem bearer 401); a suíte verificou limites de senha 11/12 em criação/alteração. Os quatro probes anteriores e 28 requisições permanecem como evidência separada. Contas dormentes com MD5 desconhecidas; gate **INCOMPLETE**. |

As contagens acima são snapshots históricos das auditorias originais, não uma contagem de problemas ainda abertos após as alterações. Somam 31 findings originais; o finding HIGH adicional do Projeto 2 está registrado na revisão atual do seu relatório. A seleção da seção [`Análise Manual`](reports/manual-audit.md) contextualiza parte dos achados originais e não adiciona findings.

**Resultado:** as Fases 1 e 2 foram concluídas nos três projetos. A revalidação isolada adicional mais recente observou testes, boot em loopback e dois probes HTTP seguros por app: Projeto 1 — 26 testes; Projeto 2 — instalação isolada com 191 pacotes e 18 testes; Projeto 3 — 19 testes. Nos Projetos 1 e 3, `/health` respondeu 200; no Projeto 2, `/api/health` respondeu 200. Uma rota protegida sem autenticação respondeu 401 em cada app; a suíte do Projeto 3 também confirmou senhas novas de 11 caracteres rejeitadas e de 12 aceitas em cadastro e alteração. Assim, há evidência local de boot/testes/probes nos 3/3 dentro do escopo seguro validado; isso não demonstra todo o comportamento de produção nem fecha os gates operacionais. As Fases 3 seguem **INCOMPLETE nos três projetos**: Projeto 1 depende de comprovação de migração de credenciais legadas e rotação/invalidação operacional; Projeto 2 depende de inventário agregado de formatos de hash persistentes e, se necessário, recuperação aprovada que preserve IDs/vínculos; Projeto 3 depende de verificar contas dormentes com MD5 e determinar recuperação/migração segura. A busca local autorizada por nomes `.db`, `.sqlite` e `.sqlite3` não encontrou arquivos nos caminhos de aplicação documentados nos relatórios; ela não cobriu caminhos alternativos definidos por ambiente nem deployments, e nenhum banco foi aberto ou teve seu conteúdo contado. Portanto, não há inventário agregado de contas/hash nem evidência para fechar esses gates. Nenhuma credencial real ou serviço externo foi acessado, e nenhuma migração operacional foi executada. Não houve commit nem push. Consulte os [relatórios individuais](reports/audit-project-1.md), [Projeto 2](reports/audit-project-2.md) e [Projeto 3](reports/audit-project-3.md) para evidência e limites específicos.

## Como Executar

### Invocar a skill

Com Claude Code instalado e configurado, inicie a sessão dentro do diretório do projeto que deseja analisar e invoque `/refactor-arch` como comando da sessão:

```bash
cd code-smells-project && claude
# No Claude Code: /refactor-arch
```

Para os demais projetos, use `cd ecommerce-api-legacy && claude` ou `cd task-manager-api && claude` e então digite `/refactor-arch`. Cada projeto contém sua cópia da skill. O procedimento de instalar/autenticar o Claude Code não é definido neste repositório. A skill faz as Fases 1 e 2 e para no gate; revise o relatório e dê aprovação explícita, específica ao projeto, antes de qualquer Fase 3.

### Projeto 1 — `code-smells-project`

Pré-requisitos e instruções detalhadas: [`code-smells-project/README.md`](code-smells-project/README.md). Requer Python 3.10+ e `pip`. Use ambiente virtual, instale os requisitos e configure segredo e banco SQLite locais; para testes, a suíte usa banco temporário isolado. Não use bancos com dados importantes.

```bash
cd code-smells-project
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export DATABASE_PATH="$(pwd)/loja.db"
export FLASK_SECRET_KEY="<configure-uma-chave-segura>"
python app.py
```

Em outra sessão com o mesmo ambiente virtual ativado, execute os testes documentados:

```bash
python -m unittest -v test_app
```

### Projeto 2 — `ecommerce-api-legacy`

Instruções do projeto: [`ecommerce-api-legacy/README.md`](ecommerce-api-legacy/README.md). `package.json` requer Node.js 18 ou superior; o banco SQLite é em memória e recebe seeds no boot. O processamento de pagamento fica desabilitado por padrão. Para iniciar a simulação somente em desenvolvimento, configure explicitamente `PAYMENT_MODE=demo`; ela não valida cartões nem realiza cobranças e não deve ser habilitada em produção.

```bash
cd ecommerce-api-legacy
node --version  # deve ser >= 18
npm install
npm start
```

Para a simulação local, em vez do último comando, use `PAYMENT_MODE=demo npm start`. Para testar:

```bash
npm test
```

### Projeto 3 — `task-manager-api`

Pré-requisitos, configuração e limitações: [`task-manager-api/README.md`](task-manager-api/README.md). Crie um ambiente virtual, instale as versões fixadas em `requirements.txt`, use uma chave Flask local fora do repositório e aponte para um SQLite isolado. `init-db` cria as tabelas; seed não é necessário. O relatório registra 19 testes aprovados, boot do entrypoint real com segredo/SQLite temporários e quatro probes HTTP seguros (`GET /health` → 200; `GET /` sem autenticação → 401; `GET /tasks` sem autenticação → 401; `POST /login` com JSON vazio → 400). A tabela de Resultados distingue essa revalidação independente das 28 requisições HTTP registradas em execução anterior.

```bash
cd task-manager-api
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
export FLASK_SECRET_KEY='<chave-local-forte>'
export DATABASE_URI='sqlite:///tasks-local.db'
python -m flask --app app init-db
python app.py
```

Com as dependências instaladas, o comando de teste documentado é:

```bash
python -m unittest -v test_app
```

Na revalidação independente atual, as dependências foram instaladas na cópia temporária, os 19 testes passaram e `python app.py` iniciou com debug desligado e SQLite temporário; os quatro probes seguros descritos acima passaram (três GETs e um POST). A política de senha também foi testada com 11 caracteres rejeitados e 12 aceitos tanto em cadastro como em alteração, usando banco in-memory. Nesta execução não foram rodados `init-db` ou `seed.py`, nem acessado `tasks.db`; o comando acima é uma instrução de execução, não o comando exato usado no smoke. A Fase 3 permanece INCOMPLETE porque o estado das contas dormentes com hashes MD5 em bases persistentes é desconhecido. Para os três projetos, use dados sintéticos e armazenamento/configuração isolados; não chame `/admin/reset-db` nem envie SQL para `/admin/query`.
