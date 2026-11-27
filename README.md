# Otto

Assistente de dinheiro para brasileiros: você **anota gastos falando** ("gastei 45 no mercado hoje, no Pix") e **pergunta o que quiser** ("posso gastar R$ 200 no fim de semana?"). O Otto responde com os seus números, em linguagem simples.

Web app instalável (PWA): abre no navegador e vai para a tela inicial do celular como um app.

## O que tem nesta versão

| Tela | O que faz |
|---|---|
| Entrar | Login sem senha: código de 6 dígitos no e-mail (funciona também dentro do app instalado). |
| Boas-vindas | Nome, faixa de renda e limite de gastos do mês (com sugestão). |
| Conversa | Otto muda de cara conforme o mês (feliz, pensando, preocupado). Perguntas sugeridas, por texto ou voz. Resposta em cartão com número, barra, detalhes e dica. |
| Anotar | Fala ou escreve o gasto/entrada; a IA preenche valor, categoria, data e forma de pagamento; você confere e corrige antes de salvar. |
| Extrato | Lançamentos do mês por dia, total que entrou/saiu, navegação entre meses, apagar lançamento. |
| Ajustes | Nome, limite mensal, meta (quanto quer juntar e quanto já guardou), baixar dados em planilha, sair, apagar conta. |
| Privacidade | Rascunho da política (LGPD) para revisão jurídica. |

Fora do escopo por enquanto: modo empresa / impostos CBS-IBS, conexão com bancos (Open Finance), notificações push, contas a vencer.

## Como funciona

- **Next.js 16** (App Router, Server Actions) + **Tailwind 4**, fonte Nunito empacotada.
- **Supabase**: login por código no e-mail e banco Postgres. Cada tabela tem *Row Level Security*: uma pessoa nunca lê nem altera dados de outra (testado em `supabase/tests/rls_test.sql`).
- **Claude** (`claude-opus-5-5`, via `@anthropic-ai/sdk`) com *structured outputs*: a resposta sempre volta num formato fixo que a tela sabe desenhar, então não há texto solto para interpretar.
  - Entender lançamento: esforço `low`.
  - Responder pergunta: esforço `medium`; o servidor monta um resumo do mês (totais, limite, categorias, últimos lançamentos) e o Otto só pode usar esses dados.
  - *Fallback* no servidor (`fallbacks: "default"`): se o modelo recusar, a própria API tenta outro modelo na mesma chamada.
  - Limite diário de chamadas por pessoa (`OTTO_AI_DAILY_LIMIT`, padrão 80), contado no banco.
- **Voz**: reconhecimento de fala do próprio navegador (`pt-BR`). O áudio não passa pelos nossos servidores. Onde o navegador não tem (ex.: Firefox), aparece só o campo de texto.
- Valores sempre em **centavos inteiros**; datas no fuso de Brasília.

```
src/
  app/
    actions.ts            # todas as ações do servidor (validadas com zod)
    (app)/                # telas que exigem login: conversa, anotar, extrato, ajustes
    entrar/ boas-vindas/ privacidade/
    api/exportar/         # download CSV dos dados (LGPD)
    manifest.ts           # PWA
  lib/
    otto.ts               # chamadas ao Claude (prompts + esquemas)
    summary.ts            # resumo do mês (testado)
    money.ts dates.ts     # R$ e datas (testados)
    data.ts               # leitura do banco
  proxy.ts                # renova sessão e protege as rotas
supabase/
  migrations/0001_init.sql
  templates/codigo.html   # e-mail com o código
public/sw.js              # service worker (página offline)
```

## Rodar no seu computador

Precisa de Node 22 e Docker.

```bash
npm install
npx supabase start          # sobe banco + login local e aplica a migration
cp .env.example .env.local  # preencha com a URL/chave que o comando acima mostrou e sua ANTHROPIC_API_KEY
npm run dev
```

Os e-mails com o código chegam no Mailpit local: http://127.0.0.1:54324

## Testes

```bash
npm test          # dinheiro, datas e resumo do mês
npm run test:db   # aplica o esquema num Postgres descartável e testa a segurança por usuário
npm run lint && npm run typecheck && npm run build
```

O CI do GitHub (`.github/workflows/ci.yml`) roda tudo isso a cada push.

## Colocar no ar

1. **Supabase**: crie um projeto em supabase.com (região São Paulo). Em *SQL Editor*, rode `supabase/migrations/0001_init.sql` (ou `npx supabase link` + `npx supabase db push`).
2. Em *Authentication → Email Templates*, nos modelos **Magic Link** e **Confirm signup**, use o conteúdo de `supabase/templates/codigo.html` (precisa ter `{{ .Token }}`, que é o código).
3. Em *Authentication → SMTP*, configure um provedor de e-mail próprio (Resend, SendGrid, Amazon SES…). O e-mail padrão do Supabase tem limite baixo de envios e não serve para produção.
4. **Vercel**: importe o repositório e configure as variáveis de `.env.example`. Em *Authentication → URL Configuration* do Supabase, coloque o domínio da Vercel como *Site URL*.
5. **Anthropic**: crie a chave em console.anthropic.com e defina um limite de gasto mensal na conta.

## Antes de abrir para o público

- [ ] Revisar `src/app/privacidade/page.tsx` com um advogado e preencher razão social, CNPJ, encarregado (DPO) e região do servidor.
- [ ] Termos de uso.
- [ ] SMTP próprio com domínio verificado (SPF/DKIM).
- [ ] Monitoramento de erros (ex.: Sentry) e alerta de custo da API.
- [ ] Testar a voz em iPhone (Safari) e Android (Chrome) reais.
