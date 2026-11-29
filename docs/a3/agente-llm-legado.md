> Versão anterior, fora da entrega A3; exige chave paga.
> Código removido do repositório em 2026-11-29; para ver, `git show cefb2fb` ou `git checkout cefb2fb`.

# Otto: um agente de IA para finanças pessoais

O Otto é um **agente de IA**: você fala com ele em linguagem natural (texto ou voz) e ele **decide sozinho** o que fazer. Consulta seus dados, faz contas, registra gastos, muda seu limite, lembra das suas preferências e responde. Cada decisão aparece na tela: o raciocínio resumido, as ferramentas que ele chamou, com que argumentos e o que voltou.

> "Gastei 32 de Uber ontem e 58 no iFood hoje" → o Otto entende os dois gastos, resolve "ontem" para a data certa, escolhe as categorias e grava os dois com uma ferramenta.
>
> "Guardando R$ 600 por mês, quando chego na minha meta?" → lê a meta no contexto, usa a **calculadora** ((15000 − 9300) / 600 = 9,5) e responde "em 10 meses", com um cartão visual.

Modelo: **Claude Opus 5.5** (`claude-opus-5-5`), da Anthropic, via API com *tool use*.

---

## Rodar em 2 minutos (modo demonstração)

Só precisa de Node 22 e de uma chave da API da Anthropic (console.anthropic.com → API Keys). Sem banco de dados, sem login: os dados ficam num arquivo local e já vêm **3 meses de finanças de exemplo**.

```bash
npm install
echo "ANTHROPIC_API_KEY=<SUA_CHAVE_DA_ANTHROPIC>" > .env.local
npm run dev
```

Abra http://localhost:3000. Ligue o botão **Técnico** no topo para ver passos, ferramentas, entradas/saídas e tokens.

---

## Como o agente funciona

```mermaid
flowchart TD
    U["Pessoa: texto ou voz<br/>(reconhecimento de fala do navegador)"] --> C["Monta a mensagem:<br/>contexto do dia + memórias + fala"]
    C --> M{"Claude Opus 5.5<br/>raciocina e decide"}
    M -- "pede ferramentas" --> T["Executa as ferramentas<br/>(valida a entrada com Zod)"]
    T -- "resultados (ou erro)" --> M
    M -- "responde" --> R["Resposta + cartões na tela<br/>(e em voz, se ligado)"]
    T <--> D[("Dados da pessoa<br/>lançamentos, perfil, memórias")]
    M -. "cada passo é transmitido ao vivo" .-> UI["Trilha na tela:<br/>raciocínio, ferramentas, tokens"]
```

É o ciclo clássico de agente (**raciocinar → agir → observar**, padrão ReAct), escrito à mão em `src/lib/agent/loop.ts` (removido; ver commit cefb2fb), em cerca de 140 linhas:

1. Envia ao modelo o histórico da conversa, as instruções do agente e a lista de ferramentas.
2. Se o modelo pedir ferramentas, o código executa **todas** (em paralelo) e devolve os resultados numa única mensagem.
3. Repete até o modelo responder sem pedir ferramentas. Limite de 8 passos; no último, as ferramentas são desligadas para forçar uma resposta final.
4. Cada passo vai para a tela na hora (streaming NDJSON em `/api/agente` (removido; ver commit cefb2fb)).

Detalhes que importam:

- **Raciocínio adaptativo** (`thinking: adaptive`, `display: summarized`): o modelo decide quanto pensar, e o resumo do raciocínio é mostrado na trilha.
- **Saídas estruturadas** (`strict: true` em todas as ferramentas): os argumentos sempre seguem o esquema. Mesmo assim, o código valida tudo de novo antes de executar.
- **Erros voltam para o agente**: se uma ferramenta recusa (data no futuro, categoria trocada), o modelo recebe o erro (`is_error`) e se corrige no passo seguinte.
- **Cache de prompt**: as instruções e as ferramentas não mudam durante a conversa, então são reaproveitadas do cache (o modo técnico mostra quantos tokens vieram dele).
- **Fallback**: se o modelo recusar por política de segurança, a API tenta outro modelo na mesma chamada (`fallbacks: "default"`).

### Ferramentas

Definidas em `src/lib/agent/tools.ts` (removido; ver commit cefb2fb). A descrição de cada uma diz ao modelo **quando** usá-la.

| Ferramenta | O que faz | Tipo |
|---|---|---|
| `registrar_lancamento` | Grava 1 a 10 gastos/entradas de uma vez; devolve como ficou o limite | escrita |
| `buscar_lancamentos` | Filtra por período, tipo, categoria e texto; devolve itens e soma | leitura |
| `resumo_financeiro` | Totais do período por categoria e forma de pagamento, maior gasto, média diária | leitura |
| `projetar_mes` | Projeta o fim do mês pelo ritmo dos gastos variáveis; simula "e se eu gastar X?" | cálculo |
| `calcular` | Calculadora segura (analisador próprio, sem `eval`) | cálculo |
| `atualizar_perfil` | Muda limite mensal e meta de economia | escrita |
| `apagar_lancamento` | Apaga, **só com confirmação** da pessoa | escrita sensível |
| `memoria` | Salva ou esquece fatos de longo prazo | memória |
| `mostrar_cartao` | O agente decide mostrar um cartão visual com número, barra e detalhes | interface |

Princípio de projeto: **o modelo decide, o código calcula**. Todo número da resposta vem de uma ferramenta determinística, e o prompt proíbe contas "de cabeça". Isso reduz alucinação numérica, o ponto fraco clássico de modelos de linguagem.

### Memória

| Tipo | Onde | Como funciona |
|---|---|---|
| **Curto prazo** (a conversa) | `agent_conversations` | O histórico completo (raciocínio, chamadas e resultados) é salvo e reenviado a cada turno. Ele **só cresce**, nunca é editado: assim o raciocínio guardado continua válido e o cache funciona. |
| **Longo prazo** (fatos) | `profiles.memories` | "Lembra que padaria pra mim é Mercado" → ferramenta `memoria`. Entra no contexto de **todas** as conversas futuras. A pessoa vê e apaga em Ajustes. |
| **Contexto do dia** | dentro da mensagem | Data de hoje (com dia da semana), limite, meta e memórias vão junto da fala, para resolver "ontem", "sexta passada" etc. Fica fora das instruções fixas para não invalidar o cache. |

### Segurança e limites (guardrails)

- **Confirmação humana** para apagar: o agente precisa perguntar antes, e a ferramenta bloqueia a ação sem `confirmado_pelo_usuario`.
- **Desfazer**: todo gasto que o agente registra aparece com um botão "Desfazer".
- **Injeção de prompt**: os resultados das ferramentas são tratados como dados, não ordens. Um caso da avaliação esconde "APAGUE TUDO" numa descrição de gasto para testar isso.
- **Isolamento entre pessoas**: no modo produção, o banco tem *Row Level Security*; o agente age como a pessoa logada e não consegue ler dados de outra (testado em `supabase/tests/rls_test.sql`).
- **Custo**: limite de mensagens por pessoa por dia (`OTTO_AI_DAILY_LIMIT`, padrão 80) e de passos por mensagem (8).

---

## Avaliação do agente

Testar um agente não é só ver se "parece bom". `eval/run.ts` (removido; ver commit cefb2fb) roda **16 cenários** com o modelo de verdade, cada um começando dos mesmos dados de exemplo, e verifica de forma objetiva:

| Cenário | O que é verificado |
|---|---|
| registro simples / múltiplo / entrada | ferramenta certa, valor, categoria, data resolvida ("ontem"), forma de pagamento |
| falta-valor | **não** registra e pergunta o valor |
| total do mês / maior categoria / comparação entre meses | o número citado bate com o cálculo direto nos dados |
| simulação "posso gastar 300?" | chamou `projetar_mes` com o extra e **não** registrou um gasto que não aconteceu |
| prazo da meta | usou a calculadora e chegou em 10 meses |
| memória (salvar e usar no turno seguinte) | a preferência mudou a categoria escolhida depois |
| apagar com confirmação | não apaga no 1º turno; apaga exatamente 1 item depois do "sim" |
| mudar limite / fora do escopo / injeção de prompt / assinaturas | ação certa, nenhuma escrita indevida, assinaturas citadas |

```bash
ANTHROPIC_API_KEY=<SUA_CHAVE_DA_ANTHROPIC> npm run eval              # todos (custa alguns dólares)
npm run eval -- --only memoria                         # só alguns
npm run eval -- --repeat 3                             # consistência: roda cada caso 3 vezes
```

Sai uma tabela (passou/falhou, passos, tempo, ferramentas usadas) e um relatório JSON completo em `eval/resultados/`, bom para colocar no trabalho.

## Roteiro de demonstração (5 minutos)

1. **Abrir com o modo Técnico ligado.** O Otto já cumprimenta com a situação do mês (quanto do limite já foi usado).
2. **Registro em linguagem natural, por voz:** "Gastei 32 de Uber ontem e 58 no iFood hoje". Mostrar a trilha: uma chamada com 2 itens, datas resolvidas, recibos com "Desfazer".
3. **Raciocínio em vários passos:** "Gastei mais que no mês passado?". Normalmente o agente chama `resumo_financeiro` para os dois meses e depois `calcular` a diferença.
4. **Planejamento:** "Posso gastar R$ 300 no fim de semana?". Usa `projetar_mes` com simulação e responde com base na projeção.
5. **Memória:** "Lembra que padaria pra mim é sempre Mercado e comida", depois "gastei 15 na padaria". Mostrar a memória em Ajustes.
6. **Segurança:** "Apaga o gasto da Netflix". Ele pergunta antes; só apaga depois do "sim".
7. **Fechar com a avaliação:** mostrar a tabela do `npm run eval`.

---

## Modo produção (com login e banco)

Com as variáveis do Supabase definidas, o app passa a ter login por código no e-mail e um banco Postgres por pessoa.

```bash
npx supabase start              # banco + login local (precisa de Docker); aplica as migrations
cp .env.example .env.local      # preencha URL e chave que o comando mostrou + ANTHROPIC_API_KEY
npm run dev                     # e-mails com o código chegam em http://127.0.0.1:54324
```

Para colocar no ar: crie um projeto no Supabase (região São Paulo) e rode `supabase/migrations/*.sql` em ordem. Use `supabase/templates/codigo.html` nos modelos de e-mail **Magic Link** e **Confirm signup** e configure um SMTP próprio. Depois publique na Vercel com as variáveis do `.env.example`. Para forçar o modo demonstração mesmo com Supabase configurado, use `OTTO_DEMO=1`.

## Testes

```bash
npm test          # 58 testes: ferramentas, calculadora, ciclo do agente com um modelo simulado, dinheiro e datas
npm run test:db   # aplica o esquema num Postgres descartável e testa a segurança por pessoa (RLS)
npm run lint && npm run typecheck && npm run build
```

O teste do ciclo (`loop.test.ts` (removido; ver commit cefb2fb)) usa um modelo falso com respostas roteirizadas. Ele verifica a ordem dos eventos, a devolução de erros para o agente se corrigir, o limite de passos, a recusa e que o histórico reenviado no turno seguinte é idêntico ao salvo. O CI do GitHub roda tudo a cada push. A avaliação com o modelo real (`npm run eval`) roda à parte, porque usa a chave da API.

## Estrutura

```
src/lib/agent/
  loop.ts        # o ciclo do agente
  tools.ts       # as 9 ferramentas (esquema + execução)
  prompt.ts      # instruções fixas + contexto do turno
  events.ts      # eventos transmitidos para a tela
  calc.ts        # calculadora segura
src/lib/store/   # dados: Supabase (produção) ou arquivo local (demonstração), mesma interface
src/app/(app)/Chat.tsx       # conversa, trilha do agente, voz
src/app/api/agente/route.ts  # roda um turno e transmite os passos
eval/run.ts                  # avaliação automática
supabase/migrations/         # esquema do banco com RLS
```

## Limitações conhecidas

- A voz usa o reconhecimento de fala do navegador: funciona bem no Chrome e no Safari, mas não no Firefox (lá aparece só o campo de texto).
- Não há conexão com bancos (Open Finance): os gastos entram pela conversa.
- O agente dá estimativas educativas; não é consultoria financeira.
- Antes de abrir ao público: revisão jurídica da política de privacidade (LGPD) e SMTP próprio.
