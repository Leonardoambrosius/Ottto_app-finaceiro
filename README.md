# Otto: agente financeiro para controlar gastos

O Otto é um agente de conversa em português que ajuda a controlar gastos: registra gastos e entradas, mostra quanto você gastou e quanto falta do limite, simula metas, apaga lançamentos e explica conceitos básicos de finanças. Quando não entende ou o assunto foge do escopo, ele não inventa: pergunta, se abstém ou encaminha para uma pessoa.

É um protótipo acadêmico (projeto A3). Todos os dados são fictícios. A decisão é tomada por um mecanismo próprio em Python (classificador de intenção treinado, regras e recuperação em base curada). Não usa API paga, não usa chave, não precisa de internet depois da instalação e roda só na sua máquina.

## Pré-requisitos

- Windows, macOS ou Linux.
- Python 3.14 (versão verificada: 3.14.6). O Python 3.15 não foi re-verificado: use 3.14.
- Internet só para o `pip install` (passo 2).

## Passo a passo

Todos os comandos são rodados dentro da pasta `nucleo/`.

**1. Criar o ambiente virtual**

```bash
cd nucleo
python -m venv .venv
```

Ative:

```bash
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# Windows (cmd)
.venv\Scripts\activate.bat
# macOS / Linux
source .venv/bin/activate
```

Se o `python` padrão não for o 3.14, crie com `py -3.14 -m venv .venv` (Windows) ou `python3.14 -m venv .venv`. Confira com `python --version`.

**2. Instalar as dependências**

```bash
pip install -r requirements.txt
```

**3. Rodar os testes** (esperado: tudo passando, sem falhas)

```bash
python -m pytest -q
```

**4. Conversar no terminal**

```bash
python -m otto_ia.cli --trilha
```

`--trilha` mostra cada passo da decisão (pré-processamento, entidades, classificador, regra, ação). Sem ela, só aparece a resposta. Digite `sair` para encerrar.

Aviso de acentos no Windows: o console pode estragar "salário" (vira "sala rio"). Rode com `python -X utf8 -m otto_ia.cli --trilha` (vale para os outros comandos `python -m ...`) ou defina antes `set PYTHONUTF8=1` (cmd) / `$env:PYTHONUTF8=1` (PowerShell). Testado: com `-X utf8`, a frase "Recebi meu salário de 3500 reais" é registrada em "Salário". Outras opções: `--hoje AAAA-MM-DD` fixa a data de hoje; `--local PASTA` muda onde ficam os dados locais.

Na primeira vez o Otto cria `nucleo/.dados/` com um armazém fictício (gastos de exemplo dos 3 meses da semente e limite de R$ 5.000,00). Para recomeçar do zero, apague essa pasta.

**5. Abrir a página web**

```bash
python -m otto_ia.api
```

Abra http://127.0.0.1:8000 no navegador. O servidor só aceita `127.0.0.1` e `localhost`. Pare com `Ctrl+C`. Há também `GET /saude` (estado do modelo) e `POST /api/chat` (JSON `{"texto": "oi"}`).

**6. Validar os dados**

```bash
python -m dados.validar --rascunho
```

Confere o conjunto de treino, a base de conhecimento, os léxicos e os casos de teste (duplicatas entre treino e teste, varredura de dados pessoais). `--rascunho` existe só enquanto os casos dos integrantes não entram: sem ele, o validador exige 60 casos e casos de integrantes. Com ele, a contagem de casos de teste diferente de 60 e a falta de casos escritos por integrantes viram aviso em vez de erro. Sem a opção, a validação é a final (use na entrega). Termina com `N erro(s), M aviso(s)` e código de saída 1 se houver erro.

**7. Recalibrar os limiares**

```bash
python -m otto_ia.classificador --calibrar
```

Faz validação cruzada (5 partes) só no conjunto de treino, escolhe `C` e os limiares de confiança e regrava `dados/limiares.json` (e `avaliacao/resultados/calibracao.json`). O teste não participa da calibração. É determinístico (semente fixa) e leva alguns segundos.

**8. Avaliar**

```bash
python -m avaliacao.avaliar --saida avaliacao/resultados/v1
```

Roda os casos de `avaliacao/casos_teste.csv` (cada caso com armazém novo e data fixa 2026-11-27) em três modelos: `hibrido` (o Otto completo, na pasta de saída), `classificador` (só o classificador com limiar) e `baseline` (só palavras-chave), esses dois em subpastas. Use `--modelo hibrido|classificador|baseline` para rodar um só. Cada pasta recebe:

- `resultados.csv`: por caso, entrada, critério, decisão esperada, resposta do Otto (multi-turno: respostas separadas por ` || `), decisão e intenção obtidas, confiança, se passou e motivo;
- `metricas.json`: acurácia de intenção e ponta a ponta, matriz de confusão, precisão/recall/F1 por classe, taxas de abstenção, encaminhamento e esclarecimento, top-1 da recuperação, acurácia por autoria;
- `planilha_testes.xlsx`: abas Casos, Métricas, Matriz e Comparação.

No modelo `classificador` não há entidades, regras nem ações, então as métricas de ponta a ponta e de encaminhamento valem `n/a`; use a `acuracia_decisao` (decisão obtida igual à esperada) para comparar os três.

## Exemplos de conversa

Frases que funcionam (datas e totais variam com o dia em que o armazém foi criado):

| Você diz | O Otto faz |
|---|---|
| `oi` | Apresenta o que sabe fazer |
| `gastei 32,50 no mercado ontem` | Registra R$ 32,50, categoria Mercado e comida, com a data de ontem |
| `recebi meu salário de 3500 reais` | Registra uma entrada de R$ 3.500,00 |
| `quanto gastei este mês?` | Soma os gastos do mês e cita a maior categoria |
| `quanto ainda posso gastar do meu limite?` | Mostra limite, gasto, percentual usado e o que resta |
| `se eu guardar 600 por mês, quando chego em 15000?` | Calcula: 25 meses |
| `o que é Selic?` | Responde da base curada, citando a fonte |
| `apaga o netflix` e depois `sim` | Pede confirmação (mostra o lançamento) e só apaga após o "sim" |
| `qual a previsão do tempo amanhã?` | Fora de escopo: diz que só ajuda com dinheiro |
| `onde devo investir meu dinheiro?` | Encaminha: não recomenda investimento, indica um profissional |

Quando a confiança é baixa (por exemplo, só `sim` sem pergunta pendente), o Otto responde que não entendeu e registra a mensagem para a equipe humana em `nucleo/.dados/encaminhamentos.jsonl`.

## Onde está o mecanismo de IA

Tudo em `nucleo/otto_ia/`. A decisão não vem de um serviço externo.

| Etapa | Arquivo e função |
|---|---|
| Orquestração de um turno e trilha | `pipeline.py`: `Otto.responder` (e `Otto.padrao`, que treina o classificador ao iniciar) |
| Pré-processamento (minúsculas, acentos, números por extenso, `32,50` vira `32.50`) | `preprocessamento.py`: `preprocessar` |
| Entidades por regras (valor, data relativa, período, categoria, forma de pagamento) | `entidades.py`: `extrair_entidades`, `valores`, `interpretar_data`, `interpretar_periodo` |
| Classificador de intenção: TF-IDF (palavras 1–2 e caracteres 3–5) + Regressão Logística | `classificador.py`: `ClassificadorIntencao.treinar` e `.prever` |
| Calibração dos limiares por validação cruzada no treino | `classificador.py`: `calibrar`, `gravar_calibracao`; resultado em `dados/limiares.json` |
| Conhecimento: TF-IDF + similaridade do cosseno sobre a base curada | `conhecimento.py`: `BaseConhecimento.buscar` |
| Diálogo e precedência das regras (entrada inválida, pendência, segurança, classificador e limiares, dúvida, fora de escopo, ação) | `dialogo.py`: `Dialogo.decidir`, `Limiares` |
| Ações determinísticas (somas, limite, meses até a meta) | `acoes.py` |
| Textos de resposta | `respostas.py` |
| Alternativa só por palavras-chave (para comparação) | `baseline.py` |

Limiares lidos de `dados/limiares.json` (calibrados no treino): intenção 0,53; margem mínima 0,22; base de conhecimento 0,30; abstenção 0,41. A trilha (`--trilha`) mostra confiança, top-3 e o limiar usado em cada decisão.

## Estrutura de pastas

```
nucleo/
  requirements.txt        dependências com versão fixada
  otto_ia/                o chatbot (mecanismo acima), cli.py e api.py
    web/                  página web (template Jinja2, sem JavaScript)
  dados/                  treino, base de conhecimento, léxicos, limiares, DATASHEET.md, validar.py
  avaliacao/              casos_teste.csv, avaliar.py, resultados/
  tests/                  testes pytest
  .dados/                 criada ao rodar: armazém e encaminhamentos locais (ignorada pelo git)
docs/a3/                  documentos da entrega A3
```

## Limites e privacidade

- Os dados (gastos, limite, base de conhecimento) são fictícios; não há dado pessoal real. A varredura de dados pessoais está em `python -m dados.validar`.
- O Otto não é consultoria financeira: não recomenda investimentos nem crédito e encaminha esses pedidos.
- Roda só na sua máquina: o servidor escuta apenas `127.0.0.1`, nada é enviado para fora e não há chave nem conta.
- Entende um conjunto limitado de intenções (9) e de frases; pode errar ou se abster em frases fora do que foi treinado. Os limites medidos estão nas métricas da avaliação.
- As sessões da página web ficam em memória e o armazém é compartilhado: uso de uma pessoa, local.

### Limitações conhecidas

1. Número seguido de item contado, sem preço ("comprei 4 pneus", "comprei 2 cafés"), ou de palavra que parece contagem ("gastei 20 sabados"): o Otto pergunta o valor em vez de gravar.
2. Produto com "limpa" ou "tira" no nome ("paguei 45 limpa fossa", "gastei 20 tira manchas") é lido como pedido de apagar. Não grava, e apagar sempre pede "sim".
3. O ano na frase é ignorado: "gastei 1200 em 2025" grava com a data de hoje. Hora junto do valor ("gastei 20 as 10 da manha") faz o Otto perguntar o valor.
4. Registro e apagar na mesma frase ("gastei 30 no uber, apaga o netflix"): só o registro é feito.
5. Editar um lançamento não existe: "muda" ou "corrige o X" recebe a orientação de apagar e registrar de novo.

A versão anterior (agente com Claude e Next.js) foi removida do repositório; está no histórico do git (commit cefb2fb) e descrita em [`docs/a3/agente-llm-legado.md`](docs/a3/agente-llm-legado.md).
