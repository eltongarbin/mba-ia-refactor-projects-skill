# Validação e evidências

## Antes das mudanças

Após confirmação, criar ambiente isolado por projeto e banco temporário. Ler
scripts de start/install antes de executar. Fixar baseline de endpoints e dados,
registrar versões e falhas existentes. Comitar checkpoint ou usar branch sem
sobrescrever mudanças locais. Não efetuar cobrança, SMTP real ou reset de banco
persistente na validação. Usar gateway/notification fake injetado.

## Matriz mínima

| Área | Evidência exigida |
|---|---|
| Boot | Processo HTTP real inicia, probe de readiness sucede e encerra limpo |
| Contratos | Todos os métodos/paths originais, payloads válidos, status, JSON e efeitos |
| Persistência | Criar/ler/atualizar/excluir com IDs reais e reabrir banco quando aplicável |
| Segurança | Injection/apóstrofos, senha omitida, hash seguro, admin protegido, token inválido |
| Entrada | Corpo ausente/lista/JSON inválido, tipos errados, negativos, enums, datas e 404 |
| Atomicidade | Falha intermediária e concorrência não deixam pagamento/pedido/estoque parcial |
| Performance | Query count antes/depois para provar eliminação de N+1 |
| Deprecated | Checagem da versão e warnings; testar substituição preservando comportamento |
| Skill | Mesmos arquivos nos três projetos, referências resolvem e nenhuma aprovação inferida |

Flask: test client com app factory e DB temporário permite regressão detalhada;
complementar com subprocess + HTTP real. Express: app factory importável,
`node --test` ou testes HTTP com porta efêmera; aguardar DB ready e fechar pool.
Não usar apenas checagem sintática ou smoke GET como prova de todos os endpoints.

## Fechamento

Para cada finding: status RESOLVIDO/PARCIAL/PENDENTE, arquivos novos, teste
executado, resultado e risco residual. Incluir comandos exatos e saída real,
sem credenciais. Se ferramenta CLI não existir, declarar isso e não simular
transcript de execução. Testes bloqueados são bloqueados, nunca aprovados.

Checklist por projeto (marcar somente com evidência):

- [ ] Stack/domínio/quantidade confirmados.
- [ ] Auditoria com >=5 findings se houver problemas reais, linhas e severidades.
- [ ] Deprecações verificadas ou ausência justificada.
- [ ] Relatório revisado e Fase 3 confirmada explicitamente.
- [ ] Config, models, routes/views, controllers/services e erros separados.
- [ ] Boot real e todos os endpoints validados.
- [ ] Regressão funcional, negativa, segurança e integridade executada.
- [ ] Reauditoria com riscos residuais e logs reais.

Rollback: reverter somente o commit da refatoração sem reset destrutivo do
histórico; restaurar dados a partir do backup previsto na migração. Não reabrir
SQL arbitrário público ao reverter uma camada. Planejar migrações reversíveis
antes do deploy; não prometer rollback de dados inexistente.
