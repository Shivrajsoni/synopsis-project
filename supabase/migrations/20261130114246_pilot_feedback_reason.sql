alter table public.conversation_turns add column feedback_reason text
  check (feedback_reason in ('evidence', 'answer', 'interface') and feedback = -1);
grant update (feedback_reason) on public.conversation_turns to authenticated;
