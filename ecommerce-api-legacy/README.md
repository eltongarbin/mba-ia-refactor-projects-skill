# ecommerce-api-legacy

LMS API (com fluxo de checkout) em Node.js/Express usada como entrada do desafio `refactor-arch`.

## Como rodar

```bash
npm install
npm start
```

A aplicação sobe em `http://localhost:3000`. O banco SQLite é em memória e já carrega seeds automaticamente no boot.

## Pagamentos

O processamento de pagamento fica desabilitado por padrão. Nesse modo, `POST /api/checkout` responde `503` até que um processador seja configurado. Para habilitar explicitamente a simulação local:

```bash
PAYMENT_MODE=demo npm start
```

O modo `demo` é apenas uma simulação determinística baseada no prefixo do número informado; não valida cartões, não se conecta a um provedor e não realiza cobranças. Não habilite esse modo em produção. Os testes injetam processadores falsos e não usam serviços ou dados de pagamento reais.

Exemplos de requisições estão em `api.http`.
