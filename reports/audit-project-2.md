# Auditoria Arquitetural — ecommerce-api-legacy

- **Status da auditoria original (Fase 2):** concluída; naquele snapshot, nenhum arquivo da aplicação havia sido modificado.
- **Revisão/branch:** snapshot inicial indicava `work/refactor-arch-challenge`; SHA não registrado neste relatório.
- **Escopo:** `package.json`, `src/app.js`, `src/AppManager.js`, `src/utils.js`, `README.md` e `api.http`.
- **Stack:** Node.js (versão não declarada), Express `^4.18.2`, `sqlite3` `^5.1.6`; banco SQLite em memória conforme código e documentação examinados.
- **Domínio:** API de LMS para checkout, inscrição em cursos, pagamentos simulados, relatório financeiro e operações de usuário.
- **Arquivos examinados:** 6 arquivos listados no escopo.
- **Testes/boot descobertos:** o manifesto examinado declara `start`, mas não declara script de testes. Nenhum comando de instalação, teste ou boot foi executado nesta fase.

## Arquitetura atual e fluxo de requisição

- `src/app.js` configura Express/JSON e delega o cadastro de endpoints; também inicia o listener.
- `src/AppManager.js` concentra inicialização do SQLite/schema/seed, handlers HTTP, consultas SQL, lógica do checkout, cálculo/decisão simulada de pagamento, escrita de inscrição/pagamento/auditoria, relatório financeiro e exclusão de usuário.
- `src/utils.js` reúne configuração e helpers; há estado mutável no escopo do módulo e uma função de transformação de senha não apropriada para armazenamento de credenciais.
- Fluxo representativo: `POST /api/checkout` → valida campos básicos → localiza usuário por e-mail → decide resultado do pagamento a partir de prefixo do cartão → grava inscrição/pagamento/auditoria → responde. Transporte, política de identidade, domínio, persistência e integração/simulação de pagamento estão acoplados.
- Nenhum middleware de autenticação/autorização foi observado nos arquivos de composição e handlers examinados. Essa constatação é limitada ao escopo listado e não afirma comportamento de infraestrutura externa.

## Inventário de rotas (contrato observado no código-fonte)

| Método | Caminho | Handler/arquivo | Resposta/status evidenciados no código | Mutação/perigo/autorização |
|---|---|---|---|---|
| POST | `/api/checkout` | handler em `src/AppManager.js:28-78` | JSON de sucesso/erro; validação e erros variam conforme ramo | Cria usuário/inscrição/pagamento/auditoria; identidade por e-mail existente não é verificada; autorização não observada |
| GET | `/api/admin/financial-report` | handler em `src/AppManager.js:80-129` | JSON com dados financeiros; erros dependem dos callbacks SQL | Lê inscrições, pagamentos e usuários; autorização administrativa não observada |
| DELETE | `/api/users/:id` | handler em `src/AppManager.js:131-137` | Responde sucesso sem verificar claramente erro/resultado do DELETE | Exclui usuário; relações de inscrição/pagamento podem permanecer; autorização não observada |

O inventário é estático e não comprova boot ou resposta real em runtime.

## Achados (maior severidade primeiro)

### [HIGH] F-1 — Checkout de conta existente sem prova de identidade — `ecommerce-api-legacy/src/AppManager.js:28-42, 66-78`
- **Evidência:** a validação inicial não exige senha/token; o handler busca conta pelo e-mail recebido e, quando encontra uma conta existente, segue para a inscrição sem verificar uma credencial dessa conta.
- **Cenário/impacto:** uma requisição com o e-mail de uma pessoa existente e dados de checkout válidos pode associar a operação à conta dessa pessoa sem demonstrar que quem fez a requisição controla a conta.
- **Por que esta severidade:** é um bypass de autenticação em uma ação de checkout e alteração de dados relacionados a usuário.
- **Recomendação:** exigir sessão/autorização para contas existentes; separar cadastro de conta de compra e validar a identidade no servidor antes de associar inscrição ou pagamento.
- **Compatibilidade:** manter o endpoint e o fluxo público de compra apenas para uma identidade nova conforme política definida; recusar de forma segura a associação não autenticada a conta existente.

### [HIGH] F-2 — Resultado de pagamento tratado como aprovado por prefixo do cartão — `ecommerce-api-legacy/src/AppManager.js:45-61`
- **Evidência:** o caminho de pagamento decide o resultado com base no prefixo dos dados do cartão e grava inscrição/pagamento no banco; não há chamada a um processador de pagamentos observável nesse fluxo.
- **Cenário/impacto:** uma entrada que satisfaça a condição de prefixo pode produzir estado de pagamento aprovado e inscrição correspondente sem uma autorização financeira real.
- **Por que esta severidade:** o estado comercial e financeiro é controlado por dado do cliente sem confirmação de uma fonte de pagamento confiável.
- **Recomendação:** integrar processador real por serviço dedicado e aceitar confirmação assinada/verificável; se o fluxo for apenas demonstração, isolar o simulador e impedir que seu estado seja interpretado como pagamento real.
- **Compatibilidade:** preservar os campos e estados públicos documentados somente após mapear sua semântica; a aprovação simulada não deve permanecer no caminho de produção.

### [HIGH] F-3 — Dados de pagamento e configuração são enviados a logs — `ecommerce-api-legacy/src/AppManager.js:40-47`
- **Evidência:** o handler escreve dados de cartão e configuração de gateway no log durante o checkout. Os valores foram deliberadamente omitidos deste relatório.
- **Cenário/impacto:** usuários com acesso aos logs, ferramentas de observabilidade ou exportações podem obter dados de pagamento/configuração que não precisam para diagnosticar a requisição.
- **Por que esta severidade:** dados de pagamento e segredos/configuração cruzam uma fronteira de log e podem persistir em sistemas com retenção e acesso amplos.
- **Recomendação:** remover dados sensíveis dos logs; registrar somente identificadores não sensíveis/correlacionáveis e resultado redigido. Rotacionar qualquer credencial real que tenha sido efetivamente exposta.
- **Compatibilidade:** nenhuma mudança no contrato HTTP é necessária; logs passam a conter menos detalhes sensíveis.

### [HIGH] F-4 — Conta nova pode receber senha padrão e transformação fraca — `ecommerce-api-legacy/src/AppManager.js:66-72`; `src/utils.js:17-23`
- **Evidência:** o fluxo de criação aplica uma senha fallback quando o payload não fornece senha e passa o valor por `badCrypto`, uma transformação customizada baseada em fragmentos Base64, em vez de uma KDF para senhas.
- **Cenário/impacto:** contas criadas sem senha explícita podem compartilhar uma credencial padrão; a transformação não oferece o custo/resistência esperado contra tentativa offline caso o banco seja exposto.
- **Por que esta severidade:** compromete a autenticação de todas as contas afetadas e não preserva uma credencial individual forte.
- **Recomendação:** não criar contas com senha conhecida/fallback; usar fluxo de definição/recuperação de credencial e uma KDF adequada com salt, validação e migração explícita.
- **Compatibilidade:** checkout não deve inventar uma senha silenciosa; definir um fluxo de cadastro compatível e documentar a validação necessária.

### [MEDIUM] F-5 — Escritas do checkout não formam uma transação atômica — `ecommerce-api-legacy/src/AppManager.js:50-61`
- **Evidência:** inscrição, pagamento e registro de auditoria são gravados em passos/callbacks distintos sem fronteira transacional explícita; o callback da auditoria não impede a resposta de sucesso quando recebe erro.
- **Cenário/impacto:** falha após uma das gravações pode deixar inscrição sem pagamento/auditoria, ou a API pode confirmar sucesso mesmo com a última escrita falhando.
- **Por que esta severidade:** o fluxo envolve registros relacionados e estado financeiro, mas a inconsistência exige falha de persistência em um passo intermediário.
- **Recomendação:** coordenar as gravações em uma transação SQLite suportada pelo driver e só responder sucesso após todas as etapas terem sucesso; rollback e mapeamento de erro em falha.
- **Compatibilidade:** manter o status/payload de sucesso apenas para checkout integralmente persistido; falhas devem seguir o contrato de erro já definido.

### [MEDIUM] F-6 — Relatório financeiro realiza consultas por inscrição — `ecommerce-api-legacy/src/AppManager.js:80-129`
- **Evidência:** o handler percorre inscrições e realiza novas consultas de usuário/pagamento por linha, além das consultas iniciais; a resposta não apresenta paginação ou limite observável.
- **Cenário/impacto:** para `N` inscrições, o número de consultas cresce proporcionalmente ao número de inscrições e os resultados são acumulados em memória para a resposta.
- **Por que esta severidade:** custo e latência crescem com os dados de negócio, sem limite observado no endpoint administrativo.
- **Recomendação:** agregar com JOIN/consultas em lote e limitar/paginar resultados com ordenação estável; preservar os campos e o formato do relatório.
- **Compatibilidade:** definir parâmetros/defaults de paginação e preservar o shape por registro.

### [MEDIUM] F-7 — Exclusão de usuário ignora falha e não coordena registros relacionados — `ecommerce-api-legacy/src/AppManager.js:131-137`
- **Evidência:** o handler responde sucesso sem validar erro ou quantidade de linhas afetadas; o trecho não remove nem coordena inscrições/pagamentos associados.
- **Cenário/impacto:** um erro de SQL ou ID inexistente pode ser apresentado como exclusão bem-sucedida; quando há referências relacionadas, a aplicação pode manter dados órfãos ou inconsistentes.
- **Por que esta severidade:** a resposta não reflete o resultado real da operação e a integridade relacional pode ser afetada.
- **Recomendação:** validar erro e linhas afetadas, definir política explícita para relações associadas (restrição, anonimização ou exclusão coordenada) e aplicar transação conforme a política.
- **Compatibilidade:** manter sucesso apenas quando a operação ocorre conforme política; usar 404 para registro inexistente se esse contrato for adotado e documentado.

### [LOW] F-8 — Import de `totalRevenue` não utilizado no módulo de checkout — `ecommerce-api-legacy/src/AppManager.js:1-3`; `src/utils.js:25-30`
- **Evidência:** o símbolo é importado do utilitário, mas não aparece no fluxo/handlers examinados de `AppManager.js`; não se afirma que a exportação inteira seja inútil em todos os consumidores.
- **Cenário/impacto:** import sem uso adiciona ruído e sugere estado/funcionalidade de receita que não participa do relatório ou checkout observado.
- **Por que esta severidade:** limpeza localizada, sem efeito funcional direto confirmado.
- **Recomendação:** remover o import após confirmar referências no escopo completo de `src/`; se o contador for parte do domínio, substituir o estado global por agregação persistida e testável.
- **Compatibilidade:** nenhuma mudança de contrato HTTP esperada.

### [LOW] F-9 — Inicialização do listener acoplada ao módulo da aplicação — `ecommerce-api-legacy/src/app.js:1-30`
- **Evidência:** o mesmo módulo cria/configura a aplicação Express e inicia o listener; não foi observado ponto de composição separado no escopo examinado.
- **Cenário/impacto:** importar o módulo para teste ou reutilização pode iniciar o servidor como efeito colateral, dificultando testes isolados e composição por outro processo.
- **Por que esta severidade:** limita testabilidade/manutenção, sem falha funcional direta comprovada.
- **Recomendação:** exportar a aplicação sem iniciar o listener e mover o `listen` para um entrypoint de servidor separado.
- **Compatibilidade:** o comando de inicialização deve continuar iniciando o mesmo host/porta e as mesmas rotas.

## Revisão de APIs deprecated

- **APIs deprecated/removidas verificadas:** nenhuma confirmada no escopo estático.
- **Versões declaradas:** `package.json` declara Express `^4.18.2` e `sqlite3` `^5.1.6`; não foi identificado lockfile/resolução instalada no material examinado. Nenhuma API candidata foi promovida a deprecated sem confirmação para a versão efetiva.
- **Limitações:** nenhuma dependência foi instalada e nenhum guia oficial de migração foi consultado nesta fase; esta conclusão significa “nenhuma depreciação confirmada”, não “nenhuma depreciação existe”.

## Contagem de severidade

| Critical | High | Medium | Low | Total |
|---:|---:|---:|---:|---:|
| 0 | 4 | 3 | 2 | 9 |

## MVC proposto

- `src/config/`: configuração e conexão com SQLite validadas sem expor valores sensíveis.
- `src/routes/`: routers Express, métodos/URLs, middleware de autenticação/autorização e validação de transporte.
- `src/controllers/`: leitura de `req`, chamada a serviços e tradução para status/payload HTTP.
- `src/services/`: checkout, identidade, política de pagamento, transações e exclusão coordenada.
- `src/repositories/`: consultas parametrizadas, mapeamento SQL e agregações em lote.
- `src/server.js`: bootstrap/listener separado da criação/exportação da aplicação.
- `src/errors/` e logs: erros públicos seguros e diagnóstico interno sem cartão, token ou segredo.

## Plano de validação (não executado na Fase 2)

1. Configurar banco SQLite temporário/isolado; confirmar que nenhuma instância real ou arquivo persistente seja usado.
2. Adicionar/executar testes de unidade para identidade de conta, resultado de pagamento, senha, rollback de checkout e erros de DELETE.
3. Fazer boot somente após isolamento; exercitar métodos/status/shape dos três endpoints listados com dados sintéticos.
4. Testar negação sem credenciais para relatório/admin e operações de usuário, sem enviar dados de cartão reais nem imprimir configuração.
5. Verificar que falhas intermediárias não respondem sucesso nem deixam gravações parciais; registrar apenas resultados realmente observados.

## Gate de aprovação

Registro do gate histórico: ao concluir a Fase 2, nenhum código da aplicação havia sido alterado. Posteriormente, houve autorização específica para escopo limitado de pagamento demo e testes; as alterações e validações desse escopo estão registradas na seção pós-refatoração abaixo. Esse trabalho não incluiu integração real com processador.

> Registro histórico: as seções anteriores descrevem o snapshot da Fase 2 e não foram reescritas. O estado pós-refatoração observado está registrado abaixo.

## Estado pós-refatoração e validação — 2026-12-21

### Alterações e comportamento observados

- O modo de pagamento é `disabled` por padrão. Sem processador configurado, `POST /api/checkout` retorna HTTP 503 com `{ "msg": "Processamento de pagamento não configurado" }`, sem criar usuário, inscrição, pagamento ou auditoria.
- A simulação local só é habilitada explicitamente com `PAYMENT_MODE=demo`; ela segue baseada no prefixo do número fornecido e não valida cartões, contata adquirente ou efetua cobranças. Processadores falsos podem ser injetados nos testes. Nenhuma integração real foi adicionada.
- Essa alteração reduz o risco F-2 de aprovação simulada implícita em execução normal, mas não implementa processamento de pagamento real nem torna o modo `demo` apropriado para produção.
- A suíte pós-refatoração também passou por casos que exigem a senha correspondente ao associar checkout a uma conta existente (mitigação focal de F-1, não autenticação geral); verificam que a senha persistida tem formato `scrypt$` e que o payload de sucesso não contém a senha em texto puro nem o número do cartão; e exercitam rollback total após falha simulada de escrita (F-5).
- Para o relatório financeiro, o teste verifica `limit=1`, agregados de 101 inscrições e truncamento da lista de estudantes em 100; não mede quantidade de consultas. As chamadas de teste ao relatório retornam 200 sem credenciais, portanto não demonstram autorização administrativa — essa lacuna permanece fora do escopo.
- A exclusão de usuário é desativada com HTTP 410 antes de acessar a persistência (mudança segura relacionada a F-7). O teste de falha de checkout também confirma que o cartão não aparece no `console.error` capturado nesse caminho específico; isso não comprova a ausência de dados sensíveis em todos os caminhos de log.
- O README do projeto documenta o default seguro, o comando explícito para demo e suas limitações.

### Validação executada

- `npm test` executado em diretório temporário isolado, copiando o manifesto e os arquivos JavaScript de `src/`; dependências instaladas nesse diretório, sem acessar `node_modules` ignorado do repositório. A suíte usa SQLite em memória e dados sintéticos.
- Resultado: **11 testes passaram, 0 falharam**. Coberturas incluem modo desabilitado e demo explícito, processadores falsos aprovado/recusado, ausência de gravações em falha/recusa, payload de sucesso e hash de senha, rollback, relatório limitado, exclusão desativada, isolamento entre instâncias e JSON inválido.
- `node --check` para os quatro arquivos JavaScript alterados e `git diff --check` também foram executados e concluíram sem erros.
- O teste não valida adquirente, autorização de relatório/admin em infraestrutura externa ou comportamento de produção. A instalação temporária emitiu avisos de dependências obsoletas e do script de instalação do `sqlite3`; apesar disso, a suíte executou e passou.

## Revalidação da Fase 3 — 2026-12-22

### Validação de dependências, boot e smoke HTTP

- Ambiente isolado: Node.js `v26.13.1` e npm `11.20.0`; dependências instaladas a partir do manifesto/lockfile copiados para diretório temporário, sem usar `node_modules` do repositório. A primeira tentativa de instalação no contexto do prefixo falhou por contexto do lockfile; a instalação foi repetida a partir do diretório temporário do projeto e concluiu.
- Após a proteção do modo demo, dependências foram reinstaladas em diretório temporário isolado e `npm test` foi repetido: **12 testes passaram, 0 falharam, 0 ignorados**. `node --check` passou para `src/config.js` e `src/app.test.js`.
- A aplicação iniciou com SQLite em memória, bind em loopback e porta efêmera. Smoke não destrutivo: `GET /api/admin/financial-report?limit=1` sem credenciais retornou **HTTP 200**; o banco de teste estava vazio, portanto o resultado tinha agregados zerados e lista de estudantes vazia. O novo teste também iniciou a aplicação com ambiente `production`, confirmou `GET /api/admin/financial-report?limit=1` → **200** e `POST /api/checkout` → **503** com pagamento desabilitado.
- Não foram chamados processador externo, rotas de reset/SQL, exclusão, nem operações de escrita fora do banco em memória. A inicialização criou apenas os cursos de exemplo nesse banco descartável.

### Reavaliação dos achados CRITICAL/HIGH

- **F-1 — mitigado para o cenário original, sem autenticação geral:** o fluxo atual exige a senha correspondente para associar um checkout a uma conta existente, e a suíte cobre esse caso. Isso fecha o vetor específico descrito no achado original; não prova autorização para outras operações ou rotas.
- **F-2 — RESOLVIDO para o risco de simulação em produção:** `src/config.js:7-17` permite `PAYMENT_MODE=demo` somente quando o ambiente está explicitamente configurado como `development` ou `test`; sem ambiente permitido, ou com `production`, a configuração lança erro. Os testes cobrem esses casos (`src/app.test.js:80-103,105-109`). O boot de produção com pagamentos desabilitados foi testado: checkout retorna HTTP 503 (`src/app.test.js:111-125`). A simulação continua existindo apenas para desenvolvimento/teste; não foi integrada a um processador real. Esta proteção pressupõe que o deploy de produção mantenha `NODE_ENV=production`, como documentado no README.
- **F-3 — resolvido nos caminhos de checkout revisados:** o teste de falha confirma que o número do cartão não aparece no `console.error` capturado, e não foi observado log de cartão/configuração nos caminhos revisados. A verificação não cobre sistemas de log ou infraestrutura externa.
- **F-4 — resolvido para novas contas no código atual:** o fluxo usa hash scrypt com salt e comparação segura (`src/services.js:12-29,39-43`); não há senha fallback no checkout revisado. A compatibilidade de eventuais credenciais legadas em banco persistente não foi verificada; o verificador atual rejeita valores que não estejam no formato scrypt e não foi observada migração em `src/database.js:85-125`.
- **Novo achado [HIGH] — relatório financeiro sem autorização observável:** a rota `GET /api/admin/financial-report` não apresenta middleware/checagem de autenticação ou autorização nos caminhos revisados (`src/routes.js:13`, `src/controllers.js:17-20`, `src/repositories.js:45-111`); o smoke confirmou resposta 200 sem credenciais. A resposta em banco vazio não expôs registros, mas não elimina o risco em dados reais. Não foi demonstrado contrato externo de perímetro/autorização; manter aberto.

F-5 (atomicidade) tem cobertura de rollback nos testes; F-6 tem limite de resposta e agregação testados, sem medição do número de consultas; F-7 permanece desativado com rejeição fixa HTTP 410 antes de persistência. O registro de auditoria cobre caminhos de sucesso observados, mas falhas de credenciais inválidas e de pagamento recusado/não configurado não geram entrada de auditoria (`src/services.js:79-90,110-115`); isso é limitação de cobertura operacional, não evidência de um novo finding HIGH independente neste escopo.

### Gate da Fase 3

**Fase 3: INCOMPLETE.** Os testes, boot isolado e smoke não destrutivo descritos acima foram concluídos para a revisão anterior à implementação de autenticação/autorização, não para o código atual. F-2 foi resolvido pela restrição técnica do modo `demo` a `development`/`test`, com pagamento desabilitado em produção. A conclusão antiga de que o relatório financeiro respondia HTTP 200 sem credenciais é evidência histórica da revisão anterior e não descreve o código atual revisado estaticamente. A autenticação atual ainda não foi validada em runtime. Nenhuma validação foi feita contra banco persistente ou infraestrutura de produção.

## Revisão atual pós-autenticação — 2026-12-22

- **Revisão estática do controle de acesso:** `src/routes.js` mantém públicos apenas health, cadastro e login; aplica middleware Bearer antes das demais rotas; e aplica `requireAdmin` à área `/api/admin`, incluindo `/api/admin/financial-report`. A identidade atual deriva da sessão autenticada; o README documenta que checkout não aceita identidade do corpo e que a exclusão de usuário permanece desativada com 410. A autorização do relatório está **implementada no código-fonte revisado**; o finding HIGH de acesso sem autenticação está **mitigado no código**, mas não foi confirmado em runtime após a mudança.
- **Evidência de teste/boot:** os 12 testes, boot e smoke listados na seção anterior são anteriores às mudanças de autenticação. O smoke antigo que observou 200 sem credenciais é histórico. Nenhuma suíte, boot ou smoke foi executado após a implementação atual; a validação corrente permanece pendente.
- **Demais CRITICAL/HIGH:** o modo `demo` continua restrito a `development`/`test` e desabilitado por padrão; essa mitigação foi testada na revisão anterior. Novas credenciais usam scrypt e não há senha fallback no fluxo revisado. A presença/estado de hashes legados não-scrypt em qualquer banco persistente é desconhecida e nenhuma migração operacional foi feita; manter o risco de credenciais/compatibilidade pendente, sem tentar autenticar ou alterar dados existentes.
- **Gate após a revalidação de 2026-12-23:** testes atuais passaram em ambiente isolado, mas o boot pelo entrypoint e o smoke HTTP em processo separado ainda estão pendentes. Eventuais hashes legados operacionais também dependem de processo confiável. Nenhum banco persistente foi inspecionado, migrado ou alterado.

## Revalidação isolada atual — 2026-12-23

- O snapshot rastreado do Projeto 2 foi extraído para um diretório temporário com `git archive HEAD` (manifesto, lockfile, README e `src/`); dependências e artefatos ficaram fora do checkout. Não foi usado `node_modules` do repositório nem banco persistente.
- Ambiente: Node.js `v26.13.1`, npm `11.20.0`. `npm ci --no-audit --no-fund` concluiu com código 0 e instalou 191 pacotes. Houve avisos de dependências obsoletas e um aviso do npm sobre o script de instalação de `sqlite3@5.1.7`; registrar esse aviso como limitação do ambiente, apesar de a suíte ter executado.
- `npm test` executou `node --test src/app.test.js`: **17 testes passaram, 0 falharam, 0 ignorados**. A cobertura atual inclui rejeição de requisições anônimas às rotas protegidas, limite das rotas públicas de autenticação, proibição de elevar papel no cadastro, hash/digest e expiração/revogação de sessões, proteção do relatório financeiro conforme papel atual, pagamento desabilitado em produção, associação do checkout à identidade da sessão, hash scrypt, rollback e exclusão desativada.
- Os testes usam instâncias e dados sintéticos em memória; não chamam adquirente ou serviço externo de pagamento. A suíte comprova os comportamentos cobertos no processo de teste, mas não substitui o boot do entrypoint em processo separado.
- **Reavaliação atual de CRITICAL/HIGH:** F-1 (identidade do checkout) tem cobertura atual para rejeitar identidade fornecida pelo cliente e exigir a senha correspondente de conta existente; F-2 (pagamento demo) tem cobertura atual para modo seguro em produção e demo explicitamente restrito; F-4 (senha) tem cobertura atual para scrypt. A autorização do relatório financeiro — finding HIGH adicional de 2026-12-22 — está coberta nos testes atuais de acesso anônimo e de autorização conforme papel. Essas evidências são de teste em processo, não de listener HTTP independente. F-3 (redação de logs) permanece sustentado pela revisão de código e pelos testes anteriores do caminho de erro, não por uma asserção identificada na saída desta execução. O estado de credenciais legadas em bases persistentes continua desconhecido. Esta reavaliação atualiza as conclusões de validação pendente do relatório de 2026-12-22; o HTTP 200 anônimo daquela revisão é evidência histórica, não comportamento atual.
- **Boot e smoke HTTP não destrutivo — evidências informadas pelo usuário (2026-12-23):** `npm start` foi executado em `/tmp.NiYKZRA4OK/ecommerce-api-legacy` com Node.js `v26.13.1`, `NODE_ENV=production`, `HOST=127.0.0.1`, `PORT=43189` e `PAYMENT_MODE` removido do ambiente; o entrypoint imprimiu `API pronta na porta 43189`. Em seguida, `GET /api/health` retornou HTTP 200 e `GET /api/admin/financial-report?limit=1` sem credenciais retornou HTTP 401 em `127.0.0.1:43189`, conforme esperado. A tentativa anterior em `/health` retornou 404 porque o router é montado sob `/api` (`src/app.js:21`; rota em `src/routes.js:89`); esse caminho incorreto não conta como falha da rota correta. Pagamento demo não foi habilitado.

### Gate atualizado

**Fase 3: INCOMPLETE.** O relatório registra uma execução anterior com 17 testes aprovados; a revalidação independente complementar abaixo não repetiu a suíte, pois ela contém operações checkout/DELETE/SQL fora do escopo seguro. O boot isolado e o smoke da rota protegida foram observados independentemente nessa revalidação. A autorização do relatório está presente no código revisado, e `GET /api/admin/financial-report?limit=1` sem credenciais retornou 401. O estado de hashes legados em qualquer banco persistente permanece desconhecido e fora desta validação; o responsável autorizado pelos dados deve inventariar formatos/contagens sem expor hashes ou credenciais e avaliar/aprovar qualquer migração ou recuperação antes de executá-la.

### Revalidação independente complementar — 2026-12-23

- A cópia temporária foi formada a partir de 21 arquivos rastreados da árvore de trabalho atual (não de `HEAD`); cada caminho foi verificado com `git check-ignore --no-index`. Não foram incluídos caminhos ignorados nem lido arquivo `.gitignore`. Nenhum arquivo do checkout foi alterado.
- Ambiente: Node.js `v26.13.1`, npm `11.20.0`. `npm ci --no-audit --no-fund`, executado a partir do diretório temporário do projeto, instalou 191 pacotes; `npm ls --depth=0` confirmou `express@4.22.1` e `sqlite3@5.1.7`, e `require('sqlite3').verbose()` carregou. Tentativas preliminares a partir do diretório errado/prefixo falharam sem instalar; a execução a partir da cópia do projeto concluiu. Permaneceram avisos de dependências obsoletas e da política de script de instalação do npm para `sqlite3`.
- **A suíte não foi executada nesta revalidação:** `src/app.test.js` contém chamadas de checkout, requisições DELETE e operações SQL de exclusão/escrita. Para cumprir o limite de não executar operações destrutivas, a evidência nova aqui restringe-se a sintaxe, boot e GETs seguros. `node --check` passou para todos os arquivos JavaScript em `src/`; isto não é resultado de teste funcional. Os 17 testes aprovados na execução anterior permanecem evidência histórica distinta desta revalidação.
- Entry point real `node src/server.js` iniciou em `NODE_ENV=production`, com `PAYMENT_MODE` ausente e `DATABASE_PATH=:memory:`; um preload temporário forçou bind em `127.0.0.1` e porta efêmera. A aplicação registrou a porta configurada 3000, enquanto o endereço efetivo observado foi `127.0.0.1:54746`. Startup inicializou somente schema e seeds padrão no banco SQLite em memória.
- Smoke HTTP não destrutivo: `GET /api/health` → **200**, corpo `{"status":"ok"}`; `GET /api/admin/financial-report?limit=1` sem credenciais → **401**, corpo `{"msg":"Autenticação necessária"}`. Nenhuma rota checkout/DELETE, pagamento, SMTP, banco persistente ou serviço externo foi chamado. O processo foi encerrado intencionalmente com SIGTERM.
- Esta execução independente complementa a anotação histórica anterior de que o boot/smoke de 2026-12-23 havia sido informado pelo usuário; a procedência daquela observação anterior permanece corretamente identificada. O resultado observado em `/health` sem prefixo continua sendo o 404 histórico documentado acima e não foi usado nesta revalidação.

**Gate após a revalidação independente:** Fase 3 continua **INCOMPLETE**. Há boot e respostas HTTP seguras comprovadas; a suíte não foi repetida por conter operações fora do escopo e a presença/estado de hashes legados em bancos persistentes permanece desconhecida. Não afirmar conclusão 3/3 nem resolução operacional de F-4 até evidência segura do responsável autorizado.

## Atualização após implementação de F-11/F-13 — 2026-12-23

As seções anteriores preservam snapshots e resultados históricos. Esta atualização registra a implementação posterior e a evidência fresca disponível; não altera nem reinterpreta silenciosamente os resultados históricos.

### Implementação revisada

- **F-11 — autorização/captura:** `src/services.js:446-694` cria tentativas persistidas antes das chamadas ao processador, vincula a `Idempotency-Key` ao usuário e fingerprint da solicitação por HMAC, usa chaves estáveis de autorização/captura e mantém chamadas externas fora das transações SQLite. Captura confirmada é finalizada localmente em transação (`src/services.js:545-594`; `src/repositories.js:241-262`). Resultados incertos permanecem pendentes e podem ser consultados por tentativa autenticada do próprio titular (`src/services.js:671-692`; `src/controllers.js:33-65`; `src/routes.js:96-103`). A API responde 200 no sucesso final e 202 com `attempt_id`, estado e `Location` quando pendente.
- **F-11 — limite operacional:** `src/config.js:16-32` mantém pagamento `disabled` por padrão e permite apenas `disabled`/`demo`; `demo` requer ambiente de desenvolvimento/teste e segredo de idempotência de pelo menos 32 bytes UTF-8. Nenhum provedor real foi integrado ou chamado. Seleção, configuração e validação operacional de provedor real continuam pendentes.
- **F-13 — BRL/centavos:** `src/money.js:1-50` concentra validação de centavos seguros e conversão half-up; `src/repositories.js:187-193,271-343` grava/agrega valores em centavos e converte os campos públicos para unidades principais. O pagamento identifica BRL e a tentativa preserva `amount_cents`/`currency` (`src/repositories.js:195-212`; `src/database.js:172-190`). O esquema exige migração explícita de base legada (`src/database.js:85-104`), valida os valores no boot (`src/database.js:224-242`) e a migração versionada converte linhas em transação (`src/migrate-money.js:13-95`). O comando CLI exige caminho persistente e confirmação explícita (`src/migrate-money.js:97-124`); **não foi executado em banco persistente**. A conversão não recupera precisão já perdida por `REAL`, conforme `README.md:48-60`.
- **F-15 — outbox:** a reivindicação usa lease transacional e condiciona confirmação/falha ao token do lease (`src/repositories.js:112-177`); retries são limitados e usam backoff (`src/services.js:160-249`). `runEmailOutboxWorker()` é cancelável e valida configuração (`src/email-outbox-worker.js:28-52`), mas não há adaptador, bootstrap/container de produção nem observabilidade implantada (`README.md:62-64`). A entrega permanece *at least once*, não exatamente uma vez.
- **F-4:** permanece HIGH e aberto. Nenhum agregado autorizado e não identificável de formatos/contagens de credenciais legadas foi recebido ou avaliado. Nenhum hash, e-mail, ID ou registro individual, nem banco operacional, foi consultado nesta validação.

### Verificação fresca do snapshot

- Em cópia temporária isolada de `package.json`, `package-lock.json` e `src/*.js`, `npm ci --no-audit --no-fund` concluiu com código 0 e instalou **191 pacotes**. O npm emitiu avisos de dependências transitivas obsoletas e de script de instalação ainda não coberto para `sqlite3@5.1.7`; não houve alteração de lockfile no checkout.
- `npm test` executou `node --test src/app.test.js`: **32 testes passaram, 0 falharam, 0 cancelados e 0 ignorados**. A cobertura inclui configuração de pagamento, conversão de BRL, checkout idempotente/replay, autorização/captura incertas e retomada, autorização do relatório, migração monetária, leases/retries/dead-letter da outbox e manutenção de sessões. Os testes usam banco em memória, dados sintéticos e processadores/adaptadores falsos; não chamaram pagamento ou e-mail externo.
- Iterações iniciais do teste de outbox revelaram uma espera não resolvida no sincronismo do fake e uma expectativa incorreta para a data de dead-letter. As asserções/fake foram corrigidos; o resultado final acima é da execução posterior concluída com código 0.
- `node --check` em todos os arquivos JavaScript de `src/`, `git diff --check` e `git diff --cached --check` concluíram sem erros. Essas verificações não substituem boot ou smoke HTTP.
- **Boot e smoke HTTP do snapshot atual — concluídos nesta revalidação complementar.** Em cópia temporária com `DATABASE_PATH=:memory:`, `SEED_DATABASE=false`, `NODE_ENV=production` e `PAYMENT_MODE=disabled`, o entrypoint real `node src/server.js` iniciou sob bind loopback forçado por preload temporário, na porta efêmera `61548`. `GET /api/health` retornou **200** e `GET /api/admin/financial-report?limit=1` sem credenciais retornou **401**. O processo foi encerrado com SIGTERM após os probes; não foram executadas rotas de escrita/destrutivas.
- Nenhum banco persistente foi aberto ou migrado; nenhum endpoint de escrita/destrutivo, processador de pagamento, serviço de e-mail ou sistema externo foi chamado.

### Gate atualizado

**Fase 3: INCOMPLETE.** F-11 e F-13 estão implementados no código; a suíte atual passou com 32/32 testes e o boot/smoke HTTP não destrutivo do snapshot atual passou em cópia isolada. Permanecem bloqueadores fora da validação local: F-4 requer agregado autorizado e não identificável; pagamentos reais requerem provedor escolhido/configurado/validado; e e-mail de produção requer adaptador, bootstrap/consumidor e observabilidade. A migração de moeda em base persistente não foi executada e requer cópia controlada, backup confirmado e aprovação do operador responsável. Não declarar conclusão enquanto esses bloqueadores permanecerem.

## Revalidação do worker standalone e suíte atual — 2026-12-23

### Implementação de F-15 revisada

- `src/email-outbox-worker-main.js:27-74` valida caminho absoluto para arquivo SQLite persistente já existente, chave AES de 32 bytes em base64url e módulo de adaptador; polling e lote têm limites. `:77-92` verifica o contrato do adaptador. `:94-142` inicializa sem seeds, executa o consumidor e fecha a conexão em `finally`; `:144-162` conecta `SIGINT`/`SIGTERM` ao cancelamento e evita incluir payloads no log de erro. `package.json:10` oferece `npm run worker:email`.
- `src/email-outbox-worker.js:4-17` emite código de erro sanitizado e contagens agregadas de mensagens entregues/falhas. O README descreve configuração e limitações operacionais (`README.md:62-75`). A entrega continua *at least once*; não há provedor/adaptador real, métricas, alertas, política de reinício ou runbook de deployment.

### Verificação fresca

- Em cópia temporária isolada de `package.json`, `package-lock.json` e `src/*.js`, `npm ci --userconfig=/dev/null --cache <cache-temporário> --no-audit --no-fund --loglevel=error` concluiu com código 0 e instalou 191 pacotes; o checkout não recebeu dependências nem artefatos.
- `npm test` executou `node --test src/app.test.js`: **35 testes passaram, 0 falharam, 0 cancelados e 0 ignorados**. A nova integração em `src/app.test.js:767` usa SQLite em arquivo temporário, adaptador sintético carregado pelo mesmo bootstrap `startEmailOutboxWorker()`, aborta após o envio fake e verifica `delivered_at` e ausência de seeds. O teste não inicia provedor ou serviço externo. A saída observada do consumidor foi somente `email_outbox.batch {"delivered":1,"failed":0}`.
- `node --check` passou para todos os `src/*.js` e o parse de `package.json` passou na cópia temporária. `git diff --check` e `git diff --cached --check` passaram para os arquivos tocados deste projeto.
- O bootstrap funcional foi exercitado dentro do processo de teste com caminho persistente temporário e módulo fake; o executável como processo filho e seus handlers de sinal não foram iniciados nesta execução. O boot HTTP e smoke GET da aplicação não foram repetidos depois das alterações exclusivas ao worker; a evidência anterior permanece nas seções acima e não é apresentada como nova execução desta etapa.
- Nenhum banco operacional/persistente do usuário, credencial real, provedor de pagamento/e-mail ou sistema externo foi acessado. A migração monetária persistente não foi executada.

### Gate atualizado

**Fase 3: INCOMPLETE.** F-11/F-13 e o bootstrap local de F-15 estão implementados; a suíte isolada atual passou com 35/35 testes. F-4 continua HIGH até avaliação de agregado autorizado e não identificável. Pagamentos reais continuam bloqueados por seleção e validação de provedor; e-mail em produção depende de adaptador implantado e operação/observabilidade; migração monetária persistente exige cópia controlada, backup e aprovação do operador. O smoke HTTP não foi repetido nesta etapa. Não declarar a remediação global completa enquanto esses bloqueadores existirem.

## Reauditoria da Fase 2 — política de senha acordada — 2026-12-23

### Escopo atual e arquitetura

- Revisão estática do estado atual de `package.json`, `package-lock.json`, `README.md`, `src/app.js`, `src/server.js`, `src/config.js`, `src/routes.js`, `src/controllers.js`, `src/services.js`, `src/repositories.js`, `src/database.js`, `src/AppManager.js`, `src/app.test.js` e `api.http`, além das referências da skill. Esta seção é uma reauditoria; as seções históricas acima foram preservadas.
- Stack declarada: Node.js `>=18`, Express `^4.18.2` e `sqlite3` `^5.1.6`; o lockfile resolve Express `4.22.1` e `sqlite3` `5.1.7`. O runtime observado na validação isolada já registrada é Node.js `v26.13.1` / npm `11.20.0`.
- A composição está separada em configuração, aplicação/entrypoint, rotas e middleware, controllers, serviços, repositórios e persistência SQLite. O checkout usa transação; o pagamento fica desabilitado por padrão; o simulador só é permitido em `development`/`test`; autenticação Bearer é obrigatória fora das rotas públicas e `/api/admin` exige role `admin`.
- Nenhum arquivo da aplicação foi modificado nesta reauditoria. Nenhum teste, boot, migração ou consulta a banco persistente foi executado novamente nesta etapa; os resultados datados anteriormente permanecem identificados como evidência das execuções anteriores.

### Inventário de rotas atual (estático)

| Método e caminho | Controle/handler | Respostas observadas no código | Efeito/limite seguro |
|---|---|---|---|
| `GET /api/health` | Público; `controllers.health` | 200 | Só informa status HTTP da aplicação. |
| `POST /api/register` | Público; limite por IP + JSON de até 16 KB; serviço de autenticação | 201; 400 inválido; 409 e-mail existente; 429 limite/KDF | Cria conta `user`, hash scrypt e sessão. |
| `POST /api/login` | Público; limite por IP + JSON de até 16 KB; serviço de autenticação | 200; 400 inválido; 401 credenciais/inatividade; 429 limite/KDF | Emite sessão Bearer; não altera a senha. |
| `POST /api/logout` | Bearer obrigatório; controller de logout | 204; 401 sem sessão válida | Revoga a sessão atual. |
| `GET /api/admin/financial-report` | Bearer + role `admin` | 200; 400 paginação inválida; 401/403 | Leitura com limite de cursos/estudantes. |
| `POST /api/checkout` | Bearer obrigatório; serviço de checkout | 200; 400 entrada/pagamento recusado; 401; 404 curso; 503 processador ausente | Pode gravar matrícula/pagamento/auditoria; não foi invocado nesta reauditoria. |
| `DELETE /api/users/:id` | Bearer obrigatório; rejeição fixa | 410; 401 sem sessão válida | Desativado; não deve acessar persistência. |

Evidência de registro estático: `src/routes.js:89-99`, `src/controllers.js:9-45` e `src/app.js:21-39`. O inventário não substitui teste de runtime; os GETs seguros de health e autorização têm evidência independente na seção anterior.

### Achados atuais e remanescentes

#### [HIGH] F-4 — compatibilidade de credenciais legadas ainda depende de estado operacional desconhecido

- **Evidência atual:** `src/services.js:39-55` valida somente o formato `scrypt$...` e devolve falha para outros formatos; `README.md:29-31` registra que o banco operacional não foi inspecionado e que recuperação/re-enrollment deve preservar o ID e os vínculos da conta.
- **Cenário concreto:** se uma conta persistente ainda tiver hash legado não scrypt, o login não a autentica; o titular pode perder acesso até a recuperação/re-enrollment aprovado.
- **Severidade/estado:** HIGH, pendente operacional; a existência/quantidade de contas afetadas não foi confirmada. O uso de scrypt para novas contas está implementado e coberto por testes anteriores, mas não resolve compatibilidade de dados legados.
- **Recomendação/compatibilidade:** o responsável autorizado deve inventariar formatos e contagens sem expor hashes/credenciais; então decidir e aprovar migração explícita ou recuperação da conta existente, preservando IDs, matrículas e pagamentos. Não ler, migrar nem alterar banco persistente neste fluxo.

#### [MEDIUM] F-10 — mínimo de senha de cadastro não correspondia à política acordada — RESOLVIDO

- **Evidência inicial:** `src/services.js:7-8,69-86` aplicava mínimo 8 tanto ao `register` quanto ao `login`; `README.md:18-19` documentava 8–256 no cadastro.
- **Alteração autorizada:** `src/services.js:7-8,69-88` agora exige 12 caracteres somente no cadastro, rejeita senha vazia no login e preserva o máximo de 256; `login` continua verificando credenciais scrypt existentes abaixo de 12. `src/app.test.js:168-189` cobre 11 rejeitada, 12 aceita e login bem-sucedido de contas scrypt preexistentes com 8 e 11 caracteres. `README.md:18-19` documenta a política e a compatibilidade.
- **Compatibilidade:** caminho, método, status/payload de sucesso e login de contas existentes foram preservados; a rejeição de senha nova com 8–11 caracteres é a alteração deliberada exigida pela política acordada.
- **Verificação fresca:** instalação isolada concluída com 191 pacotes; `npm test` passou com 18/18 testes, incluindo o novo teste de fronteira. Boot e smoke checks estão registrados na seção de execução da Fase 3 abaixo.

**F-6 — observação de escopo:** o código atual substituiu as consultas por inscrição e adicionou limite/paginação e agregação em SQL; os testes anteriores cobrem limite e truncamento. Esta reauditoria estática não mediu plano/custo da consulta, portanto não declara desempenho resolvido nem promove suspeita não medida a novo finding.

### Revisão de APIs deprecated e dependências

- Nenhuma chamada a API deprecated foi identificada no código de aplicação revisado para Express `4.22.1`, `sqlite3` `5.1.7` e Node.js declarado `>=18`; não houve candidato de API da aplicação que exigisse substituição.
- O lockfile marca o pacote transitivo opcional `@npmcli/move-file@1.1.2` como deprecated e movido para `@npmcli/fs` (`package-lock.json:36-45`). É metadado de dependência indireta, não uma API chamada diretamente pelo serviço; não foi contado como finding de API da aplicação. Avisos de dependências obsoletas e do instalador do sqlite3 constam nas evidências anteriores.

### Contagem atual dos itens não resolvidos

| Critical | High | Medium | Low | Total |
|---:|---:|---:|---:|---:|
| 0 | 1 | 0 | 0 | 1 |

A contagem pós-implementação inclui F-4 pendente; F-10 está resolvido em código e testes. Não reconta findings históricos mitigados nas seções precedentes.

### Execução da Fase 3 após aprovação explícita

- **Aprovação:** o usuário autorizou especificamente a Fase 3 de `ecommerce-api-legacy` nesta conversa. A autorização foi usada somente para esta mudança no serviço de autenticação, testes e README.
- **Instalação isolada:** copiados `package.json`, `package-lock.json` e `src/` para `/tmp/ecommerce-phase3.iX9fv7`; `npm ci --userconfig=/dev/null --cache /tmp/ecommerce-phase3.iX9fv7/npm-cache --no-audit --no-fund --loglevel=error` concluiu com **191 pacotes**. Nenhum arquivo de dependência foi alterado no projeto.
- **Suíte:** executado `npm test` na cópia isolada; **18 testes passaram, 0 falharam, 0 skipped**. O novo teste verificou cadastro com 11 caracteres (`400`), cadastro com 12 (`201`) e login bem-sucedido de contas scrypt existentes com senhas de 8 e 11 caracteres.
- **Boot e smoke checks:** `node /tmp/ecommerce-phase3-smoke.js`, executado com a cópia isolada, SQLite `:memory:`, ambiente `test`, processador de pagamento `disabled` e porta loopback efêmera. Resultados observados: `GET /api/health` → **200**; `GET /api/admin/financial-report?limit=1` anônimo → **401**; `DELETE /api/users/1` anônimo → **401**. O endpoint DELETE foi verificado apenas quanto à rejeição de autenticação; nenhuma operação destrutiva foi invocada.
- Nenhum banco persistente, dado real, credencial externa ou processador de pagamento real foi acessado. Checkout não foi executado no smoke test.

### Revalidação isolada adicional do checkout atual — 2026-12-23

- Em cópia temporária do projeto, `npm ci --no-audit --no-fund` instalou **191 pacotes** e `npm test` passou com **18 testes, 0 falhas e 0 skipped**. A instalação exibiu avisos de dependências transitivas deprecated e um aviso de `install-scripts` referente a `sqlite3@5.1.7`; o boot e a suíte concluíram com sucesso, sem alteração do lockfile do checkout.
- O servidor iniciou em modo `NODE_ENV=production`, bind loopback `127.0.0.1:43102`, `DATABASE_PATH=:memory:`, `SEED_DATABASE=false` e `PAYMENT_MODE=disabled`. Dois probes HTTP seguros: `GET /api/health` → **200** e `GET /api/admin/financial-report?limit=1` sem autenticação → **401**.
- Esta revalidação adicional não repetiu o probe de `DELETE` anônimo da execução anterior. Nenhum checkout, pagamento, seed, dado real, serviço externo ou banco persistente foi usado. A evidência não inventaria hashes nem determina se existem contas legadas no banco operacional.

### Gate

A implementação e a verificação local do F-10 estão concluídas. A Fase 3 do Ecommerce permanece **INCOMPLETE** porque o F-4 HIGH ainda depende de inventário autorizado do estado de credenciais legadas e, caso existam contas incompatíveis, de uma recuperação/re-enrollment seguro que preserve IDs e vínculos. Nenhum banco operacional foi inspecionado, migrado ou alterado. Não declarar conclusão global dos três projetos com base nesta evidência isolada.

### Verificação autorizada de presença de SQLite local — 2026-12-23

- Busca limitada por nomes terminados em `.db`, `.sqlite` ou `.sqlite3` no nível raiz de `ecommerce-api-legacy/` e recursivamente em `ecommerce-api-legacy/src/`: nenhum arquivo correspondente foi encontrado.
- A busca não percorreu `.claude/`, não resolveu caminhos alternativos definidos por ambiente e não examinou deployments. Nenhum banco foi aberto; portanto, não foram obtidas contagens de contas ou formatos de hash.
- Esta verificação de presença não comprova inexistência de banco em outros caminhos nem resolve F-4. Se houver uma base fora dos caminhos pesquisados, o inventário agregado e qualquer recuperação segura continuam pendentes; o gate da Fase 3 permanece **INCOMPLETE**.

## Reauditoria estática complementar da Fase 2 — 2026-12-23

### Escopo e limites

- Revisados estaticamente os caminhos atuais de checkout, relatório financeiro, autenticação/sessões e configuração de valores monetários, com evidência em `src/app.js`, `src/services.js`, `src/repositories.js`, `src/database.js`, `src/controllers.js` e `README.md`. A arquitetura segue separada em rotas/middleware, controllers, serviços, repositórios e persistência; não há necessidade de mudança de estrutura MVC apenas por nomenclatura.
- F-4 permanece pendente, conforme descrito acima: o código atual rejeita hashes não-scrypt e a existência de contas legadas no banco operacional não foi confirmada nem descartada.
- Esta etapa foi estática. Não foram executados testes, boot, consultas SQL, checkout, pagamento, migração ou acesso a banco persistente; resultados históricos das seções anteriores não são evidência nova desta etapa. Nenhum código da aplicação foi alterado.

### Achados atuais/remanescentes

#### [HIGH] F-11 — cobrança externa não é compensada pelo rollback SQLite

- **Evidência:** `src/app.js:21-25` permite injetar um `paymentProcessor`; `src/services.js:211-239` inicia `db.withTransaction`, aguarda `paymentProcessor.charge()` em `:215-218` e só então grava matrícula, pagamento e auditoria em `:223-239`. `src/database.js:63-82` pode reverter as escritas locais, mas não contém compensação do efeito externo. `README.md:35-41` declara que um provedor real deve ser injetado em uma implantação de produção; o processador real ainda não está integrado e o default atual é `disabled`.
- **Cenário concreto/precondição:** após uma implantação injetar um provedor que efetive a cobrança, uma falha em `INSERT INTO payments` ou na auditoria faz rollback da transação local, mas não estorna/cancela a cobrança já concluída; a pessoa pode ser cobrada sem matrícula ou registro local correspondente. A chamada de rede também mantém aberta a transação `BEGIN IMMEDIATE` e pode serializar outras escritas enquanto o provedor responde.
- **Severidade/estado:** HIGH como bloqueio de desenho antes de habilitar um processador real; não foi observada cobrança externa no código/configuração padrão, nem chamado de provedor nesta auditoria.
- **Recomendação/compatibilidade:** definir protocolo de autorização/captura ou compensação/idempotência e separar a operação remota da transação SQLite conforme o provedor escolhido; manter o checkout fechado até validar falhas entre cobrança e persistência. Preservar o caminho, método e shape HTTP de sucesso/erro; documentar qualquer novo estado pendente/reconciliação antes de adotá-lo.

#### [MEDIUM] F-12 — limites do relatório restringem a resposta, mas não todo o trabalho SQL

- **Evidência:** `src/services.js:258-266` limita a página de cursos a 100 e fornece `studentLimit`; porém, em `src/repositories.js:80-87`, `course_totals` agrega `enrollments` sem junção com `selected_courses`, e em `:88-98` `ROW_NUMBER()` visita todas as matrículas dos cursos selecionados antes do filtro `re.row_number <= ?` em `:108-110`.
- **Cenário concreto:** em banco persistente com muitas matrículas, uma chamada autenticada de administrador com `limit=1` ainda agrega matrículas de todos os cursos; para o curso selecionado, também classifica todas as matrículas antes de retornar no máximo `studentLimit` estudantes. Logo, o limite de resposta não limita proporcionalmente o trabalho à página retornada.
- **Severidade:** MEDIUM, gargalo que cresce com o histórico de matrículas e pode elevar latência/carga do endpoint administrativo. A análise é estática; não foi medido plano de consulta nem benchmark.
- **Recomendação/compatibilidade:** restringir agregações aos cursos da página e escolher uma estratégia de top-N/paginação que não classifique linhas desnecessárias, preservando ordenação e shape JSON atuais. Validar com dados sintéticos escaláveis e plano de consulta em Fase 3 autorizada.

#### [MEDIUM] F-13 — valores monetários usam ponto flutuante binário

- **Evidência:** `src/database.js:97-114` declara `courses.price` e `payments.amount` como `REAL`; `src/services.js:215-232` converte o preço para `Number` antes de chamar o processador e persistir; `src/repositories.js:80-85, 99-105, 115-131` soma e devolve esses valores sem quantização monetária explícita.
- **Cenário concreto:** compras repetidas de um curso com preço decimal (os seeds usam `99.90` e `149.90`, `src/database.js:154-162`) podem produzir representações binárias aproximadas na soma/report JSON, em vez de um valor decimal exato em centavos; consumidores que reconciliam receita podem receber frações além de duas casas.
- **Severidade:** MEDIUM por afetar exatidão de dados financeiros expostos. O impacto numérico em dados reais não foi medido nesta revisão estática.
- **Recomendação/compatibilidade:** representar preço/valor em centavos inteiros ou tipo decimal apropriado, convertendo para o formato público de forma explícita. Preservar os campos e unidades esperadas pelo contrato de pagamento e pelo JSON; qualquer migração deve tratar valores persistidos existentes com procedimento revisado, não neste fluxo.

#### [LOW] F-14 — sessões expiradas ou revogadas permanecem no SQLite sem política de limpeza

- **Evidência:** cada registro/login cria uma linha (`src/services.js:107-117, 162-173`; `src/repositories.js:23-30`); logout apenas preenche `revoked_at` (`src/services.js:175-177`; `src/repositories.js:43-46`); a tabela mantém as linhas em `src/database.js:123-135`. Nenhuma rotina de purga foi localizada em `src/`.
- **Cenário concreto:** em uma implantação que configure o caminho persistente documentado no `README.md:12`, o histórico de linhas de sessão cresce com logins e revogações, mesmo depois de `expires_at`; não há limite temporal documentado para retenção nem limpeza observada.
- **Severidade:** LOW: crescimento de armazenamento/backup cumulativo; as consultas de autenticação continuam usando o digest como chave primária, portanto não se afirma regressão medida de latência.
- **Recomendação/compatibilidade:** definir retenção compatível com auditoria/segurança e purgar somente sessões expiradas/revogadas fora do período de retenção. Não afeta rotas ou payloads; validar a política antes de remover registros.

#### [LOW] F-15 — cadastro revela se o e-mail já possui conta

- **Evidência:** o cadastro retorna `201` em `src/controllers.js:13-16`, enquanto duplicidade gera `AppError(409, ...)` em `src/services.js:131-150`, traduzido para o mesmo status em `src/app.js:27-30`; o README também documenta `409` em `:18`. A diferença de status é observável apesar da mensagem genérica.
- **Cenário concreto:** uma pessoa não autenticada pode enviar endereços candidatos a `POST /api/register` e distinguir contas existentes pela resposta `409`, sujeita ao limite por IP documentado em `README.md:20`.
- **Severidade:** LOW, divulgação de existência de conta que pode facilitar phishing direcionado; o status atual é comportamento documentado e não é tratado como violação de requisito confirmado.
- **Recomendação/compatibilidade:** decidir explicitamente se a enumeração é aceitável; se não, usar fluxo de confirmação/verificação com resposta externamente indistinguível e revisar o contrato de cadastro. Isso pode mudar o `409` documentado, portanto requer aprovação de compatibilidade.

### Revisão de APIs deprecated

Nenhum uso de API deprecated foi identificado nos caminhos revistos. As versões e o metadado de dependência transitiva deprecated permanecem conforme a seção anterior (`Express 4.22.1`, `sqlite3 5.1.7` e `@npmcli/move-file@1.1.2`); não foi promovido um novo finding de API.

### Contagem dos itens atuais não resolvidos

| Critical | High | Medium | Low | Total |
|---:|---:|---:|---:|---:|
| 0 | 2 | 2 | 2 | 6 |

A contagem inclui F-4, pendência operacional de hashes legados ainda não inventariados, F-11 como bloqueio antes de habilitar provedor real e F-12 a F-15. F-10 permanece resolvido e não é contado. Os totais da auditoria original e as respectivas contagens históricas permanecem inalterados.

### Gate

Fase 2 complementar concluída. Nenhuma alteração de aplicação foi feita e nenhuma validação runtime foi executada nesta etapa. A Fase 3 não foi iniciada: qualquer modificação de código para F-11 a F-15 exige aprovação explícita e específica para este projeto; F-4 também não pode ser considerado resolvido sem inventário agregado autorizado do ambiente responsável.

## Implementação autorizada e validação — 2026-12-23

### Alterações observadas no código

- **F-12:** `src/repositories.js:157-224` seleciona a página de cursos antes de agregar receitas/inscrições e usa subconsulta top-N por curso para limitar alunos recentes; os totais da página permanecem completos e a ordenação é decrescente por matrícula. O limite de alunos é limitado na configuração/serviço. Esta revisão confirma a estrutura do SQL estaticamente, não seu desempenho ou comportamento em execução.
- **F-14:** `src/services.js:205-225` expõe manutenção separada do fluxo de autenticação, com retenção padrão de 30 dias e tamanho de lote limitado; `src/repositories.js:50-62` apaga somente sessões cujo terminal (`revoked_at` ou `expires_at`) antecede o cutoff. A rotina não é agendada automaticamente nem chamada no caminho de autenticação. O teste correspondente está em `src/app.test.js:553-624`, mas não foi executado nesta revalidação.
- **F-15:** o cadastro retorna resposta genérica `202`, não cria sessão e bloqueia login antes da confirmação (`src/controllers.js:13-21`, `src/services.js:253-339`). O token de confirmação é aleatório, de uso único e persistido por digest; o conteúdo da outbox é criptografado, e a persistência da conta/token/outbox é transacional. A rota pública `POST /api/verify-email` está limitada pelo rate limiter (`src/routes.js:89-92`). A entrega agora é processada separadamente por `emailOutboxService.dispatchPending()`; não há provedor real nem consumidor automático. O adaptador/consumidor de produção continuam bloqueadores operacionais, conforme `README.md:18-28,46-50`.
- A migração de schema marca usuários legados como verificados para preservar login anterior quando adiciona `email_verified_at` (`src/database.js:157-178`). Não foi executada contra banco persistente.
- **F-11 e F-13:** permanecem sem alteração deliberadamente. O checkout ainda não possui semântica de compensação/idempotência aprovada para provedor real, e os valores seguem `REAL`/`Number` sem política acordada para moeda, escala, migração ou compatibilidade (`README.md:46-50`).

### Validação desta reimplementação

- `node --check src/app.js && node --check src/app.test.js && node --check src/controllers.js && node --check src/database.js && node --check src/repositories.js && node --check src/routes.js && node --check src/services.js` concluiu sem erros.
- `git diff --check` concluiu sem erros.
- A tentativa de instalação isolada das dependências declaradas e execução da suíte foi negada pela barreira de permissão do ambiente. Não foi repetida; consequentemente, **nenhum teste funcional, boot ou smoke HTTP foi executado após estas mudanças**. Os resultados de testes/boot das seções históricas são anteriores e não validam este snapshot.
- Nenhum provedor de pagamento/e-mail, banco persistente, dado operacional ou serviço externo foi acessado.

### Gate atualizado

**Fase 3: INCOMPLETE.** F-12, F-14 e o fluxo de código F-15 estão implementados e passaram somente por verificação sintática nesta revisão; seus testes funcionais e smoke checks ainda precisam ser executados em ambiente temporário autorizado. F-11 permanece bloqueado por decisão de semântica do provedor; F-13 permanece bloqueado por política monetária/migração; a entrega de e-mail em produção ainda requer adaptador e consumidor/retry. F-4 continua pendente conforme as seções anteriores. Não declarar a remediação geral concluída.
