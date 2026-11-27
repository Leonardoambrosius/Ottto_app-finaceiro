-- Otto: esquema inicial (finanças pessoais).
-- Valores em centavos (inteiro) para nunca ter erro de arredondamento.

create table public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  name text check (char_length(name) <= 60),
  income_range text check (income_range in ('ate_2k', '2k_5k', '5k_10k', 'mais_10k')),
  monthly_limit_cents integer check (monthly_limit_cents is null or monthly_limit_cents between 0 and 100000000),
  goal_name text not null default 'Reserva de emergência' check (char_length(goal_name) <= 60),
  goal_target_cents integer check (goal_target_cents is null or goal_target_cents between 0 and 1000000000),
  goal_saved_cents integer not null default 0 check (goal_saved_cents between 0 and 1000000000),
  onboarded boolean not null default false,
  created_at timestamptz not null default now()
);

create table public.transactions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  kind text not null check (kind in ('gasto', 'entrada')),
  amount_cents integer not null check (amount_cents > 0 and amount_cents <= 100000000),
  category text not null check (char_length(category) <= 40),
  description text not null default '' check (char_length(description) <= 140),
  method text not null default 'nao_informado'
    check (method in ('pix', 'cartao_credito', 'cartao_debito', 'dinheiro', 'boleto', 'outro', 'nao_informado')),
  occurred_on date not null default current_date,
  source text not null default 'texto' check (source in ('voz', 'texto')),
  created_at timestamptz not null default now()
);

create index transactions_user_date on public.transactions (user_id, occurred_on desc);

-- Contador diário de chamadas à IA, para limitar custo por pessoa.
create table public.ai_usage (
  user_id uuid not null references auth.users (id) on delete cascade,
  day date not null default current_date,
  count integer not null default 0,
  primary key (user_id, day)
);

alter table public.profiles enable row level security;
alter table public.transactions enable row level security;
alter table public.ai_usage enable row level security;

create policy "perfil: ler o próprio" on public.profiles
  for select to authenticated using (id = auth.uid());
create policy "perfil: editar o próprio" on public.profiles
  for update to authenticated using (id = auth.uid()) with check (id = auth.uid());

create policy "lançamentos: ler os próprios" on public.transactions
  for select to authenticated using (user_id = auth.uid());
create policy "lançamentos: criar os próprios" on public.transactions
  for insert to authenticated with check (user_id = auth.uid());
create policy "lançamentos: editar os próprios" on public.transactions
  for update to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy "lançamentos: apagar os próprios" on public.transactions
  for delete to authenticated using (user_id = auth.uid());

-- ai_usage não tem políticas: só a função abaixo mexe nela.

-- Cria o perfil assim que a pessoa se cadastra.
create function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.profiles (id) values (new.id);
  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- Conta uma chamada à IA e diz se ainda está dentro do limite do dia.
create function public.use_ai_quota(daily_max integer) returns boolean
language plpgsql security definer set search_path = '' as $$
declare
  uid uuid := auth.uid();
  used integer;
begin
  if uid is null then
    return false;
  end if;
  insert into public.ai_usage (user_id, day, count) values (uid, current_date, 1)
  on conflict (user_id, day) do update set count = public.ai_usage.count + 1
  returning count into used;
  return used <= daily_max;
end;
$$;

-- LGPD: a pessoa pode apagar a própria conta e todos os dados (cascata).
create function public.delete_my_account() returns void
language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is null then
    raise exception 'not authenticated';
  end if;
  delete from auth.users where id = auth.uid();
end;
$$;

revoke all on function public.use_ai_quota(integer) from public, anon;
revoke all on function public.delete_my_account() from public, anon;
revoke all on function public.handle_new_user() from public, anon, authenticated;
grant execute on function public.use_ai_quota(integer) to authenticated;
grant execute on function public.delete_my_account() to authenticated;
