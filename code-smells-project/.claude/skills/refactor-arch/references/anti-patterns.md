# Catálogo de anti-patterns

Severidade depende de contexto e impacto. CRITICAL: exposição grave ou quebra
completa da separação; HIGH: forte violação MVC/SOLID ou integridade; MEDIUM:
duplicação, performance moderada, validação; LOW: clareza e manutenção local.
Confirmar fonte → operação perigosa antes de reportar. Não reproduzir segredos.

| ID | Padrão e severidade usual | Sinal verificável | Evitar falso positivo | Transformação |
|---|---|---|---|---|
| AP01 | SQL Injection — CRITICAL | Entrada de request concatenada/interpolada em SQL executado | SQL parametrizado ou identificador de allowlist fixa não é injection | T01 |
| AP02 | Segredos hardcoded/expostos — CRITICAL | Chave/senha literal em config, resposta ou log | Placeholder de `.env.example` sem valor real não é segredo | T02 |
| AP03 | God Class/arquivo — CRITICAL | Um componente reúne roteamento, persistência e regras de múltiplos domínios | Tamanho sozinho não comprova | T03 |
| AP04 | Criptografia/serialização de senha insegura — CRITICAL | MD5/base64/plaintext ou hash retornado em DTO público | Hash não é encrypt; checar uso, não só import | T04 |
| AP05 | Operação privilegiada sem autorização — CRITICAL | SQL/reset/delete/relatório sensível exposto sem verificação de papel/identidade | Middleware global pode proteger a rota | T05 |
| AP06 | Escrita múltipla sem atomicidade — HIGH | Pedido/matrícula/pagamento em commits separados ou sem rollback | Checar unidade de trabalho e lock; serialize não equivale a transação | T06 |
| AP07 | Estado global/acoplamento — HIGH | Conexão compartilhada, cache ilimitado, serviço concretizado dentro de controller | Objeto imutável ou pool gerenciado não é global mutável perigoso | T07 |
| AP08 | Regras de negócio em rotas/controllers — HIGH | Cálculo, desconto, checkout e SQL dentro do handler | Validação HTTP superficial pode ficar na borda | T03 |
| AP09 | N+1 — MEDIUM | Query dentro de loop por entidade/relacionamento lazy | Identity map pode reduzir chamadas; confirmar medição na Fase 3 | T08 |
| AP10 | Validação ausente/inconsistente — MEDIUM | Tipos inesperados chegam a comparação, join, int ou SQL; create difere de update | Rotas tipadas podem validar IDs mas não JSON | T09 |
| AP11 | Erros duplicados/engolidos — MEDIUM | catch/bare except repetidos, erro DB ignorado, stack devolvida | Mapear handlers centrais antes de reportar | T10 |
| AP12 | API deprecated — MEDIUM | Query.get em SQLAlchemy 2; datetime.utcnow no Python >=3.12 | Exigir versão/evidência oficial; não chamar toda API antiga de deprecated | T11 |
| AP13 | Magic numbers — LOW | Limites, faixas e descontos sem nomes/config | Constante de protocolo óbvia não exige abstração | T12 |
| AP14 | Nomes opacos/imports mortos — LOW | u/e/p/cid em regra longa, imports realmente não usados | Siglas do domínio ou variável local curta podem ser claras | T12 |
| AP15 | Duplicação de DTO/condicionais — LOW | Serializer manual repetido, if True/else False | Views distintas podem exigir DTOs diferentes | T12 |

## APIs deprecated: confirmação e equivalentes

- SQLAlchemy >=2.0: `Model.query.get(id)` é legacy; usar
  `db.session.get(Model, id)` preservando retorno None/404.
  [Fonte oficial](https://docs.sqlalchemy.org/en/20/orm/queryguide/query.html#sqlalchemy.orm.Query.get).
- Python >=3.12: `datetime.utcnow()` deprecated; preferir
  `datetime.now(timezone.utc)`. Migrar armazenamento e comparação juntos;
  SQLite/DateTime pode devolver valores naive, mesmo com timezone=True.
  [Fonte oficial](https://docs.python.org/3.12/library/datetime.html#datetime.datetime.utcnow).
- Para Node/Express e demais stacks, consultar documentação e runtime
  detectados. Base64 inseguro para senha NÃO é API deprecated. Não inventar
  um finding de deprecação para preencher checklist.

- Dependência explicitamente deprecated: o mantenedor de `node-sqlite3` declara
  o projeto descontinuado. Distinguir esse status de versão apenas antiga.
  [Fonte oficial](https://github.com/TryGhost/node-sqlite3). Para runtimes Node
  compatíveis, avaliar `node:sqlite` e testar binding, erros, transações e
  lifecycle; não trocar driver sem verificar versão e concorrência.
