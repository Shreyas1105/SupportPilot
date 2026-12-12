-- Inbound email-to-ticket de-duplication (Milestone 3). Safe to run twice.
create table if not exists inbound_emails (
  message_id text primary key,
  ticket_id text, sender text, subject text, outcome text,
  received_at timestamptz not null default now()
);
alter table inbound_emails enable row level security;
notify pgrst, 'reload schema';
