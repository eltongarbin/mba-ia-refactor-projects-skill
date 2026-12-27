# Fase 3 — validação e resolução

**Status: CONCLUÍDA nos três projetos.** A resposta humana **“sim”** autorizou
os três planos após publicação das auditorias; ver [registro](approval.md).
As auditorias originais permanecem ligadas ao SHA legado. Este documento registra
o resultado da refatoração, sem apagar o que foi encontrado antes das mudanças.

## Evidências reproduzíveis

Na raiz: `python3 scripts/run_validation.py` e `python3 scripts/validate_delivery.py`.
O primeiro usa ambientes Python separados e Node 24, faz requisições reais em
loopback com bancos temporários, injeta falhas e mede queries. Também inicia
os entry points `python app.py` e `node src/app.js` em subprocessos descartáveis,
com probes 200 e encerramento limpo. Nenhum gateway/SMTP real é chamado.

- **36 testes de aplicação + 5 do inventário aprovados.**
- **44/44 contratos originais:** 19 e-commerce, 3 LMS, 22 Task Manager.
- **3/3 entry points:** boot HTTP e encerramento confirmados.
- **Dependências npm:** 13 vulnerabilidades na árvore inicial; 0 na árvore final
  consultada pelo npm audit. Driver node-sqlite3 removido; Express atualizado no lock.

[Resumo e versões exatas](phase-3-validation.json),
[boot](boot-smoke.json), [baseline legado](baseline-http.json),
[log Flask loja](validation-project-1.log), [log Node](validation-project-2.log),
[log Task Manager](validation-project-3.log), [log inventário](validation-inventory.log).
As chamadas/status e o nome do teste estão em `http-project-{1,2,3}.json`, sem
payloads, senhas ou tokens. Falhas 500 no Node são injetadas e esperadas nos testes
de rollback; nenhum 500 é considerado sucesso de contrato.

## Resolução dos 33 findings originais

### Projeto 1 — code-smells-project

Implementação: `../code-smells-project/`. Testes: `../code-smells-project/tests/`.

| ID | Estado | Implementação/resultado | Teste ou evidência |
|---|---|---|---|
| P1-F01 | RESOLVIDO | Queries parametrizadas nos models e filtros; autenticação nunca concatena SQL. | `test_sql_injection_and_passwords_do_not_leak` |
| P1-F02 | RESOLVIDO | Config por ambiente, debug desligado e health sem chave/path interno. | `test_sql_injection_and_passwords_do_not_leak; test_request_connections_are_closed_and_configuration_is_required` |
| P1-F03 | RESOLVIDO | Scrypt/salt, DTO sem senha, rehash após login verificado e migração offline. | `test_plaintext_legacy_credentials_are_upgraded_only_after_valid_login; test_offline_migration_preserves_ids_hashes_passwords_and_rejects_orphans` |
| P1-F04 | RESOLVIDO | SQL arbitrário bloqueado; reset, catálogo e relatórios protegidos; usuário/pedido por identidade. | `test_authentication_permissions_tamper_and_expiry; test_customer_cannot_act_as_another_customer_or_admin` |
| P1-F05 | RESOLVIDO | Conexão por contexto Flask, fechamento no teardown, sem global mutável. | `test_request_connections_are_closed_and_configuration_is_required` |
| P1-F06 | RESOLVIDO | Pedido em BEGIN IMMEDIATE/rollback, itens agregados, quantidade positiva e reserva condicional. | `test_failure_after_stock_update_rolls_back_every_write; test_concurrent_orders_do_not_oversell; test_stock_duplicates_cancellation_and_missing_user` |
| P1-F07 | RESOLVIDO | Domínio em services/products, users, orders; SQL nos models; controllers coordenam HTTP. | `test_all_19_original_method_path_contracts; inspeção dos limites de camada` |
| P1-F08 | RESOLVIDO | Duas consultas em lote e snapshot consistente de pedidos/itens. | `test_query_count_is_constant_and_data_survives_app_restart; test_order_listing_has_a_consistent_snapshot_during_concurrent_insert` |
| P1-F09 | RESOLVIDO | Validação reutilizada no create/update, tipos/faixas/NaN/filtros tratados antes do banco. | `test_validation_is_shared_by_create_update_and_filters` |
| P1-F10 | RESOLVIDO | Handler central de erro com mensagens sanitizadas e códigos de domínio/integridade. | `test_failure_after_stock_update_rolls_back_every_write; test_validation_is_shared_by_create_update_and_filters` |
| P1-F11 | RESOLVIDO | DISCOUNT_TIERS nomeia política e preserva fronteiras estritas do legado. | `test_sales_discount_keeps_legacy_strict_thresholds` |
| P1-F12 | RESOLVIDO | Representação de produto deriva de Row/dict; eliminadas cópias de DTO campo a campo. | `test_all_19_original_method_path_contracts; test_sql_injection_and_passwords_do_not_leak` |
### Projeto 2 — ecommerce-api-legacy

Implementação: `../ecommerce-api-legacy/`. Testes: `../ecommerce-api-legacy/tests/`.

| ID | Estado | Implementação/resultado | Teste ou evidência |
|---|---|---|---|
| P2-F01 | RESOLVIDO | Config de ambiente e nenhum log de cartão, senha ou chave. | `invalid payloads, SQL metacharacters and declined payments are controlled` |
| P2-F02 | RESOLVIDO | Scrypt com salt aleatório, senha obrigatória, sem plaintext seed; reset administrativo para pseudo-hash não recuperável. | `password hashing has independent salts and rejects legacy pseudo-hashes; legacy password reset CLI updates a persistent database without printing credentials` |
| P2-F03 | RESOLVIDO | AppManager removido: composition root, models/repositories, services, controllers e router. | `all three original routes: checkout, report and deletion preserve useful contracts; inspeção de camadas` |
| P2-F04 | RESOLVIDO | Admin exige bearer configurado; usuário existente exige senha correta no checkout. | `admin permissions and existing-user identity are verified` |
| P2-F05 | RESOLVIDO | Unidade de trabalho enfileirada e transação atômica de todas as escritas. | `failure after createUser/enroll/pay/audit rolls back every checkout write; concurrent checkouts are isolated and report uses one joined query` |
| P2-F06 | RESOLVIDO | FKs habilitadas, pagamento único por matrícula e exclusão restrita de usuário matriculado. | `all three original routes: checkout, report and deletion preserve useful contracts; concurrent checkouts are isolated and report uses one joined query` |
| P2-F07 | RESOLVIDO | Relatório em um JOIN, sem consultas por matrícula/usuário. | `concurrent checkouts are isolated and report uses one joined query` |
| P2-F08 | RESOLVIDO | Validador de objeto/tipos/email/ID/card/password, sem startsWith em número. | `invalid payloads, SQL metacharacters and declined payments are controlled` |
| P2-F09 | RESOLVIDO | Erros de banco propagados para handler central, sem sucesso falso ou callback ignorado. | `failure after createUser/enroll/pay/audit rolls back every checkout write` |
| P2-F10 | RESOLVIDO | Cache global sem consumidor foi removido. | `inspeção de src; fluxo de checkout concorrente sem cache residual` |
| P2-F11 | RESOLVIDO | Nomes internos de domínio; campos públicos usr/eml/pwd/c_id/card preservados. | `all three original routes: checkout, report and deletion preserve useful contracts` |
| P2-F12 | RESOLVIDO | Estado/import totalRevenue removido; receita deriva dos pagamentos persistidos. | `all three original routes: checkout, report and deletion preserve useful contracts` |
### Projeto 3 — task-manager-api

Implementação: `../task-manager-api/`. Testes: `../task-manager-api/tests/`.

| ID | Estado | Implementação/resultado | Teste ou evidência |
|---|---|---|---|
| P3-F01 | RESOLVIDO | Novos hashes scrypt, DTO sem password e rehash de MD5 apenas após verificação válida. O Padrão 6 exige mínimo de 12 caracteres em senhas novas/alteradas, coberto com 11 rejeitados e 12 aceitos. | `test_legacy_md5_upgraded_only_after_verification_and_not_serialized; test_password_standard_6_applies_to_new_and_changed_passwords` |
| P3-F02 | RESOLVIDO | Token assinado/expirável, papel atual no servidor, cadastro role user e controle de propriedade. | `test_authentication_expiry_tamper_and_role_escalation; test_owner_permissions_and_scoped_stats` |
| P3-F03 | RESOLVIDO | SECRET_KEY por ambiente, debug desligado, notificação via porta injetável sem credencial SMTP embutida. | `test_factory_restart_and_required_configuration; inspeção de config/notification_service` |
| P3-F04 | RESOLVIDO | Rotas registram handlers; controllers coordenam; serviços, repositories e serializers concentram cada responsabilidade. | `test_all_22_original_method_path_contracts; inspeção de camadas` |
| P3-F05 | RESOLVIDO | Eager joins e agregações agrupadas; número de queries constante ao crescer a massa. | `test_query_counts_constant_for_distinct_related_users` |
| P3-F06 | RESOLVIDO | Validação compartilhada de objeto, tipos, datas, enum, tags, IDs e categorias. | `test_input_types_dates_filters_and_duplicate_email` |
| P3-F07 | RESOLVIDO | session.get substitui Query.get; helper UTC coerente com SQLite histórico substitui utcnow. | `test_factory_restart_and_required_configuration; suítes com DeprecationWarning tratado como erro` |
| P3-F08 | RESOLVIDO | Removidos imports mortos/múltiplos e helpers sem uso; imports de metadados ORM mantidos por registro. | `inspeção de módulos; testes de importação/factory e suíte funcional` |
| P3-F09 | RESOLVIDO | DTOs em views/serializers e política de atraso única em Task.is_overdue. | `test_reports_categories_and_overdue_consistency; test_all_22_original_method_path_contracts` |

## Descobertas complementares na Fase 3

Uma reauditoria independente, sem ler os relatórios ou README, apontou quatro
problemas adicionais na loja. Foram tratados dentro da Fase 3 e incluídos nos
testes antes de encerrar a entrega:

| ID | Evidência no primeiro código refatorado | Correção final | Teste |
|---|---|---|---|
| C01 — CRITICAL | `store/routes.py` protegia apenas reset; usuários/pedidos e escrita de catálogo eram públicos | Bearer, administração e propriedade: catálogo de leitura continua público; demais dados/escritas são autorizados | `test_customer_cannot_act_as_another_customer_or_admin` |
| C02 — MEDIUM | `store/database.py` provisionava email CLI sem normalizar, mas login usava lowercase | Normalização/validação compartilhada e recusa de duplicidade; busca canônica legada detecta ambiguidade | `test_admin_cli_normalizes_email` |
| C03 — MEDIUM | Duas consultas em `store/models/orders.py` não compartilhavam snapshot | Transação de leitura mantém pedidos e itens coerentes sob inserção concorrente | `test_order_listing_has_a_consistent_snapshot_during_concurrent_insert` |
| C04 — MEDIUM | `store/validation.py` permitia inteiros acima do binding SQLite | Validação int64 antes da persistência; aplicada também a IDs Task Manager | `test_validation_is_shared_by_create_update_and_filters`; `test_input_types_dates_filters_and_duplicate_email` |

Também se confirmou, em [fonte do mantenedor](https://github.com/TryGhost/node-sqlite3),
que node-sqlite3 está descontinuado. A ausência dessa confirmação na auditoria
original foi substituída por evidência na revisão final, sem reescrever a análise
histórica. O adaptador migrou para `node:sqlite`, com requisito Node 24+, teste
completo de binding, lifecycle, transações e reset de senhas. As três cópias da
skill receberam a mesma orientação. Não se confundiu Buffer.from com API deprecated.

## Comparação medida e teste de escala

| Operação | Baseline legado registrado | Estado final | Controle de escala final |
|---|---|---|---|
| GET /pedidos | 4 SELECTs para um pedido com dois itens | 2 SELECTs | 10 pedidos mantêm 2; snapshot testado com escritor concorrente |
| Relatório financeiro LMS | 7 chamadas de consulta no cenário registrado | 1 JOIN | 0 → 20 matrículas mantém 1; receita correta e curso vazio preservado |
| GET /tasks | 17 queries no seed legado | 2 queries incluindo autenticação | 1 → 21 tarefas e relações distintas mantém 2 |
| Summary Task Manager | 19 queries no seed legado | 6 incluindo autenticação | 1 → 21 tarefas mantém 6 |

As massas antes/depois diferem; não se afirma equivalência de carga ou benchmark
de latência. O controle de escala verifica eliminação do crescimento N+1.

## Dados e compatibilidade

- Não foram fornecidos bancos de produção: toda execução usou dados descartáveis.
- Loja: migração offline com backup 0600, IDs preservados, email normalizado e
  plaintext convertido em scrypt. Órfãos/conflitos abortam antes da troca atômica.
  Backup existente nunca é sobrescrito. Testes verificam sucesso e falha segura.
- Task Manager: schema original mantido; verificação transitória de MD5 seguida
  de rehash após login válido. Timestamps históricos e novos seguem UTC naive
  explícito no SQLite. O teste de reabertura preserva dados e atraso.
- LMS legado era em memória: recuperação de instância encerrada não é possível.
  Banco final é persistente por configuração; pseudo-hash antigo requer reset
  administrativo, cujo CLI foi testado em banco persistente temporário.
- [Contratos e permissões](../docs/contracts.md) registram campos/status e mudanças
  deliberadas: remoção de hashes/segredos, identidade real e bloqueio de SQL arbitrário.

## Limites e riscos residuais

Esta é uma aplicação de exercício validada localmente, não uma certificação de
produção. Pagamento e notificação reais não estão integrados; listagens não têm
paginação; SQLite síncrono pode bloquear o event loop em cargas grandes; tokens
Flask não possuem denylist de revogação. Compatibilidade MD5/plaintext é
transitória e deve ser removida após migração/reset. Nenhuma vulnerabilidade npm
reportada não equivale a ausência universal de vulnerabilidades.

As regras MVC e os 33 findings foram revisados com testes e inspeção; não se
promete “zero anti-patterns”. A execução foi por Codex seguindo as instruções da
skill; nenhum transcript fictício de Claude Code ou de CI remoto foi criado.

Rollback de código: reverter o commit de refatoração, sem force-push. Para dados,
parar a aplicação e usar o backup criado antes da migração; não restaurar SQL
arbitrário público ou credenciais em implantação exposta. Ensaiar em cópia antes
de qualquer operação sobre banco real.
