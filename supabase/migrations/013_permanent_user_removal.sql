-- The application passes the authenticated administrator ID on the server.
-- Keep this RPC separate so an old client cannot silently switch deletion modes.
create or replace function public.sp_permanently_remove_user(p_actor text, p_user text, p_email text)
returns text language plpgsql security invoker set search_path = public as $fn$
declare
  actor public.users%rowtype;
  target public.users%rowtype;
  has_assets boolean;
begin
  lock table public.users in share row exclusive mode;
  select * into actor from public.users where user_id=p_actor and deleted_at is null;
  if not found or actor.role <> 'admin' then return 'forbidden'; end if;
  if p_actor=p_user then return 'self'; end if;
  select * into target from public.users where user_id=p_user and deleted_at is null for update;
  if not found then return 'missing'; end if;
  if p_user in ('USR-DEMO-ADMIN','USR-DEMO-ENGINEER','USR-DEMO-EMPLOYEE') then return 'demo'; end if;
  if lower(target.email) is distinct from lower(p_email) then return 'confirmation'; end if;
  if exists(select 1 from public.tickets where assigned_to=p_user and status not in ('Resolved','AI Resolved','Closed'))
    then return 'assigned_tickets'; end if;
  if to_regclass('public.assets') is not null then
    select exists(select 1 from public.assets where assigned_to=p_user) into has_assets;
    if has_assets then return 'assigned_assets'; end if;
  end if;

  update public.tickets set user_id=null where user_id=p_user;
  update public.tickets set assigned_to=null,assigned_name=null,assigned_at=null where assigned_to=p_user;
  update public.notifications set status='cancelled: recipient account deleted'
    where recipient=target.email and (status='queued' or status like 'failed%');
  delete from public.auth_tokens where user_id=p_user;
  delete from public.role_requests where user_id=p_user;
  delete from public.user_notifications where user_id=p_user;
  -- These additional modules are present on some installations.
  if to_regclass('public.ticket_watchers') is not null then
    delete from public.ticket_watchers where user_id=p_user;
  end if;
  if to_regclass('public.ticket_relations') is not null then
    update public.ticket_relations set created_by=null where created_by=p_user;
  end if;
  if to_regclass('public.ai_records') is not null then
    update public.ai_records set owner_id=null where owner_id=p_user;
  end if;
  if to_regclass('public.enterprise_records') is not null then
    update public.enterprise_records set owner_id=null where owner_id=p_user;
  end if;
  if to_regclass('public.ai_conversations') is not null then
    delete from public.ai_conversations where owner_id=p_user;
  end if;
  delete from public.users where user_id=p_user;
  if not found then raise exception 'Account deletion did not complete'; end if;
  insert into public.audit_log(audit_id,at,actor_id,actor_name,actor_role,action,target_type,target_id,details)
    values('AUD-'||gen_random_uuid(),now(),p_actor,actor.name,actor.role,'user_deleted','user',p_user,
           '{"permanent":true,"ticket_history_retained":true}'::jsonb);
  return 'deleted';
end $fn$;
revoke execute on function public.sp_permanently_remove_user(text,text,text) from public,anon,authenticated;
grant execute on function public.sp_permanently_remove_user(text,text,text) to service_role;
