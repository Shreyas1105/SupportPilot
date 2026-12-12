# SupportPilot: how to test every feature

Tick each box as you go. Takes about 60-75 minutes for everything. Parts A-C need no keys; parts D-F need Groq / Jira / Gmail.
"Expected" says what you should see. If something differs, note the ticket ID and the exact message, and send it over.

## Setup (once)
- Backend running (`uvicorn app.main:app --reload --port 8000`), frontend running (`npm run dev`), browser at http://localhost:5173.
- Use 3 browser profiles (or one normal window + two incognito windows) so three people can be signed in at once:
  - **Emma** (employee), **Eve** (support engineer), **Ann** (admin).

## A. Automatic checks (5 minutes, no browser)
In `backend` with the venv active:
```
python -m pytest -q          # expect: 127 passed, 1 skipped
python -m scripts.evaluate   # prints search accuracy (top-1 / top-3, off-topic false accepts)
python -m ml.train_category  # prints model accuracy, writes ml/models/category_report.json
```
- [ ] pytest passes (a few extra tests run if your environment has fastapi installed)
- [ ] evaluate runs and shows hit@1 about 0.85-0.9 on the TF-IDF fallback, higher with ChromaDB after `python -m scripts.build_index`
- [ ] train_category reports about 0.89 on unseen problem types and 0.95+ on the challenge set

## B. Accounts, roles and approvals
1. [ ] **Sign up as Emma** (role Employee). Expected: lands on "My tickets"; sidebar shows only My tickets / New ticket.
2. [ ] **Weak password** (e.g. `abc`): rejected with a clear message. Wrong password on sign-in: "Incorrect email or password", no hint which one.
3. [ ] **Duplicate email**: signing up twice with Emma's address is refused.
4. [ ] **Sign up as Eve** choosing Support Engineer. Expected: account works as an Employee, a yellow "waiting for approval" banner shows.
5. [ ] **Make Ann admin**: sign up as Ann, then in the terminal `python -m scripts.make_admin ann@your.email`, refresh. Expected: sidebar now shows Dashboard, Tickets, AI Agent, Integrations, Analytics, Approvals, Settings.
6. [ ] **Approvals**: as Ann open Approvals. Eve's request is listed with a badge count. Reject it, then re-request (sign up again with Eve2) and **Approve**. Expected: approved user gets the engineer role after refresh; rejected one stays Employee.
7. [ ] **Role walls**: as Emma open `/analytics`, `/integrations`, `/settings`: "You don't have access". As Eve open `/settings` and `/approvals`: blocked.
8. [ ] **Sign out / token**: sign out returns to Sign in. Pasting a ticket URL while signed out sends you to Sign in, then back to the ticket.

## C. Ticket lifecycle without any external service
**C1. Verified answer (knowledge base match)**
1. [ ] Emma > New ticket. Subject `Account locked`, description `My account is locked after too many password attempts.` Watch the live panel: Diagnosis, Retrieval, Resolution, Escalation agents tick through.
2. Expected: status **AI Resolved**, steps with a source line, "Verified answer from the knowledge base", and a green confidence. SLA badge "First response: Met".
3. [ ] **Need help**: below the steps click the 4th star, **I still need help**, type a note, **Send to a support engineer**. Expected: status Escalated (or In Progress), "Reopened 1x" badge, "Handled by Eve" if Eve is approved, your note in the conversation, the timeline says "Requester said they still need help (4/5)".
4. [ ] As Eve: the bell shows a red number. Click it > "Needs help again". It opens the ticket, assigned to Eve.
5. [ ] As Eve choose **Ask for information**, send "Which workstation are you on?". Expected: status **Awaiting Requester**; Emma's bell shows "We need more information".
6. [ ] As Eve choose **Internal note**, write `SECRET-NOTE`. Expected: Eve sees it highlighted; **Emma never sees it** (refresh her page, check the timeline too).
7. [ ] As Emma reply. Expected: status back to **In Progress**; Eve's bell notifies.
8. [ ] As Eve click **Mark resolved**. Emma's page now asks "Support says this is resolved. Is it?". Click 5 stars + **It's fixed**. Expected: status **Closed**, timeline "Requester confirmed the fix (5/5)", no reply box, a **Reopen this ticket** card.
9. [ ] Emma reopens with a reason. Expected: "Reopened 2x", back in the queue.

**C2. Restricted tickets (no generated answer)**
- [ ] `Phishing email received` / `I clicked a link in a fake invoice email, what should I do?`: Expected: **Escalated**, banner "A person will handle this", **no numbered steps**. Related articles may be listed under Knowledge used.
- [ ] `Access to finance folder` / `Please give me access to the finance shared folder for my new project.`: same, banner "A person will handle this".
- [ ] Critical: `Whole company cannot log in` / `Production outage: all employees across the entire company are unable to log in, revenue is stopped.` with Business impact = Critical: severity Critical, escalated, no generated steps.

**C3. No match, low risk**
- [ ] `Desk lamp flickers` / `The decorative lamp on my desk flickers whenever the air conditioning switches on.`
  - Without a Groq key: Expected: Escalated, "A person will reply", no invented steps.
  - With a Groq key (part D): Expected: yellow **AI-suggested, unverified** banner and escalated. As Eve, **Approve steps** or **Reject**; Emma's page then shows "A support engineer checked these steps" or "rejected".

**C4. Staff screens (as Eve or Ann)**
- [ ] **Tickets** queue: tabs All / Assigned to me / Unassigned / SLA at risk / SLA breached. Search box, status/category/priority filters. Assignee and SLA columns appear for staff only.
- [ ] **Assignment**: Eve can "Assign to me" and "Unassign" her own. Eve cannot assign to others. **Ann** sees "Assign to someone..." with each person's open load, and can move a ticket.
- [ ] **Status buttons**: Start work, Mark resolved, Close. After Close, changing status is refused ("Use Reopen").
- [ ] **Dashboard**: totals, charts, recent escalations load; numbers match the Tickets list.
- [ ] **Analytics**: automation rate, latency, plus **Outcomes confirmed by people** (fix confirmed, average rating, reopen rate, SLA compliance, open tickets per person, answer types). After C1 these are no longer zero.
- [ ] **AI Agent** page: "Try the resolution engine" with any problem text shows steps and which provider answered; recent runs list fills.
- [ ] **Employee isolation**: sign in as a second employee. They must **not** see Emma's tickets (open Emma's ticket URL: "not found").

**C5. SLA and auto-close (fast way)**
- [ ] As Ann or Eve, call the sweep once: in Swagger (`http://localhost:8000/docs`) > Authorize > `POST /api/v1/tracking/sweep`. Expected: JSON with warned / breached / auto_closed counts.
- [ ] To see an SLA breach quickly, temporarily set `SWEEP_SECONDS=10` and `AUTO_CLOSE_HOURS=0`... or in the DB set a ticket's `response_due_at` to a past time, then run the sweep: the owner and all admins get a "SLA breached" bell notification and the ticket shows a red Breached badge. Running it again does not notify twice.
- [ ] Auto-close: set `AUTO_CLOSE_HOURS=1`, resolve a ticket without confirming, set its `resolved_at` to 2 hours ago, run the sweep. Expected: status Closed, requester notified.

### C2. Milestone 5 features
- [ ] **Voice:** in Chrome, New ticket > Speak the problem > allow the microphone > say a problem > Stop. Text appears, subject fills in, nothing is submitted until you press Submit. The ticket shows a "Spoken" badge. Open the page in Firefox: you see "Voice input is not available".
- [ ] **Escalation:** as staff, in the DB set a new ticket's `response_due_at` to a past time and `first_response_at` empty, then run the sweep (`POST /api/v1/tracking/sweep`). The ticket moves to another engineer ("Escalation level 1 of 2"). Set `response_due_at` further back (more than twice the response window) and sweep again: it goes to an admin (level 2) and admins get a bell + email. Reply as staff first and nothing escalates.
- [ ] **Report:** as admin open Reports. Numbers should match Analytics. "Email to admins now" without SMTP says "not sent". With SMTP, every admin gets a plain-text email. Employees cannot open /reports.

- [ ] **Progress tracker:** open a ticket as the employee in one window and as staff in another. Staff sets the status to In Progress, then Resolved, then Closed. Within about 10 seconds the employee's bar moves on by itself and the percentage rises to 100%. Security tickets show the Escalated step; simple knowledge-base tickets do not. Check the bar on a phone-width window too.

## D. Real AI model (Groq)
In `.env`: `LLM_PROVIDER=groq`, `GROQ_API_KEY=...`, restart.
- [ ] Integrations > Language model tile shows the Groq model (not "Offline engine").
- [ ] Repeat C1 step 1: the footer under the steps says generated by groq.
- [ ] Repeat C3: the unverified banner appears.
- [ ] Re-run C2 (phishing): still **no steps**, which proves the guardrail holds with a live model.

## E. Jira (needs the 4 Jira values)
- [ ] Integrations > **Check connections** (admin): Jira line says connected.
- [ ] Create a ticket: Jira tile counts one issue; the issue appears in your Jira project with priority and the ticket ID. Ticket page shows `SUP-n` for staff only (Emma must not see Jira).
- [ ] Status sync: as Eve click Start work, then Mark resolved. In Jira the issue moves to In Progress then Done and gets comments.
- [ ] Comments: Eve's public reply and internal note both appear in Jira as comments (labelled).
- [ ] Failure handling: put a wrong token, create a ticket. Expected: ticket still saved, "Jira sync failed" in the staff timeline. Fix the token, click **Retry failed**: the missing issue is created.

## F. Email in and out (Gmail App Password)
- [ ] **Check connections**: email and inbox lines OK.
- [ ] **Outgoing**: Create a ticket as an employee whose address you can open. You get "ticket received" and, if resolved or escalated, the matching email; the ticket's **Emails sent** card lists them as sent. Staff replies, "please confirm", reopen, SLA breach and auto-close also email.
- [ ] **Incoming new ticket**: from another mailbox send an email to the support address. Click **Check inbox now**. Expected: "1 new ticket"; the ticket appears with source email and gets the usual answer.
- [ ] **Reply threading**: reply to a ticket email keeping the `[TKT-...]` subject. Expected: added to the same ticket as a comment "by email". A reply to an AI-resolved or Resolved ticket reopens it (counts as Need help).
- [ ] **No duplicates**: click **Check inbox now** twice. The second time reads 0 new.
- [ ] **Skips**: send an auto-reply ("Out of office") or mail from the support address itself. It is listed as skipped, not turned into a ticket.
- [ ] **Failure handling**: wrong App Password: tile shows Error with the reason; mail waits. Fix and click **Check inbox now**.

## G. Database and deployment
- [ ] SQLite: delete `backend/data/supportpilot.db`, restart: everything recreates and sign-up works.
- [ ] Supabase: `python -m scripts.migrate_supabase --status` shows 001-005 applied. Integrations > Database tile says Supabase. Create a ticket, then check **Table Editor > tickets** shows it. Restart the backend and the data is still there.
- [ ] Render (if deployed): open `/api/v1/health` on the Render URL: status ok. Sign up and create a ticket on the live site. First request after idle may take ~30-60 seconds (free tier).
- [ ] Health endpoint: `http://localhost:8000/api/v1/health` shows database, retrieval mode, LLM provider, and whether Jira / email / inbox are configured.

## H. Quick security checks
- [ ] A signed-out request to `http://localhost:8000/api/v1/tickets` returns 401.
- [ ] Emma cannot call staff endpoints (try `POST /api/v1/tracking/sweep` with her token in Swagger): 403.
- [ ] Emma cannot read another employee's ticket by ID (404).
- [ ] Self-service role escalation: sign up choosing Admin. Expected: Employee until an admin approves.
- [ ] 6 wrong sign-in attempts in a row: the account is temporarily locked.
- [ ] Open Emma's ticket as Emma and look at the Network tab: the response has no `activity`, Jira data or internal notes.

## What was and was not verified before you got it
Verified here: 127 backend tests; Chromium run of all Milestone 4 screens against the real backend code (33 checks) and the earlier screens (48 checks). **Not verified here:** real Jira, Gmail SMTP/IMAP, Supabase, Groq/Claude, ChromaDB, and real Tailwind styling. Sections D-G above are where those get proven on your machine.


## Milestone 6 checks
- [ ] Attach a PNG on New ticket: thumbnail shows. A renamed .exe or an SVG is refused. Another employee cannot open the file (404).
- [ ] Type a ticket similar to your own open one: a warning with a link appears. Another employee's matching ticket shows only a count.
- [ ] As an engineer press Draft reply: box fills, labelled draft, nothing sent until you press Send. On a Security ticket you only get a holding message.
- [ ] Solved ticket > Draft article > Submit. As admin publish it. An engineer has no Publish button.
- [ ] Declare an incident, add a suggested ticket, post an update: the requester sees the banner and a notification. Resolve: linked open tickets become Resolved.
- [ ] Audit log: admin sees it and can export CSV; engineer and employee are refused. No passwords or links appear.
- [ ] Forgot password with email off says it cannot send email. Admin > Users > reset link works once; the old session is signed out; the old password stops working.
- [ ] Verification link works once; a bad link gives a clear message.
