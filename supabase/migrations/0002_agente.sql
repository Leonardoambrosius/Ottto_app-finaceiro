-- Otto como agente: memória de longo prazo e histórico das conversas.

-- Fatos que a pessoa pediu para o Otto lembrar (memória de longo prazo).
alter table public.profiles
  add column memories text[] not null default '{}'
  check (cardinality(memories) <= 30);

-- Memória de curto prazo: a conversa inteira, exatamente como foi trocada com o modelo
-- (inclui raciocínio, chamadas de ferramenta e resultados). Só cresce: nunca é editada.
create table public.agent_conversations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  messages jsonb not null default '[]'::jsonb check (jsonb_typeof(messages) = 'array'),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index agent_conversations_user on public.agent_conversations (user_id, created_at desc);

alter table public.agent_conversations enable row level security;

create policy "conversas: ler as próprias" on public.agent_conversations
  for select to authenticated using (user_id = auth.uid());
create policy "conversas: criar as próprias" on public.agent_conversations
  for insert to authenticated with check (user_id = auth.uid());
create policy "conversas: atualizar as próprias" on public.agent_conversations
  for update to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());
