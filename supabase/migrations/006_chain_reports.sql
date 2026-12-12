-- Escalation chain + weekly executive summary history. Safe to run twice.
alter table tickets add column if not exists escalation_level integer not null default 0;

create table if not exists report_runs (
  run_id text primary key,
  period_start timestamptz, period_end timestamptz, days integer,
  recipients jsonb, status text, summary jsonb,
  created_at timestamptz not null default now()
);
alter table report_runs enable row level security;
notify pgrst, 'reload schema';
