# Task Manager Flask

Aplicação refatorada para MVC, com configuração por ambiente, persistência
separada, serviços de domínio, controllers, rotas/JSON e tratamento central de erros.

Consulte o [README principal](../README.md) para instalação, inicialização,
credenciais de ambiente, invocação da skill e reprodução de testes.
Os [contratos e permissões](../docs/contracts.md) documentam mudanças de segurança.
Os [resultados e a resolução dos findings](../reports/phase-3-validation.md)
contêm os comandos, logs e limites da validação.

A skill está em `.claude/skills/refactor-arch/`. Os testes deste projeto ficam
em `tests/` e usam banco descartável, sem gateway/SMTP real.
