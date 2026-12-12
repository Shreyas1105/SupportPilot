-- Scoped to the legacy seeder's source marker. Keep accounts that have signed up
-- or submitted real tickets, and preserve published articles and audit history.
create temporary table sp_demo_tickets as
select ticket_id, user_id from tickets where source = 'demo';

delete from attachment_blobs where attachment_id in
  (select attachment_id from ticket_attachments where ticket_id in (select ticket_id from sp_demo_tickets));
delete from ticket_attachments where ticket_id in (select ticket_id from sp_demo_tickets);
delete from ticket_comments where ticket_id in (select ticket_id from sp_demo_tickets);
delete from ticket_feedback where ticket_id in (select ticket_id from sp_demo_tickets);
delete from user_notifications where ticket_id in (select ticket_id from sp_demo_tickets);
delete from notifications where ticket_id in (select ticket_id from sp_demo_tickets);
delete from escalations where ticket_id in (select ticket_id from sp_demo_tickets);
delete from ticket_responses where ticket_id in (select ticket_id from sp_demo_tickets);
delete from agent_runs where ticket_id in (select ticket_id from sp_demo_tickets);
delete from activity_logs where ticket_id in (select ticket_id from sp_demo_tickets);
delete from jira_tickets where ticket_id in (select ticket_id from sp_demo_tickets);
delete from inbound_emails where ticket_id in (select ticket_id from sp_demo_tickets);
update kb_articles set source_ticket_id = null where source_ticket_id in (select ticket_id from sp_demo_tickets);
delete from tickets where ticket_id in (select ticket_id from sp_demo_tickets);

delete from users where user_id in (select user_id from sp_demo_tickets)
  and password_hash is null and role = 'employee'
  and email in ('asha.rao@acme.com','dev.patel@acme.com','meera.nair@acme.com','karan.shah@acme.com','isha.iyer@acme.com')
  and not exists (select 1 from tickets where tickets.user_id = users.user_id)
  and not exists (select 1 from role_requests where role_requests.user_id = users.user_id);
drop table sp_demo_tickets;
