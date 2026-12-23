# ecommerce-api-legacy

LMS API (com fluxo de checkout) em Node.js/Express usada como entrada do desafio `refactor-arch`.

## Como rodar

```bash
npm install
npm start
```

A aplicação sobe em `http://localhost:3000`. O banco SQLite é em memória e já carrega seeds automaticamente no boot. Para persistência entre reinicializações, configure um caminho de banco apropriado para o ambiente; não use banco de produção em testes.

## Autenticação e autorização

Somente `GET /api/health`, `POST /api/register` e `POST /api/login` são públicos. Todo o restante sob `/api` exige um token Bearer válido, não revogado e não expirado, ligado a uma conta ativa. Uma conta desativada ou inexistente não pode continuar usando uma sessão existente. A role atual da conta é lida do banco em cada requisição protegida; trocar a role invalida imediatamente o acesso administrativo das sessões existentes.

- `POST /api/register` recebe `{ "name": "...", "email": "...", "password": "..." }`. A senha precisa ter de 8 a 256 caracteres. O cadastro cria apenas contas `user`; campos adicionais, inclusive `role`, são rejeitados. Um e-mail já cadastrado retorna `409`.
- `POST /api/login` recebe `{ "email": "...", "password": "..." }`. Credenciais inválidas ou uma conta inativa retornam a mesma resposta `401`. Senhas são armazenadas usando scrypt assíncrono; cada processo limita a quatro derivações simultâneas e rejeita excesso com `429`.
- Cadastro e login compartilham um limite padrão de 60 requisições por IP a cada 60 segundos. Excesso retorna `429` e `Retry-After`. `AUTH_RATE_LIMIT_MAX` e `AUTH_RATE_LIMIT_WINDOW_MS` configuram o limite (a janela é limitada a uma hora). O controle é em memória e por processo, não substitui rate limiting distribuído/edge em implantações com múltiplas instâncias.
- `TRUST_PROXY_HOPS` controla quantos proxies a aplicação considera confiáveis ao derivar o IP do cliente (`0` por padrão; valores aceitos de `0` a `10`). Configure apenas com a topologia conhecida: permita tráfego à aplicação somente pelos proxies confiáveis e certifique-se de que eles sobrescrevem/normalizam `X-Forwarded-For`. Não aumente esse valor para confiar indiscriminadamente em headers enviados pelo cliente.
- Cadastro e login retornam `access_token`, `token_type`, `expires_at` e um resumo do usuário sem a senha. O token opaco contém 256 bits aleatórios, expira em sete dias e somente seu digest SHA-256 é persistido em `auth_sessions`.
- `POST /api/logout` revoga o token apresentado. Um token revogado, expirado, malformado ou desconhecido retorna `401` em requisições protegidas.
- Não existe endpoint público para atribuir roles ou criar administradores. A provisão de administradores exige um procedimento operacional autorizado; nenhuma conta ou senha administrativa padrão é criada.
- `GET /api/admin/financial-report` é restrito à role `admin` e retorna `403` para usuários autenticados sem essa role.
- `POST /api/checkout` recebe somente `{ "course_id": 1, "card": "..." }` (o campo legado `c_id` também é aceito). Campos de identidade/conta enviados pelo cliente são rejeitados. O usuário da matrícula é sempre o principal autenticado, nunca um ID ou e-mail do corpo da requisição.
- `DELETE /api/users/:id` continua desativado: para um usuário autenticado retorna sempre `410` e não executa operação de persistência. Sem autenticação, a requisição retorna `401`.

### Contas legadas e re-enrollment seguro

A API aceita no login apenas hashes no formato scrypt. Ela não aceita nem atualiza automaticamente hashes legados mais fracos. Se uma conta existente não puder autenticar, não tente contornar o conflito criando ou assumindo outra conta usando apenas o mesmo endereço de e-mail. A recuperação/re-enrollment deve ocorrer por processo operacional confiável que verifique a identidade do titular e atualize a credencial da conta existente, preservando seu ID e os vínculos de matrículas/pagamentos. Não há endpoint de recuperação de senha neste serviço. O banco operacional não foi inspecionado; a presença e o estado de contas legadas permanecem pendentes de inventário e validação no ambiente responsável.

## Pagamentos

O processamento de pagamento fica desabilitado por padrão. Nesse modo, `POST /api/checkout` responde `503` até que um processador seja configurado. Para habilitar explicitamente a simulação local em desenvolvimento:

```bash
NODE_ENV=development PAYMENT_MODE=demo npm start
```

O modo `demo` é apenas uma simulação determinística baseada no prefixo do número informado; não valida cartões, não se conecta a um provedor e não realiza cobranças. A aplicação rejeita a inicialização com `PAYMENT_MODE=demo` a menos que `NODE_ENV` seja explicitamente `development` ou `test`; mantenha o ambiente de produção configurado como `NODE_ENV=production`. Os testes injetam processadores falsos e não usam serviços ou dados de pagamento reais.

Exemplos de requisições estão em `api.http`.
