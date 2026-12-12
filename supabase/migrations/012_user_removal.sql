-- Fresh installations. Preserve the lifecycle function on existing installations.
alter table public.users add column if not exists deleted_at timestamptz;
do $install$
begin
  if to_regprocedure('public.sp_delete_user(text,text,text)') is null then
    create function public.sp_delete_user(p_actor text, p_user text, p_email text)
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
      select * into target from public.users where user_id=p_user and deleted_at is null;
      if not found then return 'missing'; end if;
      if p_user in ('USR-DEMO-ADMIN','USR-DEMO-ENGINEER','USR-DEMO-EMPLOYEE') then return 'demo'; end if;
      if lower(target.email) is distinct from lower(p_email) then return 'confirmation'; end if;
      if exists(select 1 from public.tickets where assigned_to=p_user and status not in ('Resolved','AI Resolved','Closed'))
        then return 'assigned_tickets'; end if;
      if to_regclass('public.assets') is not null then
        select exists(select 1 from public.assets where assigned_to=p_user) into has_assets;
        if has_assets then return 'assigned_assets'; end if;
      end if;
      update public.users set deleted_at=now(),password_hash=null,email_verified=false where user_id=p_user;
      update public.auth_tokens set used_at=now() where user_id=p_user and used_at is null;
      update public.role_requests set status='rejected',reviewed_at=now(),reviewed_by=actor.email
        where user_id=p_user and status='pending';
      update public.notifications set status='cancelled: recipient account deleted'
        where recipient=target.email and (status='queued' or status like 'failed%');
      insert into public.audit_log(audit_id,at,actor_id,actor_name,actor_role,action,target_type,target_id,details)
        values('AUD-'||gen_random_uuid(),now(),p_actor,actor.name,actor.role,'user_deleted','user',p_user,
               '{"ticket_history_retained":true}'::jsonb);
      return 'deleted';
    end $fn$;
  end if;
  revoke execute on function public.sp_delete_user(text,text,text) from public,anon,authenticated;
  grant execute on function public.sp_delete_user(text,text,text) to service_role;
end $install$;
