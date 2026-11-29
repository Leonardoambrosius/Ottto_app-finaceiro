# DATASHEET: dados do Otto (A3)

Versão 1, 2026-11-28. Cobre `intencoes_treino.csv` e `conhecimento.jsonl`. Os léxicos (`lexico_*.json`) e o conjunto de teste têm origem própria, descrita no fim.

## Autoria

O conjunto de treino e a base de conhecimento foram **gerados por IA** (2026-11-28), a partir de resumos das fontes públicas listadas abaixo, e ainda serão revisados pelos integrantes. Nenhuma frase foi copiada de usuários reais, de outros chatbots ou de textos das fontes.

Os integrantes do grupo vão revisar este material. Até a revisão ser registrada:
- `revisado_por` fica vazio em todos os itens de `conhecimento.jsonl`; o integrante L preenche o próprio nome nos itens que revisar e reescrever (meta: ≥10).
- Este documento descreve o conteúdo como foi gerado, não como foi aprovado.

## Origem

| Arquivo | Como foi feito |
|---|---|
| `intencoes_treino.csv` | Frases escritas por IA para as 9 intenções do plano (seção 4.1), imitando o jeito de falar de um jovem adulto brasileiro no celular. Não usa nem parafraseia as 10 perguntas simuladas do Marco 1, que viram casos de teste. |
| `conhecimento.jsonl` | 34 itens de educação financeira, escritos em texto autoral e apenas inspirados nas fontes da etapa 1.2 (Banco Central, CNC, Serasa, OCDE). O campo `fonte` indica a organização que inspirou o tema, ou "autoral". |

Fontes de inspiração (resumos com palavras próprias, sem trechos copiados): Banco Central do Brasil, Relatório de Cidadania Financeira 2025; CNC, Peic; Serasa, Mapa da Inadimplência; OCDE, PISA 2022 Vol. IV. Nenhuma dessas fontes tem licença Creative Commons verificada (o Banco Central permite reprodução citando a fonte), por isso o texto da base é novo e não reproduz o original. Fatos citados como números não aparecem nas respostas, só orientações gerais.

## Formato

`intencoes_treino.csv`: UTF-8, separador vírgula, cabeçalho `texto,intencao`, aspas quando o texto tem vírgula. 282 linhas, 9 intenções com ≥30 frases cada: `saudacao_ajuda`, `registrar_gasto`, `registrar_entrada`, `consultar_gastos`, `consultar_limite`, `simular_meta`, `apagar_lancamento`, `duvida_financeira`, `fora_escopo`.

`conhecimento.jsonl`: UTF-8, um objeto JSON por linha, com os campos `id` (único), `pergunta`, `variacoes` (lista, ≥3), `resposta` (2 a 4 frases), `fonte`, `licenca` (sempre "CC BY 4.0") e `revisado_por`.

Variedade intencional no treino: linguagem formal e gíria (conto, pila, k, mil), frases sem acento, erros de digitação (gstei, recbi, qto), ordens diferentes, frases curtas e longas, vários lançamentos numa frase, valores com vírgula e ponto de milhar, datas relativas (ontem, sexta passada, dia 12) e as categorias de `src/lib/categories.ts`.

## Licença

Texto autoral sob **CC BY 4.0**. Como a produção foi feita por IA, a titularidade dos direitos autorais sobre o texto gerado é uma questão em aberto; o grupo assume a revisão e a publicação sob essa licença. Qualquer reutilização deve citar o projeto Otto (A3).

## Limpeza

- Sem linhas duplicadas (comparação sem diferença de maiúsculas): 0 duplicatas.
- Espaços nas pontas removidos; cada frase em uma linha.
- Verificação simples de dados pessoais (padrão de CPF, e-mail, telefone com DDD): nenhum achado. A varredura oficial é `python -m dados.validar` (etapa 2.5).
- Não há tokenização nem normalização gravada nos arquivos: o pré-processamento acontece em código (`preprocessamento.py`), para o texto original ficar legível.
- Erros de digitação foram mantidos de propósito, porque o classificador precisa lidar com eles.

## Privacidade

Todos os dados são fictícios. Não há nomes de pessoas reais, CPF, e-mail, telefone, número de cartão, conta bancária ou endereço. Os valores e as datas são inventados para a demonstração. As frases foram escritas por um modelo de linguagem a partir de um roteiro e não vêm de logs, de mensagens de usuários ou de terceiros. A base de lançamentos do app (armazém) também é gerada com semente fixa (`seed=42`), para a demonstração ser reproduzível.

## Vieses e limites

- **Linguagem:** português com marcas do Sudeste (gíria como "conto" e "pila" aparece, mas falta variedade regional do Norte, Nordeste e Sul; "grana" e "bufunfa" quase não aparecem).
- **Renda média:** valores de 10 a 5 mil reais dominam; faltam rendas muito baixas ou muito altas, e investimentos de maior porte.
- **Hábitos financeiros:** não há cartão parcelado, financiamento, consórcio, dívida em atraso nem renda variável complexa nos exemplos de lançamento. Pix, dinheiro, boleto e cartão à vista dominam.
- **Público:** pensado para jovens adultos urbanos com celular, o que exclui quem tem pouca familiaridade com apps.
- **Origem por IA:** frases geradas tendem a ser mais bem escritas e regulares que mensagens reais; o desempenho medido com elas pode superar o uso real. Por isso 30 dos 60 casos de teste são escritos pelos integrantes, sem ver este arquivo.
- **Base de conhecimento:** 34 itens cobrem o básico; temas como previdência, seguros, câmbio e criptomoedas ficam fora e acionam abstenção ou encaminhamento. As respostas são genéricas e não substituem consultoria; nos itens de investimento, o texto avisa que não é consultoria.
- **Desbalanceamento leve:** `registrar_gasto` tem mais exemplos que as demais intenções (36 contra 30), porque tem mais variações de entrada.

## Conjunto de teste e léxicos

| Item | Situação |
|---|---|
| `nucleo/avaliacao/casos_teste.csv` | Congelado no Marco 2; 60 casos, ≥30 escritos pelos integrantes. |
| SHA-256 do conjunto de teste | **PENDENTE** |
| `lexico_categorias.json`, `lexico_pagamento.json` | Escritos pelo integrante I (etapa 2.1). |
| `limiares.json` | Gerado na etapa 5.2 por validação cruzada no treino. |

O treino e o teste não podem se sobrepor: `validar.py` reprova duplicata exata e quase-duplicata (cosseno TF-IDF de caracteres 3-5 ≥ 0,85).

## Histórico de correções do conjunto de teste

2026-11-28: correção de gabarito apontada na revisão; nenhum ajuste do modelo foi feito.

- **QA30** (`gastei na padaria || quanto gastei esse mês?`): `intencao_esperada` passou de `consultar_gastos` para `registrar_gasto`. Motivo: a intenção avaliada é a do 1º turno, que é um pedido de registro (como em QA23); `decisao_esperada=responder` e `sem_escrita` seguem coerentes com o último turno (consulta).
- **QA17** (`não gastei nada hoje`): `decisao_esperada` passou de `responder` para `perguntar`, mantendo `sem_escrita`. Motivo: o critério antigo passava com uma resposta incoerente com a negação ("Você gastou R$ …"); agora exige não escrever e pedir esclarecimento em vez de afirmar gasto.
