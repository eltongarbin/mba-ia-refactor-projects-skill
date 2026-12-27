# Template do relatório

```markdown
# ARCHITECTURE AUDIT REPORT — <projeto>

## Fase 1 — Análise

- Base: <SHA imutável>; caminhos relativos à raiz do projeto.
- Stack: <linguagem, versões declaradas/resolvidas/executadas e evidências>.
- Domínio / arquitetura / banco / tabelas:
- Arquivos fonte / linhas físicas / exclusões / entry point:
- Método: leitura semântica assistida pelo inventário; limites:

## Resumo

| CRITICAL | HIGH | MEDIUM | LOW | Total |
|---|---|---|---|---|
| <n> | <n> | <n> | <n> | <soma> |

## Findings

### F01 — [CRITICAL] <nome> (APxx)

- Arquivo: `caminho:linha-inicial-linha-final` no commit-base.
- Evidência: <expressão ou descrição confirmável sem valores sensíveis>.
- Impacto: <consequência concreta>.
- Recomendação: <ação específica, camadas alvo, Txx>.
- Aceitação: <teste observável, inclusive negativo>.

<repetir em ordem CRITICAL → HIGH → MEDIUM → LOW>

## APIs deprecated

<Ocorrências, versão aplicável, equivalente e URL oficial; ou não confirmado,
com justificativa. Distinguir versão declarada de runtime executado.>

## Contratos e plano para a Fase 3

<Rotas, métodos, payloads e resultados atuais; estrutura alvo; sequência;
dados/migração; mudanças de segurança explícitas; testes e rollback.>

## Confirmação

Status: AGUARDANDO_CONFIRMACAO.
Pergunta: Confirma a Fase 3 deste plano de refatoração?
Resposta humana: pendente.
Refatoração, boot e regressão: NÃO EXECUTADOS nesta fase.
```

Numerar IDs por projeto; usar intervalos pequenos e incluir contexto de função.
Basear totais nos headings e não em contagem manual inconferível. Manter linhas
referidas no SHA original após o código mudar. Na Fase 3 anexar resolução sem
reescrever evidências originais. Não marcar validação sem executar testes reais.
