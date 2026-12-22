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
