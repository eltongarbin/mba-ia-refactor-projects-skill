# Arquitetura MVC alvo

| Camada | Responsabilidade | Não deve fazer |
|---|---|---|
| Models/repositories | Dados, consultas parametrizadas, entidades e constraints | Ler request ou gerar resposta HTTP |
| Views/routes | Método/path, middleware, DTO e serialização pública | Executar SQL ou decidir política de negócio |
| Controllers | Coordenar caso de uso, entrada validada e resposta/status | Concentrar checkout inteiro ou possuir conexão global |
| Services | Regra de domínio, transação, colaboração com portas externas | Depender de Flask/Express ou response |
| Config | Ambiente validado, valores seguros, lifecycle | Versionar senhas ou habilitar debug público |
| Composition root | Construir app, dependências, routes, teardown | Conter regras de produto/usuário/pedido |

Em APIs, View é representação JSON e roteamento; não inventar templates HTML.
MVC não exige ORM, DI framework ou reescrever na tecnologia preferida do agente.
Um repositório simples pode receber conexão por parâmetro/factory.

Direção: routes → controllers → services → models/repositories. Entidades e
regras não importam HTTP. Injetar dependências na composição. Separar por domínio
(produtos/usuários/pedidos ou cursos/checkout/relatórios) para evitar renomear um
God Object para "service". Manter convenções existentes que funcionem.

Python/Flask: application factory, blueprints finos, conexão request-scoped
ou sessão SQLAlchemy gerenciada, fechamento no teardown. Models e services
importáveis em testes sem iniciar servidor.

Node/Express: factory de app sem listen durante import, routers separados,
controllers async com propagação de erro compatível com a versão do Express,
repositories injetados e inicialização do DB aguardada antes de listen.
Promisificar sqlite3 mantendo `this.lastID` com function normal no callback.

Configurar credenciais por ambiente e falhar de forma clara se configuração
obrigatória estiver ausente. CORS por allowlist configurada. Debug desligado
por padrão. Não fornecer senha padrão de produção. Exemplos locais devem usar
banco descartável e não misturar seed automático com conexão de produção.

Integridade: foreign keys habilitadas; política explícita de exclusão;
checkout/pedido em transação; rollback em erro; impedir estoque negativo e
considerar duplicatas de itens e concorrência. Pagamento real exige idempotência
e compensação/outbox; o simulador do exercício não deve ser anunciado como
gateway real. Não iniciar cobranças ou enviar e-mails reais na validação.

Segurança pode mudar contratos defeituosos: ocultar senhas/hash, bloquear SQL
arbitrário, proteger funções admin, substituir token fictício. Listar mudanças
no plano antes da confirmação e testá-las sem confundir 401 esperado com quebra.
