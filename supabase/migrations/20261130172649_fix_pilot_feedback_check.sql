alter table public.conversation_turns
  drop constraint conversation_turns_check,
  add constraint conversation_turns_feedback_reason_check check (
    feedback_reason is null or
    (feedback_reason in ('evidence', 'answer', 'interface') and feedback is not distinct from -1)
  );
