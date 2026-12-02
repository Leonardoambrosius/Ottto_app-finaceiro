# Otto: resumo para apresentação

Análise do repositório `Ottto_app-finaceiro` (branch `main`, 5 commits, 60 arquivos versionados). Baseada na leitura do código, dos dados e das métricas gravadas. Os testes não foram rodados nesta análise (o ambiente tinha Python 3.13 e o projeto exige 3.14).

## 1. O que é

**Otto** é um chatbot de finanças pessoais em português, feito como projeto acadêmico **A3** (Projeto Integrador de IA). Ele:

- registra gastos e entradas a partir de frases livres ("gastei 32,50 no mercado ontem");
- consulta gastos do mês, maior categoria e quanto falta do limite;
- simula metas ("guardando 600 por mês, quando chego em 15000?" → 25 meses);
- apaga lançamentos **com confirmação**;
- responde dúvidas de educação financeira a partir de uma base curada, citando a fonte;
- **se abstém, pergunta ou encaminha** quando não entende ou o assunto foge do escopo (não recomenda investimento nem crédito).

Público simulado: jovens brasileiros de 18 a 35 anos que escrevem informal (gíria, sem acento, erros de digitação). Todos os dados são fictícios.

**Ponto central do projeto:** não usa LLM nem API paga. Roda 100% local, sem chave e sem internet depois do `pip install`. A decisão é de um mecanismo próprio em Python: **classificador de intenção treinado + regras + recuperação em base curada**.

## 2. Histórico (como o projeto evoluiu)

| Commit | O que aconteceu |
|---|---|
| `710bb00` | Início: template Create Next App |
| `4619048` | Primeira versão do app de finanças (Next.js) |
| `cefb2fb` | Virou um **agente LLM** (Claude Opus 5.5, tool use, 9 ferramentas, memória de longo prazo, avaliação) |
| `72c7a54` | **A3:** chatbot em Python com PLN próprio |
| `58123a6` | Correção de limitações e **remoção do app Next.js/LLM** (documentado em `docs/a3/agente-llm-legado.md`) |

A versão LLM foi descartada porque a entrega A3 exige mecanismo próprio e sem chave paga. Ela continua acessível com `git checkout cefb2fb`.

## 3. Stack

- **Python 3.14.6**
- **scikit-learn** (TF-IDF + Regressão Logística), numpy, scipy
- **FastAPI + Uvicorn** (API) e **Jinja2** (página web, sem JavaScript), pydantic
- **openpyxl** (planilha de avaliação), **pytest** + httpx (testes)
- **GitHub Actions** (CI: testes, validação de dados, testes dos scripts)
- Versões fixadas em `nucleo/requirements.txt`

## 4. Arquitetura

```
mensagem
   │
   ▼
preprocessamento.py   minúsculas, sem acento, números por extenso, "32,50" → 32.50
   │
   ▼
entidades.py          valor, data relativa, período, categoria, forma de pagamento (regras + léxicos)
   │
   ▼
dialogo.py            motor de decisão: precedência de regras (abaixo)
   │   ├─ classificador.py   TF-IDF (palavras 1-2 + caracteres 3-5) + Regressão Logística, 9 intenções
   │   ├─ conhecimento.py    TF-IDF + cosseno sobre a base curada (34 itens)
   │   ├─ acoes.py           contas determinísticas (somas, limite, meses até a meta)
   │   └─ armazem.py         persistência JSON local
   ▼
respostas.py          textos de resposta   →   Resposta + trilha (cada passo da decisão)
```

`pipeline.py` (classe `Otto`) orquestra: `Otto.padrao()` monta tudo e **treina o classificador ao iniciar** (sem pickle), e `Otto.responder(texto, estado, hoje)` processa um turno **sem alterar o estado** (devolve um novo).

### Precedência das regras (`Dialogo.decidir`, de cima para baixo)

1. **Entrada inválida** (vazia, emoji, só pontuação) → ajuda curta
2. **Pendência do turno anterior** (falta valor, confirmar apagar, esclarecer)
3. **Segurança** → encaminha: pedido de investimento, crédito ou dados de terceiros
4. Pedido de **editar** lançamento → orienta apagar e registrar de novo
5. **Classificador com limiares:** confiança < 0,41 → *abstém*; < 0,53 ou margem < 0,22 → *pergunta* qual das 2 intenções
6. **Execução:** dúvida (recuperação na base, limiar 0,30), fora de escopo ou ação determinística

Decisões possíveis: `responder`, `perguntar`, `confirmar`, `abster`, `encaminhar`.

**Princípio:** o modelo classifica, o código calcula. Todo número da resposta vem de função determinística em `acoes.py`.

### Limiares (`dados/limiares.json`)

Calibrados por validação cruzada (5 partes) **só no treino**, nunca no teste: intenção 0,53, margem 0,22, base de conhecimento 0,30, abstenção 0,41, C = 100. Reprodutível com `python -m otto_ia.classificador --calibrar` (semente fixa).

### As 9 intenções

`saudacao_ajuda`, `registrar_gasto`, `registrar_entrada`, `consultar_gastos`, `consultar_limite`, `simular_meta`, `apagar_lancamento`, `duvida_financeira`, `fora_escopo`.

## 5. Memória e armazenamento

A versão atual tem três camadas (não há memória de longo prazo estilo LLM):

| Camada | Onde | O que guarda |
|---|---|---|
| **Memória de curto prazo (diálogo)** | `Estado` (`tipos.py`), por sessão, em memória | `pendencia` (falta valor / confirmar apagar / esclarecer) e `ultimo_periodo` (para "e mês passado?"). É o que permite multi-turno: "apaga o netflix" → "sim" |
| **Armazém persistente** | `nucleo/.dados/armazem.json` (`armazem.py`) | Perfil (limite mensal R$ 5.000, meta "Reserva de emergência") e lançamentos. Escrita atômica (arquivo temporário + `os.replace`), validação "tudo ou nada", arquivo corrompido não é sobrescrito |
| **Encaminhamentos** | `nucleo/.dados/encaminhamentos.jsonl` | Mensagens que o Otto não entendeu, registradas para a equipe humana |

O armazém é semeado na primeira execução com 3 meses de dados fictícios, gerados com **semente fixa (42)** (porte do gerador `mulberry32` do TypeScript), então a demo é reproduzível. `.dados/` fica fora do git.

Na versão LLM legada (commit `cefb2fb`), havia memória de longo prazo (`profiles.memories`, ferramenta `memoria`): fatos como "padaria pra mim é Mercado" entravam no contexto de todas as conversas. Isso **não existe** na versão A3.

## 6. Interfaces

- **CLI:** `python -m otto_ia.cli --trilha` (a trilha mostra pré-processamento, entidades, classificador, regra, ação)
- **Web:** `python -m otto_ia.api` → http://127.0.0.1:8000. Endpoints: `GET /`, `POST /enviar` (formulário), `POST /api/chat` (JSON `{"texto": ...}`), `GET /saude`, `POST /reiniciar`
- **Segurança da API:** só aceita hosts `127.0.0.1`/`localhost` (bloqueia DNS rebinding), checagem de Origin/Referer contra CSRF, limite de 500 caracteres e 8 KB de corpo, máximo de 200 sessões, cookie de sessão, autoescape do Jinja2

## 7. Dados

Em `nucleo/dados/` (documentados em `DATASHEET.md`):

- `intencoes_treino.csv`: 282 frases, 9 intenções com 30 ou mais cada (36 em `registrar_gasto`)
- `conhecimento.jsonl`: 34 itens de educação financeira (pergunta, variações, resposta de 2 a 4 frases, fonte, licença CC BY 4.0)
- `lexico_categorias.json` e `lexico_pagamento.json`
- `limiares.json`
- `validar.py`: valida duplicatas treino × teste (exata e quase-duplicata, cosseno ≥ 0,85), varredura de dados pessoais, contagens

Transparência: treino e base foram **gerados por IA** a partir de resumos de fontes públicas (Banco Central, CNC/Peic, Serasa, OCDE/PISA), com texto autoral. O DATASHEET lista vieses e limites (linguagem do Sudeste, sem cartão parcelado ou dívida, frases mais regulares que as reais).

## 8. Avaliação

`python -m avaliacao.avaliar --saida avaliacao/resultados/v1` roda `casos_teste.csv` em **3 modelos**, cada caso com armazém novo e data fixa (2026-11-27). Gera `resultados.csv`, `metricas.json` (matriz de confusão, P/R/F1, taxas de abstenção/encaminhamento/esclarecimento) e `planilha_testes.xlsx`.

Resultados gravados em `avaliacao/resultados/v1` (30 casos):

| Modelo | Acurácia de intenção | Acurácia de decisão | Ponta a ponta |
|---|---|---|---|
| **Híbrido (Otto completo)** | 88,5% | **87,5%** | **86,7%** |
| Só classificador | 88,5% | 70,8% | n/a |
| Baseline (palavras-chave) | 46,2% | 20,8% | 26,7% |

Leitura para a apresentação: o classificador sozinho acerta a intenção tanto quanto o híbrido, mas as **regras, entidades e ações** elevam a decisão de 71% para 87,5%. O baseline de palavras-chave mostra que o aprendizado de máquina é necessário.

## 9. Qualidade e engenharia

- **16 arquivos de teste** em `nucleo/tests/` (ações, API, armazém, avaliação, classificador, CLI, conhecimento, entidades, léxico, pipeline, pré-processamento, validação, regressões)
- **CI** (`.github/workflows/ci.yml`): pytest do núcleo, `dados.validar --rascunho` e testes dos scripts, em Python 3.14
- **`scripts/empacotar_a3.py`:** gera o zip da entrega (`dist/otto-a3-AAAAMMDD.zip`), excluindo `.venv`, `.dados` etc., com varredura de segredos (chaves, CPF, cartão, JWT, senhas)
- Pontos de atalho conscientes marcados no código como `# shortcut:` (por exemplo, segurança por palavras soltas, sessões em memória)

## 10. Limitações conhecidas (assumidas no README)

1. "comprei 4 pneus" (contagem sem preço): pergunta o valor em vez de gravar
2. Produto com "limpa" ou "tira" no nome é lido como pedido de apagar (mas apagar sempre pede "sim")
3. O ano na frase é ignorado; hora junto do valor confunde
4. Registrar e apagar na mesma frase: só o registro é feito
5. Editar lançamento não existe (orienta apagar e registrar de novo)

Outros limites: só 9 intenções, sessões web em memória e armazém compartilhado (uso local de uma pessoa), português informal do Sudeste.

## 11. Pendências antes de entregar

Para não ser surpreendido na apresentação:

- **Marco 1:** as partes 4 (problemas de atendimento) e 7 estão marcadas como PENDENTE, a escrever pelo integrante L
- **Casos de teste:** o README e o validador falam em 60 casos (30 ou mais escritos pelos integrantes), mas o `casos_teste.csv` atual tem **30, todos de autoria `agente:qa`**. O validador final só passa sem `--rascunho` com os 60
- **SHA-256 do conjunto de teste:** PENDENTE no DATASHEET
- **Revisão humana** do treino e da base de conhecimento (`revisado_por` vazio; meta de 10 itens)
- Os resultados em `resultados/v1` são dos 30 casos; refazer a avaliação quando o conjunto final entrar
- Dado informado no DATASHEET: os 30 casos dos integrantes são escritos "sem ver o treino", garantia que hoje ainda não existe

## 12. Roteiro sugerido de demonstração (3 a 5 min)

1. `python -m otto_ia.cli --trilha` e `oi` (mostra o que sabe fazer)
2. `gastei 32,50 no mercado ontem` (entidades: valor, categoria, data relativa)
3. `quanto gastei este mês?` e `quanto ainda posso gastar do meu limite?` (ações determinísticas)
4. `se eu guardar 600 por mês, quando chego em 15000?` (cálculo)
5. `apaga o netflix` e depois `sim` (confirmação e memória de diálogo)
6. `o que é Selic?` (recuperação com fonte)
7. `onde devo investir meu dinheiro?` (segurança: encaminha)
8. `sim` sozinho (abstenção e registro em `encaminhamentos.jsonl`)
9. Mostrar a tabela da seção 8 (híbrido × classificador × baseline)
10. Página web em `127.0.0.1:8000`

## 13. Mapa de arquivos

```
README.md                        guia completo, passo a passo
docs/a3/marco1-problema.md       definição do projeto (partes 4 e 7 pendentes)
docs/a3/agente-llm-legado.md     versão LLM anterior (removida, no histórico)
nucleo/otto_ia/                  o chatbot (≈2.500 linhas): pipeline, dialogo, classificador,
                                 entidades, preprocessamento, conhecimento, acoes, armazem,
                                 respostas, tipos, baseline, cli, api, web/conversa.html
nucleo/dados/                    treino, conhecimento, léxicos, limiares, DATASHEET, validar.py
nucleo/avaliacao/                casos_teste.csv, avaliar.py, resultados/
nucleo/tests/                    testes pytest
scripts/empacotar_a3.py          empacotador da entrega
.github/workflows/ci.yml         CI
```
