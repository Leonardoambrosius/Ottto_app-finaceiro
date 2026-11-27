\set ON_ERROR_STOP on
insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-00000000000a', 'ana@exemplo.com'),
  ('00000000-0000-0000-0000-00000000000b', 'bia@exemplo.com');

do $$ begin
  assert (select count(*) from public.profiles) = 2, 'perfil criado no cadastro';
end $$;

set role authenticated;
set request.jwt.claim.sub = '00000000-0000-0000-0000-00000000000a';
insert into public.transactions (kind, amount_cents, category) values ('gasto', 4500, 'Mercado e comida');
update public.profiles set name = 'Ana', monthly_limit_cents = 300000, onboarded = true;

set request.jwt.claim.sub = '00000000-0000-0000-0000-00000000000b';
do $$ begin
  assert (select count(*) from public.transactions) = 0, 'Bia não vê os gastos da Ana';
  assert (select count(*) from public.profiles) = 1, 'Bia só vê o próprio perfil';
end $$;
update public.profiles set name = 'hacker' where id = '00000000-0000-0000-0000-00000000000a';
delete from public.transactions;

do $$ begin
  begin
    insert into public.transactions (user_id, kind, amount_cents, category)
      values ('00000000-0000-0000-0000-00000000000a', 'gasto', 100, 'Outros');
    assert false, 'Bia não pode criar lançamento na conta da Ana';
  exception when insufficient_privilege then null;
  end;
  begin
    insert into public.ai_usage (user_id, count) values ('00000000-0000-0000-0000-00000000000b', -999);
    assert false, 'ninguém escreve no contador direto';
  exception when insufficient_privilege then null;
  end;
end $$;

do $$ begin
  assert public.use_ai_quota(2), '1ª chamada ok';
  assert public.use_ai_quota(2), '2ª chamada ok';
  assert not public.use_ai_quota(2), '3ª chamada barrada';
end $$;

select public.delete_my_account();
reset role;

do $$ begin
  assert (select name from public.profiles where id = '00000000-0000-0000-0000-00000000000a') = 'Ana', 'perfil da Ana intacto';
  assert (select count(*) from public.transactions) = 1, 'gasto da Ana intacto';
  assert not exists (select 1 from auth.users where id = '00000000-0000-0000-0000-00000000000b'), 'conta da Bia apagada';
  assert not exists (select 1 from public.profiles where id = '00000000-0000-0000-0000-00000000000b'), 'perfil da Bia apagado';
  assert not exists (select 1 from public.ai_usage where user_id = '00000000-0000-0000-0000-00000000000b'), 'uso da Bia apagado';
end $$;

select 'RLS OK' as resultado;
