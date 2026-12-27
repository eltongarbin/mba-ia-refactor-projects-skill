# ecommerce-api-legacy

LMS API (com fluxo de checkout) em Node.js/Express usada como entrada do desafio `refactor-arch`.

## Como rodar

```bash
npm install
npm start
```

A aplicação sobe em `http://localhost:3000`. O banco SQLite é em memória e já carrega seeds automaticamente no boot. Para persistência entre reinicializações, configure um caminho de banco apropriado para o ambiente; não use banco de produção em testes.

## Autenticação e autorização

Somente `GET /api/health`, `POST /api/register`, `POST /api/verify-email` e `POST /api/login` são públicos. Todo o restante sob `/api` exige um token Bearer válido, não revogado e não expirado, ligado a uma conta ativa. Uma conta desativada ou inexistente não pode continuar usando uma sessão existente. A role atual da conta é lida do banco em cada requisição protegida; trocar a role invalida imediatamente o acesso administrativo das sessões existentes.

- `POST /api/register` recebe `{ "name": "...", "email": "...", "password": "..." }`. Uma senha nova precisa ter de 12 a 256 caracteres. O cadastro cria apenas contas `user`; campos adicionais, inclusive `role`, são rejeitados. Endereços novos e já cadastrados recebem o mesmo status `202` e corpo genérico; o cadastro não concede sessão.
- `POST /api/verify-email` recebe `{ "token": "..." }`. O token aleatório é de uso único, expira em 24 horas e somente seu digest SHA-256 é persistido. A confirmação válida habilita o login; token inválido, expirado ou reutilizado retorna `400`.
- O envio passa por uma outbox persistida, com conteúdo criptografado via AES-256-GCM. `EMAIL_OUTBOX_ENCRYPTION_KEY` deve conter uma chave de 32 bytes codificada em base64url (43 caracteres). Sem chave válida, o cadastro falha com `503` antes de criar a conta. Após entrega, o conteúdo cifrado é apagado da linha da outbox.
- Não há provedor de e-mail incluído nem envio externo implícito. O adaptador é injetável em `createApp`; o adaptador padrão falha deliberadamente, mas a outbox permanece pendente para retry. Produção precisa injetar um adaptador real e operar um consumidor/retry que chame `emailOutboxService.dispatchPending()`; sem isso, a conta ficará sem conseguir confirmar o endereço, apesar da resposta genérica `202`. O adaptador recebe uma chave de idempotência para reduzir duplicidade em retries. Mantenha a chave de criptografia estável enquanto houver mensagens pendentes; rotação precisa de procedimento para drenar ou recriptografar a outbox.
- `POST /api/login` recebe `{ "email": "...", "password": "..." }`. O mínimo de 12 caracteres não se aplica ao login: contas antigas migradas são consideradas verificadas e contas existentes com senhas scrypt de 8–11 caracteres continuam podendo autenticar. Uma conta nova não verificada, inativa, inexistente ou com credenciais inválidas retorna a mesma resposta `401`. Senhas são armazenadas usando scrypt assíncrono; cada processo limita a quatro derivações simultâneas e rejeita excesso com `429`.
- Cadastro, confirmação e login compartilham um limite padrão de 60 requisições por IP a cada 60 segundos. Excesso retorna `429` e `Retry-After`. `AUTH_RATE_LIMIT_MAX` e `AUTH_RATE_LIMIT_WINDOW_MS` configuram o limite (a janela é limitada a uma hora). O controle é em memória e por processo, não substitui rate limiting distribuído/edge em implantações com múltiplas instâncias.
- `TRUST_PROXY_HOPS` controla quantos proxies a aplicação considera confiáveis ao derivar o IP do cliente (`0` por padrão; valores aceitos de `0` a `10`). Configure apenas com a topologia conhecida: permita tráfego à aplicação somente pelos proxies confiáveis e certifique-se de que eles sobrescrevem/normalizam `X-Forwarded-For`. Não aumente esse valor para confiar indiscriminadamente em headers enviados pelo cliente.
- Somente o login retorna `access_token`, `token_type`, `expires_at` e um resumo do usuário sem a senha. O token opaco contém 256 bits aleatórios, expira em sete dias e somente seu digest SHA-256 é persistido em `auth_sessions`.
- `POST /api/logout` revoga o token apresentado. Um token revogado, expirado, malformado ou desconhecido retorna `401` em requisições protegidas. Sessões expiradas ou revogadas só são removidas após 30 dias; a limpeza é uma operação de manutenção em lotes (`sessionMaintenanceService.purgeOldSessions()`), sem agendamento automático e sem execução no caminho de autenticação.
- Não existe endpoint público para atribuir roles ou criar administradores. A provisão de administradores exige um procedimento operacional autorizado; nenhuma conta ou senha administrativa padrão é criada.
- `GET /api/admin/financial-report` é restrito à role `admin` e retorna `403` para usuários autenticados sem essa role. Totais financeiros exatos são computados para os cursos da página selecionada; a lista de alunos traz no máximo os 100 mais recentes por curso (configurável até esse teto), em ordem decrescente de matrícula.
- `POST /api/checkout` recebe somente `{ "course_id": 1, "card": "..." }` (o campo legado `c_id` também é aceito) e exige o cabeçalho `Idempotency-Key` com 16–128 caracteres ASCII permitidos. Gere uma chave por checkout lógico e reutilize-a em retries da mesma solicitação; a mesma chave com dados diferentes retorna `409`. Campos de identidade/conta enviados pelo cliente são rejeitados. O usuário da matrícula é sempre o principal autenticado, nunca um ID ou e-mail do corpo da requisição.
- A autorização e a captura ocorrem fora das transações SQLite. O sistema só registra pagamento/matrícula após captura confirmada. Resultado externo incerto ou falha local após captura retorna `202` com `attempt_id`, estado e cabeçalho `Location`; consulte `GET /api/checkout/attempts/:attemptId` com a mesma sessão autenticada. A tentativa só é visível ao seu titular. Cartão não é persistido nem incluído no fingerprint; use somente dados fictícios até integrar um provedor aprovado.
- `DELETE /api/users/:id` continua desativado: para um usuário autenticado retorna sempre `410` e não executa operação de persistência. Sem autenticação, a requisição retorna `401`.

### Contas legadas e re-enrollment seguro

A API aceita no login apenas hashes no formato scrypt. Ela não aceita nem atualiza automaticamente hashes legados mais fracos. Se uma conta existente não puder autenticar, não tente contornar o conflito criando ou assumindo outra conta usando apenas o mesmo endereço de e-mail. A recuperação/re-enrollment deve ocorrer por processo operacional confiável que verifique a identidade do titular e atualize a credencial da conta existente, preservando seu ID e os vínculos de matrículas/pagamentos. Não há endpoint de recuperação de senha neste serviço. O banco operacional não foi inspecionado; a presença e o estado de contas legadas permanecem pendentes de inventário e validação no ambiente responsável.

## Pagamentos

O processamento de pagamento fica desabilitado por padrão. Nesse modo, `POST /api/checkout` responde `503` até que um processador seja configurado. O código não inclui integração com provedor real nem um modo `live`. Para habilitar somente a simulação local em desenvolvimento, configure um segredo aleatório estável de pelo menos 32 bytes:

```bash
export PAYMENT_IDEMPOTENCY_SECRET="$(node -e 'process.stdout.write(require("node:crypto").randomBytes(32).toString("base64url"))')"
NODE_ENV=development PAYMENT_MODE=demo npm start
```

Guarde o segredo em armazenamento apropriado e mantenha-o estável enquanto existirem tentativas e retries; trocar o segredo altera os digests das chaves idempotentes. O modo `demo` é apenas uma simulação determinística baseada no prefixo do número informado; não valida cartões, não se conecta a um provedor e não realiza cobranças. A aplicação rejeita a inicialização com `PAYMENT_MODE=demo` fora de `NODE_ENV=development` ou `test`. Os testes usam somente processadores falsos e dados sintéticos.

## Valores monetários e migração explícita

A moeda do domínio de pagamento é BRL. `courses.price_cents`, `payments.amount_cents` e o snapshot em `checkout_attempts.amount_cents` são centavos inteiros seguros; o contrato público continua expondo valores em unidades principais (por exemplo, `99.90`) e o processador recebe `amountCents` junto de `currency: 'BRL'`. Valores legados em `REAL` são convertidos com arredondamento *half up*. Essa conversão usa o número que o SQLite consegue retornar; ela não recupera dígitos decimais que já tenham sido perdidos na representação binária `REAL`.

O boot normal nunca converte silenciosamente um esquema legado sem as colunas de centavos. A migração é explícita, versionada e deve ser ensaiada primeiro em uma cópia verificada. Só execute em um banco persistente com backup confirmado, janela/manutenção e aprovação do operador responsável:

```bash
DATABASE_PATH=/caminho/para/copia-aprovada.sqlite \
MONEY_MIGRATION_ACK=I_HAVE_A_BACKUP_AND_APPROVAL \
npm run migrate:money
```

Não execute esse comando contra o banco operacional durante a validação deste desafio. Valores negativos, inválidos, fora da faixa segura, esquema parcial ou centavos existentes inválidos fazem a migração falhar; não há conversão automática de volta para o esquema antigo.

## Outbox de e-mail

A outbox guarda conteúdo criptografado, reivindica mensagens com leases de 60 segundos, usa retries exponenciais com limite de uma hora e envia no máximo oito tentativas por padrão. O helper `runEmailOutboxWorker()` em `src/email-outbox-worker.js` é cancelável por `AbortSignal`. O processo standalone `npm run worker:email` em `src/email-outbox-worker-main.js` abre uma base SQLite persistente existente (não aceita `:memory:`), inicializa o schema sem inserir seeds e encerra a conexão ao receber `SIGINT`/`SIGTERM`. Ele deve receber o mesmo `DATABASE_PATH` e `EMAIL_OUTBOX_ENCRYPTION_KEY` estável usado pelo serviço HTTP, além do caminho de um módulo de adaptador controlado pelo deployment:

```bash
export DATABASE_PATH=/caminho/absoluto/para/app.sqlite
export EMAIL_OUTBOX_ENCRYPTION_KEY="$EMAIL_OUTBOX_KEY_FROM_SECRET_STORE"
export EMAIL_DELIVERY_ADAPTER_MODULE=/caminho/absoluto/email-delivery-adapter.js
npm run worker:email
```

O módulo configurado deve exportar `createEmailDeliveryAdapter()`, que retorna um objeto com `sendVerificationEmail(message)`. Não há módulo/provedor real incluído nem credenciais no repositório. `EMAIL_OUTBOX_POLL_INTERVAL_MS` (padrão 5000, máximo 3600000) e `EMAIL_OUTBOX_BATCH_SIZE` (padrão 50, máximo 100) ajustam polling e lote. O consumidor emite logs agregados de lote e erros sem incluir endereço, token ou payload; métricas, alertas, política de reinício e runbook ainda precisam ser configurados no deployment.

A entrega é *at least once*, não exatamente uma vez; uma falha após aceitação pelo provedor pode ocasionar nova tentativa, portanto o adaptador deve honrar a chave estável `email-outbox-<id>`. Sem adaptador e consumidor implantados e monitorados, e-mail de verificação não é considerado operacional em produção.

## Pendências de arquitetura

- `F-11` — implementação de autorização/captura, estados de incerteza, idempotência e consulta autenticada estão no código; ativação de pagamentos reais continua bloqueada pela ausência de provedor selecionado e validado.
- `F-13` — centavos BRL e migração explícita estão implementados, mas a migração em dados persistentes requer validação e aprovação operacional; ela não foi executada neste trabalho.
- `F-15` — outbox criptografada, leases, retry, helper cancelável, bootstrap standalone e logs agregados estão no código; operação de produção continua pendente de adaptador real, configuração no deployment, métricas/alertas, política de reinício e runbook.
- `F-4` — permanece HIGH e aberto até o responsável fornecer e aprovar um agregado não identificável dos formatos de credenciais legadas. Hashes, e-mails, IDs e registros individuais não devem ser compartilhados ou inspecionados para esta avaliação.
- A Fase 3 permanece **INCOMPLETE** até que essas dependências operacionais e a validação atual estejam concluídas.

Exemplos de requisições estão em `api.http`.
