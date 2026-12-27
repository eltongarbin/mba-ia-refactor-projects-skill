# Análise de projeto

## Inventário e stack

- Usar `rg --files` ou inventário sem executar o projeto. Excluir `.git`,
  `.venv`, `node_modules`, builds, vendored, a skill e bancos locais.
- Python: `pyproject.toml`, requirements e imports; Flask por `Flask`,
  `Blueprint` e `add_url_rule`; Django por settings/urls/models; FastAPI por
  `FastAPI` e APIRouter. Não assumir Flask pela extensão `.py`.
- JavaScript/TypeScript: package.json + lock + imports. Express por `express()`
  e router; Nest por decorators/modules. Distinguir dependência declarada de
  framework realmente utilizado e versão de lock de versão instalada.
- Outras stacks: pom/gradle e annotations Spring; csproj e ASP.NET; go.mod e
  handlers Go; Gemfile e Rails; composer e Laravel. Se não houver adaptador,
  ler manifests, entry point e rotas nativos, declarar limites e adaptar o
  workflow em vez de converter o projeto para Python ou JavaScript.
- Banco: imports/drivers, URI de configuração, migrações, CREATE TABLE,
  modelos ORM, constraints e PRAGMAs. Um arquivo `.db` sozinho não identifica
  política transacional. Não ler `.env` para imprimir segredos.

## Mapa arquitetural

Traçar `HTTP → rota/view → controller → serviço → model/repositório → banco`.
Anotar componentes externos, fluxo de erro, lifecycle de conexão e transação.
Não atribuir MVC só porque existem pastas models e routes. Verificar quem lê
request, executa SQL, decide regras de domínio e serializa a resposta.

Registrar quantidade de arquivos fonte (incluindo init/seed quando no escopo)
e linhas físicas, além de lista de exclusões. Arquivos vazios contam no total.
Usar `nl -ba` ou AST para linhas exatas. Ler fonte completa; um regex é apenas
um sinal e arquivos enormes exigem leitura por trechos, não inferência.

## Domínio e contratos

Inferir domínio de entidades e operações, não do nome do diretório: um
"ecommerce" pode implementar um LMS com cursos, matrículas e pagamentos.
Inventariar cada método/path, parâmetros, exemplos, status de sucesso/erro,
JSON, efeitos persistentes, autenticação e dependências. Ler api.http,
README e testes, mas considerar o código como fonte do comportamento real.

## Formato do resumo

```text
PHASE 1: PROJECT ANALYSIS
Project / base commit:
Language / evidence:
Framework / declared / locked / installed:
Dependencies / database / tables:
Domain:
Current architecture:
Source files / physical lines / exclusions:
Entry point / routes / tests:
Limits / unknowns:
```

Não confundir análise estática com execução: boot e regressão pertencem à
validação. O helper de inventário é somente leitura, não um auditor completo.
