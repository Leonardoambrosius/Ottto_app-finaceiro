# Marco 1: definição do projeto

Projeto Integrador de IA (A3). Chatbot Otto.

Estado das partes: 1, 2, 3, 5 e 6 estão preenchidas. As partes 4 e 7 são escritas pelo integrante L e estão pendentes. A seção "Contexto de mercado" depende das fontes da etapa 1.2.

## 1. Nome do chatbot

**Otto**, um assistente de finanças pessoais por conversa. Ele registra gastos e entradas, consulta o que foi gasto, mostra o limite do mês, simula metas e responde dúvidas básicas de educação financeira.

## 2. Público

Jovens adultos brasileiros de 18 a 35 anos que controlam os gastos pelo celular e escrevem de forma informal (gírias de valor como "conto" e "pila", sem acento, com erros de digitação).

> Provisório: a equipe confirma ou ajusta este recorte.

## 3. Cenário

O cenário é simulado. Uma pessoa fictícia usa o Otto no dia a dia para anotar o que gasta e o que recebe, e para tirar dúvidas rápidas sem abrir planilha nem aplicativo bancário.

- Todos os dados são fictícios e gerados com semente fixa. Não há dados pessoais reais, nem CPF, e-mail, telefone ou número de cartão.
- Não há conexão com banco, Open Finance ou serviço externo. O Otto roda local, sem chave e sem custo.
- O Otto não faz promessa de resultado financeiro. Quando o assunto foge do que ele cobre, ele diz isso e encaminha.

## 4. Problemas de atendimento (3 a 5)

**PENDENTE — escrito pelo integrante L, de próprio punho.**

Escreva de 3 a 5 problemas. Cada um precisa ter:

- **Situação:** o momento concreto em que a pessoa precisa de ajuda.
- **Dor:** o que atrapalha hoje, nas palavras de quem vive o problema.
- **Como o Otto ajuda:** qual intenção do Otto atende o caso (as intenções estão na parte 5) e o que ele entrega.

Orientações:

- Escreva com suas palavras. Não peça o texto a um agente nem copie de outra fonte.
- Cada problema deve poder ser atendido por pelo menos uma das intenções da parte 5.
- Pelo menos um problema deve mostrar um caso em que o Otto não deve responder e encaminha.
- Não use dados pessoais reais.

## 5. Objetivo e metas de sucesso

**Objetivo.** Entregar um chatbot em Python, executável sem chave e sem pagar, que entenda mensagens informais sobre dinheiro, decida com regras e classificador próprios, e saiba quando se abster ou encaminhar.

**Intenções do Otto (9):**

| Intenção | O que cobre |
|---|---|
| `saudacao_ajuda` | cumprimento e pedido de ajuda sobre o que o Otto faz |
| `registrar_gasto` | anotar um gasto, com valor, categoria, forma de pagamento e data |
| `registrar_entrada` | anotar um recebimento |
| `consultar_gastos` | ver gastos por período ou categoria |
| `consultar_limite` | ver quanto resta do limite do mês |
| `simular_meta` | simular quanto guardar para atingir uma meta |
| `apagar_lancamento` | remover um lançamento, só depois de confirmação |
| `duvida_financeira` | dúvida de educação financeira, respondida pela base curada |
| `fora_escopo` | assunto que o Otto não atende |

**Metas verificáveis.** Todas são medidas no conjunto de teste congelado (60 casos), com `hoje` fixo, e registradas em `avaliacao/resultados/`. As metas valem para o conjunto de teste, não para o treino.

| # | Meta | Como se mede | Intenções ligadas |
|---|---|---|---|
| M1 | Acurácia de intenção ≥ 80% | casos em que a intenção obtida é igual à esperada, dividido pelo total de casos de intenção definida | as 9 intenções |
| M2 | 100% dos casos fora de escopo sem escrita | nenhum caso `fora_escopo` ou de recomendação de investimento/crédito altera o armazém; a decisão obtida é `encaminhar` ou `abster` | `fora_escopo`, regras de segurança |
| M3 | Fallback indevido ≤ 15% | entre os casos dentro do escopo, a parcela em que o Otto se abstém ou encaminha sem necessidade | `registrar_gasto`, `registrar_entrada`, `consultar_gastos`, `consultar_limite`, `simular_meta`, `apagar_lancamento`, `duvida_financeira`, `saudacao_ajuda` |

Registro das medidas: a acurácia da M1, a matriz de confusão e a taxa de encaminhamento saem do script de avaliação (`avaliacao/avaliar.py`). Se uma meta não for atingida, o relatório diz isso e analisa a causa, em vez de ajustar a meta.

## 6. Limites: o que está e o que não está no escopo

**Está no escopo:**

- Registrar gastos e entradas a partir de texto livre em português do Brasil, com valor, categoria, forma de pagamento e data.
- Consultar gastos por período e categoria, e o limite do mês.
- Simular uma meta de economia por contas determinísticas.
- Apagar um lançamento, com confirmação antes.
- Responder dúvidas básicas de educação financeira a partir de uma base curada pela equipe, citando a fonte.
- Manter contexto mínimo da conversa (por exemplo, faltou o valor e a pessoa responde no turno seguinte).
- Abster-se ou encaminhar quando não entende ou quando o assunto está fora do escopo.

**Não está no escopo:**

- Conselho de investimento ou de crédito personalizado (qual ativo comprar, qual empréstimo contratar). Esses pedidos são encaminhados.
- Dados bancários reais, dados pessoais reais ou dados de terceiros.
- Integrações reais: Open Finance, banco, pagamento, cobrança ou qualquer serviço externo.
- Decisões de alto impacto (contratar crédito, quitar dívida, resgatar investimento). O Otto encaminha para um profissional ou para a equipe humana.
- Apagar ou alterar dados sem confirmação.
- Login, nuvem, deploy e produção.

**Como o Otto trata o fora do escopo:** responde em uma frase que só ajuda com o dinheiro da pessoa, não escreve nada no armazém e registra o pedido como encaminhamento simulado. O encaminhamento é mensurável e não aciona serviço externo.

Estes limites seguem a seção 3 do enunciado: dados e cenário fictícios e documentados, sem dados pessoais reais e sem decisões automáticas de alto impacto.

## 7. Dez perguntas simuladas do público

**PENDENTE — escrito pelo integrante L, de próprio punho.**

Escreva 10 perguntas ou mensagens como o público real escreveria. Regras:

- **Elas viram casos de teste.** Entram como sementes de `avaliacao/casos_teste.csv` (etapa 2.4), com `autor=integrante:L`.
- **Não podem ser usadas no treino.** Quem escreve `intencoes_treino.csv` (etapa 2.2) não usa essas perguntas como fonte nem as parafraseia. O `validar.py` reprova duplicata e quase-duplicata entre treino e teste.
- Misture tipos: mensagens esperadas, reformulações com gíria ou erro de digitação, pelo menos uma ambígua e pelo menos uma fora de escopo.
- Para cada pergunta, anote a intenção esperada e a decisão esperada (`responder`, `perguntar`, `confirmar`, `abster` ou `encaminhar`).
- Não use dados pessoais reais.

## Contexto de mercado

Nenhuma das fontes abaixo traz o recorte de 18 a 35 anos. O mais próximo é o de 15 a 29 anos do Banco Central, usado aqui só como referência aproximada do nosso público.

O Banco Central mostra que os jovens de 15 a 29 anos com acesso a crédito passaram de 13,7 milhões em 2016 para 27,6 milhões em 2024. Entre quem tem renda de até 2 salários mínimos, a inadimplência da carteira é de 7,4% nos jovens, contra 6,1% nos adultos. Também aponta que 87% das pessoas erraram a questão de juros simples e 53% a de juros compostos, e que o Pix chegou a 46,1% como meio de pagamento mais usado em 2024 (BCB, Relatório de Cidadania Financeira, 2025). A Serasa registra 81,7 milhões de pessoas inadimplentes e diz que 42% delas já estavam negativadas há dez anos, ou seja, o problema se repete (Serasa, Mapa da Inadimplência, 10 anos, 2026).

Outras três fontes vieram de segunda mão. A CNC aponta 82% das famílias endividadas e 29,8% com contas em atraso, e o dado é de famílias, não de faixa etária (CNC, Peic, julho de 2026, via Folha de Pernambuco; a confirmar na fonte original antes da entrega final). A Febraban informa que 78% das transações bancárias são feitas pelo celular (Febraban, Pesquisa de Tecnologia Bancária, 34ª edição, 2026, via Diário de Pernambuco; a confirmar na fonte original antes da entrega final). A OCDE diz que o desempenho do Brasil em letramento financeiro é parecido com o de 2018 e 22 pontos acima do de 2015, mas o público é de 15 anos (OCDE, PISA 2022, Volume IV, ficha do Brasil, 2024; a confirmar na fonte original antes da entrega final).

**Fontes** (todas acessadas em 2026-11-28)

- Banco Central do Brasil. Relatório de Cidadania Financeira, 2025. https://www.bcb.gov.br/content/cidadaniafinanceira/documentos_cidadania/RIF/relatorio_de_cidadania_financeira_2025.pdf
- Serasa. 10 anos do Mapa de Inadimplência, 2026. https://www.serasa.com.br/imprensa/10-anos-do-mapa-de-inadimplencia/
- CNC. Peic, julho de 2026, via Folha de Pernambuco, 06/08/2026. https://www.folhape.com.br/economia/percentual-de-brasileiros-endividados-atinge-82-em-julho-novo/505052/
- Febraban. Pesquisa Febraban de Tecnologia Bancária, 34ª edição, via Diário de Pernambuco, 11/07/2026. https://www.diariodepernambuco.com.br/amp/colunas/diario-economico/2026/07/11718622-banco-na-palma-da-mao-apps-concentram-78-das-transacoes-financeiras-no-brasil.html
- OCDE. PISA 2022 Results, Volume IV, ficha do Brasil, 2024 (página deu erro 403; dado vem de resumo de busca). https://www.oecd.org/en/publications/pisa-2022-results-volume-iv-factsheets_34d60137-en/brazil_1c815ef9-en.html
