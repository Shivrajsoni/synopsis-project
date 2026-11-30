create table public.conversations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  title text not null check (char_length(title) between 1 and 120),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.conversation_turns (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.conversations(id) on delete cascade,
  user_message text not null check (char_length(user_message) between 1 and 6000),
  assistant_message text not null check (char_length(assistant_message) between 1 and 60000),
  citations jsonb not null default '[]'::jsonb check (jsonb_typeof(citations) = 'array'),
  model text not null,
  outcome text not null check (outcome in ('complete', 'truncated', 'fallback')),
  latency_ms integer not null check (latency_ms >= 0),
  feedback smallint check (feedback in (-1, 1)),
  created_at timestamptz not null default now()
);

create index conversations_user_activity_idx on public.conversations (user_id, updated_at desc, id);
create index conversation_turns_history_idx on public.conversation_turns (conversation_id, created_at desc, id desc);

alter table public.conversations enable row level security;
alter table public.conversation_turns enable row level security;

revoke all on public.conversations, public.conversation_turns from public, anon, authenticated;
grant select, delete on public.conversations to authenticated;
grant insert (title), update (updated_at) on public.conversations to authenticated;
grant select on public.conversation_turns to authenticated;
grant insert (conversation_id, user_message, assistant_message, citations, model, outcome, latency_ms)
  on public.conversation_turns to authenticated;
grant update (feedback) on public.conversation_turns to authenticated;

create policy conversations_select on public.conversations for select to authenticated
using (user_id = (select auth.uid()));
create policy conversations_insert on public.conversations for insert to authenticated
with check (user_id = (select auth.uid()));
create policy conversations_update on public.conversations for update to authenticated
using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
create policy conversations_delete on public.conversations for delete to authenticated
using (user_id = (select auth.uid()));

create policy turns_select on public.conversation_turns for select to authenticated
using (exists (select 1 from public.conversations c where c.id = conversation_id and c.user_id = (select auth.uid())));
create policy turns_insert on public.conversation_turns for insert to authenticated
with check (exists (select 1 from public.conversations c where c.id = conversation_id and c.user_id = (select auth.uid())));
create policy turns_feedback on public.conversation_turns for update to authenticated
using (exists (select 1 from public.conversations c where c.id = conversation_id and c.user_id = (select auth.uid())))
with check (exists (select 1 from public.conversations c where c.id = conversation_id and c.user_id = (select auth.uid())));

create function public.touch_conversation_after_turn()
returns trigger language plpgsql security invoker set search_path = ''
as $$
begin
  update public.conversations set updated_at = now() where id = new.conversation_id;
  return new;
end;
$$;
revoke execute on function public.touch_conversation_after_turn() from public, anon, authenticated;

create trigger conversation_turns_touch_parent
after insert on public.conversation_turns
for each row execute function public.touch_conversation_after_turn();
