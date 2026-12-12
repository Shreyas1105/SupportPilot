-- Milestone 4: ticket tracking, comments, feedback, in-app notifications, tiered answers. Safe to run twice.
alter table tickets add column if not exists assigned_to text;
alter table tickets add column if not exists assigned_name text;
alter table tickets add column if not exists assigned_at timestamptz;
alter table tickets add column if not exists first_response_at timestamptz;
alter table tickets add column if not exists response_due_at timestamptz;
alter table tickets add column if not exists resolution_due_at timestamptz;
alter table tickets add column if not exists answer_tier text;
alter table tickets add column if not exists reopen_count integer not null default 0;
alter table tickets add column if not exists closed_at timestamptz;
alter table tickets add column if not exists feedback_outcome text;
alter table tickets add column if not exists rating integer check (rating between 1 and 5);
alter table tickets add column if not exists sla_warned integer not null default 0;
alter table tickets add column if not exists sla_breach_notified integer not null default 0;

alter table ticket_responses add column if not exists answer_tier text;
alter table ticket_responses add column if not exists review_status text;
alter table ticket_responses add column if not exists reviewed_by text;
alter table ticket_responses add column if not exists reviewed_at timestamptz;

create table if not exists ticket_comments (
  comment_id text primary key,
  ticket_id text not null references tickets(ticket_id) on delete cascade,
  author_id text, author_name text, author_role text,
  body text not null, is_internal boolean not null default false, via text,
  created_at timestamptz not null default now()
);
create table if not exists ticket_feedback (
  feedback_id text primary key,
  ticket_id text not null references tickets(ticket_id) on delete cascade,
  user_id text, outcome text not null check (outcome in ('fixed','need_help')),
  rating integer check (rating between 1 and 5), comment text,
  created_at timestamptz not null default now()
);
create table if not exists user_notifications (
  notif_id text primary key,
  user_id text not null references users(user_id) on delete cascade,
  ticket_id text, kind text, title text, body text,
  is_read boolean not null default false,
  created_at timestamptz not null default now()
);
create index if not exists idx_comments_ticket on ticket_comments(ticket_id, created_at);
create index if not exists idx_unotif_user on user_notifications(user_id, is_read);
create index if not exists idx_tickets_assigned on tickets(assigned_to);
alter table ticket_comments enable row level security;
alter table ticket_feedback enable row level security;
alter table user_notifications enable row level security;
notify pgrst, 'reload schema';
