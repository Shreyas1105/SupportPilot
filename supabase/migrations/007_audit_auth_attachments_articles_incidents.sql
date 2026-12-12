-- Milestone 6: audit log, password reset + email verification, screenshots, article drafts, major incidents.
-- Safe to run twice. Existing accounts are marked as verified so nobody is locked out.

alter table users add column if not exists email_verified boolean not null default true;
alter table users add column if not exists pw_changed_at bigint;
alter table tickets add column if not exists incident_id text;

create table if not exists audit_log (
  audit_id text primary key, at timestamptz not null default now(),
  actor_id text, actor_name text, actor_role text, action text not null,
  target_type text, target_id text, details jsonb, ip text
);
create index if not exists idx_audit_at on audit_log(at desc);

create table if not exists auth_tokens (
  token_hash text primary key, user_id text not null, kind text not null,
  expires_at timestamptz not null, used_at timestamptz, created_at timestamptz not null default now()
);

create table if not exists ticket_attachments (
  attachment_id text primary key, ticket_id text not null, user_id text, uploader_name text,
  filename text, content_type text, size integer, created_at timestamptz not null default now(), removed_at timestamptz
);
create index if not exists idx_attach_ticket on ticket_attachments(ticket_id);
create table if not exists attachment_blobs (attachment_id text primary key, data_b64 text);

create table if not exists kb_articles (
  article_id text primary key, title text, content text, category text, source_ticket_id text,
  status text, drafted_by text, drafted_name text, reviewed_by text, review_note text,
  created_at timestamptz not null default now(), reviewed_at timestamptz
);

create table if not exists incidents (
  incident_id text primary key, title text, description text, severity text, status text default 'open',
  created_by text, created_by_name text, created_at timestamptz not null default now(),
  resolved_at timestamptz, last_update text, last_update_at timestamptz
);
create table if not exists incident_updates (
  update_id text primary key, incident_id text, author_name text, body text,
  created_at timestamptz not null default now()
);

-- The API uses the service-role key, which bypasses row-level security. Turning RLS on with no policies keeps these tables closed to everyone else.
alter table audit_log enable row level security;
alter table auth_tokens enable row level security;
alter table ticket_attachments enable row level security;
alter table attachment_blobs enable row level security;
alter table kb_articles enable row level security;
alter table incidents enable row level security;
alter table incident_updates enable row level security;
notify pgrst, 'reload schema';
