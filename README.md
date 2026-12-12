# SupportPilot

AI-powered IT support: a ticket comes in, SupportPilot classifies it, scores priority and severity, retrieves the right knowledge-base articles, writes a cited step-by-step fix, and either replies to the user or escalates to the right human team. Jira and email are updated along the way.

**Stack:** React 18 · Tailwind CSS · Framer Motion · FastAPI (Python) · Supabase (Postgres) · ChromaDB · Cloudflare Workers AI.
**Look:** dark slate sidebar, white cards, orange primary actions, a warm panel for everything the AI does. Ticket status colours (Critical red, High orange, Medium yellow, Low blue, Resolved green) are separate from the brand colours.
**Scope built:** Milestone 1 (classification, priority, severity, ingestion API), Milestone 2 (knowledge base, semantic search, RAG, troubleshooting responses) and Milestone 3 (four-agent workflow, Jira, email). The dashboard and escalation views from Milestone 4 are also in.

## Run locally on Windows

Install Python 3.11 and Node.js with npm, extract the ZIP, then open PowerShell in the extracted project folder. Start the API in the first terminal.

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

Open a second terminal in the extracted project folder.

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open [SupportPilot](http://localhost:5173), create an account, and choose **Support assistant**. The local setup uses the included models, knowledge articles, and a persistent SQLite database at `backend/data/supportpilot.db`. On macOS or Linux use `python3.11`, `.venv/bin/python`, and `npm` for the corresponding commands.

## Using the assistant

Ask “Show my tickets”, “Create a ticket”, or “How do I fix a VPN that keeps disconnecting?” To check a specific request, enter “Check” followed by its ticket ID. After checking or creating a ticket, type “Reply: I restarted the laptop and the issue persists.” Staff can also say “Set it to In Progress”. Review the proposed ticket, public reply, or status change and choose the action button to apply it.

The default provider is Cloudflare Workers AI with Llama 3.3 70B. Without credentials, the assistant uses local commands and knowledge search. See the [Vercel and Render setup guide](DEPLOY.md) for cloud configuration.

## Existing installations

A fresh installation starts with zero tickets. Opening an existing SQLite database runs a targeted cleanup of records marked `source=demo` and their attached ticket data. Supabase installations should apply all numbered files in `supabase/migrations` in order, including `008_remove_seeded_tickets.sql`. The cleanup also removes unused, passwordless requester accounts created by the old generator. It keeps real tickets, registered users, and shared articles.

The app runs with no keys at all. Jira and email are never faked: until you set them up, nothing is sent and nothing is recorded as sent. Add keys in `backend/.env` to switch pieces on:

| To use | Set |
|---|---|
| Cloud LLM answers | Set LLM_PROVIDER=cloudflare, CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN on the backend. |
| Supabase instead of SQLite | install the `supabase` Python package, apply the numbered migrations, and set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` |
| Jira Cloud | `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`, `JIRA_PROJECT_KEY` (and `JIRA_ISSUE_TYPE` if your project has no "Task") |
| Email out | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` (Gmail: use an App Password) |
| Email in (tickets from a mailbox) | `IMAP_HOST`, `IMAP_USER`, `IMAP_PASSWORD` (Gmail: turn IMAP on in Gmail settings) |

The Supabase service-role key stays on the server. The frontend only talks to the FastAPI backend.

## Accounts and roles

Open http://localhost:5173 and **create an account** (name, email, password, role). Then sign in with email and password.

| Role | Can do |
|---|---|
| Employee | Submit tickets, see only their own tickets and the AI's answer |
| Support engineer | Everything an employee can, plus all tickets, status changes, dashboard, AI Agent, Integrations, Analytics. Granted by an admin |
| Admin | Everything above, plus Settings and Approvals. The first one is created with `make_admin`; later ones by an existing admin |

- Tickets always use the signed-in account's name and email. Nobody can file as someone else.
- Passwords are hashed (PBKDF2-SHA256, salted). Sessions are signed tokens that expire after `TOKEN_TTL_HOURS` (12). Five failed sign-ins lock that email for 15 minutes.
- **Nobody can sign up as staff directly.** Everyone starts as an Employee. If someone picks Support engineer or Admin, the request is emailed to every admin and appears under **Approvals** in the sidebar. **Approve** grants the role immediately (on their next page load). **Reject** leaves them an employee. Each request is decided once, and both outcomes are emailed to the requester.
- **Create the first admin on the server**, because there is nobody to approve it yet: sign up on the website with the email you want to use, then run `python -m scripts.make_admin you@example.com` in `backend`. The website cannot do this, only someone with access to the server can.

## How a ticket flows

`POST /api/v1/tickets` →
1. validate input, create `TKT-YYYYMMDD-XXXXXX`, upsert the requester
2. **category** (TF-IDF + Logistic Regression, plus a rule that never lets a security report be missed)
3. **priority** (team's model) and **severity** (team's rule engine: business impact, affected users, service tier) with SLA
4. **Diagnosis Agent** → **Knowledge Retrieval Agent** → **Resolution Agent** (team's RAG pipeline + grounding guardrails) → **Escalation Agent**
5. Jira issue created/updated, emails sent, every step stored in `agent_runs` and `activity_logs`
6. Status becomes `AI Resolved` or `Escalated`

Escalation happens when the answer isn't backed by the knowledge base, confidence is below 0.50, severity is Critical, the category is Security, or an agent fails. A ticket is never left stuck.

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/auth/signup`, `/auth/login`, `GET /auth/me` | Create account (always as employee), sign in, current user |
| `GET /api/v1/admin/role-requests`, `POST .../{id}/approve`, `.../{id}/reject` | Admin only: decide staff-role requests |
| `POST /api/v1/tickets` | Submit and fully process a ticket (needs sign-in) |
| `POST /api/v1/tickets/analyze` | Live preview (nothing stored) |
| `GET /api/v1/tickets`, `/{id}`, `PATCH /{id}/status` | List, detail, update |
| `POST /api/v1/knowledge/search`, `GET /knowledge/articles` | Semantic search, article list |
| `POST /api/v1/rag/resolve` | RAG preview |
| `GET /api/v1/agents/runs`, `/integrations`, `/analytics/summary`, `/health` | Operations |

## Layout

```
backend/
  app/            FastAPI app: routers, agents, integrations, storage, pipeline
  rag_pipeline/   team (Person 3): RAG + guardrails      [edited: Claude provider, guardrail rule]
  severity_priority/  team: priority model + severity engine
  knowledge_base_preparation/, semantic_search/   team: KB prep, Chroma build/search
  ml/             category model training (Person 4 gap) + team's reference scripts and data
  data/knowledge_base_combined.csv   searchable support articles
frontend/         React app (Sign in, Sign up, Dashboard, Tickets, New ticket, Ticket detail, AI Agent, Integrations, Analytics, Settings)
supabase/migrations/   SQL for the 7 PDF tables + agent_runs + notifications
docs/             evaluation_results.json, TEST_PLAN.md
```

## Milestone 3: real integrations (no mock mode)

- **Jira:** every new ticket creates a real issue; status changes add a comment and move the issue through its workflow. If Jira is down the ticket is still saved, the failure is logged, and **Integrations > Retry failed** creates the missing issues.
- **Email out:** real SMTP. Failures are stored as `failed: <reason>` and can be retried.
- **Email in:** a poller reads the support mailbox every `INBOX_POLL_SECONDS`. A new email becomes a ticket (full AI pipeline). A reply that contains a ticket ID (for example `TKT-20261107-ABC123`) is added to that ticket; replying to an AI-resolved ticket escalates it. Each message is processed once (Message-ID table). Auto-replies, bulk mail, and the support mailbox's own mail are skipped. With `INBOX_REQUIRE_AUTH=true` (default) mail that fails SPF/DKIM is rejected.
- **Integrations page:** shows each connection, the last inbox poll and error, and has **Check connections** (admin), **Check inbox now** and **Retry failed**.

### Setting up Gmail (SMTP + IMAP)
1. Turn on 2-step verification for the Google account, then create an App Password (Google Account > Security > App passwords).
2. Gmail > Settings > Forwarding and POP/IMAP > enable IMAP.
3. In `.env`: `SMTP_HOST=smtp.gmail.com`, `SMTP_USER=<address>`, `SMTP_PASSWORD=<app password>`, `IMAP_HOST=imap.gmail.com`, `IMAP_USER=<address>`, `IMAP_PASSWORD=<app password>`.
4. Restart the API, open Integrations, click **Check connections**.

### Setting up Jira
1. Create an API token at https://id.atlassian.com/manage-profile/security/api-tokens.
2. `.env`: `JIRA_BASE_URL=https://<site>.atlassian.net`, `JIRA_EMAIL=<your Atlassian email>`, `JIRA_API_TOKEN=<token>`, `JIRA_PROJECT_KEY=<project key>`.
3. Click **Check connections**. If status changes fail with "available transitions", your workflow uses different status names; the error lists them.

### Bigger dataset and knowledge base
- Knowledge base: 90 articles (`data/knowledge_base_combined.csv`), rebuilt with `python -m scripts.build_kb` then `python -m scripts.build_index`.
- Ticket data: `python -m ml.generate_dataset` writes 5,759 generated, labelled tickets. To use real tickets, put labelled CSVs (columns `subject,description,category`) in `backend/ml/data/external/` and rerun `python -m ml.train_category`. Labelling rules are in `backend/ml/data/LABELING.md`.

## Milestone 4: ticket tracking, "Need help", and tiered answers

**Resolution feedback.** When SupportPilot (or an engineer) resolves a ticket, the requester sees *Did these steps fix it?*
- **It's fixed** (optional 1-5 rating) closes the ticket.
- **I still need help** (optional note) reopens it for a person: new escalation that includes the steps already tried, a fresh SLA clock, auto-assignment, and the engineer is notified. Replying to the "here is the fix" email does the same.
- No answer for `AUTO_CLOSE_HOURS` (72): it closes by itself. Closed tickets can be reopened for `REOPEN_WINDOW_DAYS` (7).

**Tracking.**
- *Assignment:* escalated tickets go to the least-loaded support engineer (`AUTO_ASSIGN`). Engineers can take a ticket; only admins assign to others or take one from a colleague.
- *Conversation:* replies between requester and engineer (portal or email), internal notes that only staff see, and **Ask for information** which sets the status to *Awaiting Requester*.
- *Timeline:* one chronological history of everything that happened. Employees see a filtered version (no agent internals, no Jira errors, no internal notes).
- *Notifications:* in-app bell plus email (when SMTP is set) for assignment, replies, "please confirm", reopen, SLA warning/breach, auto-close.
- *SLA:* first-response and resolution deadlines come from severity. The badge shows On track / At risk (75% used) / Breached / Met. A background sweep warns once at risk and once on breach (the owner, and all admins for a breach). Reopening restarts both clocks.
- *Queue:* tabs for All, Assigned to me, Unassigned, SLA at risk, SLA breached.
- *Analytics:* fix-confirmation rate, how often verified answers actually worked, average rating, reopen rate, SLA compliance, open tickets per person.

**Tiered answers.**
| Tier | When | What the requester sees |
|---|---|---|
| Verified | A knowledge-base article matched | Cited steps, "Verified answer" |
| AI-suggested, unverified | No match, low-risk issue, a cloud model is configured | Clearly labelled steps; ticket still goes to a person; staff can Approve or Reject |
| Restricted | Security, Critical severity, or a request to change someone's access | **No generated answer.** A person handles it; related KB articles are listed |
| None | No match and no cloud model (or it declined / suggested something risky) | "A person will reply" |

Unverified suggestions are filtered: anything mentioning passwords, registry edits, command lines, disabling security software, deleting data or downloads is discarded. The offline engine never invents an answer.

Defaults I chose where the design was open (all can be changed in `.env`): no automatic AI retry before a person; 72-hour auto-close; ratings optional; the ticket page refreshes every 15 seconds and the bell every 20 seconds instead of live push.

## Milestone 5: escalation chain, executive summary, voice tickets
- **Escalation chain.** If nobody replies by the first-response deadline, the ticket moves to the least-loaded *other* support engineer (level 1). If there is still no reply one more window later, it goes to an admin, and all admins get a bell and email alert (level 2). It stops as soon as staff reply. Staff see "Escalation level n of 2"; the timeline shows each hop. Demo tickets are skipped. Turn off with `ESCALATION_CHAIN=false`.
- **Executive summary (admin > Reports).** A one-page report for the last 7/14/30 days: volume vs the period before, category trends, targets met, wins and risks. It is built only from ticket data (no AI-written text, so nothing is invented). Print or save as PDF from the page, or **Email to admins now**. For an automatic weekly email set `REPORT_ENABLED=true` (needs SMTP). Without SMTP nothing is sent and the history says "not sent".
- **Voice tickets.** On New ticket, press **Speak the problem**, pick a language, talk, and press Stop. The words appear in the Details box; check and edit them, then submit. It never submits by itself, and the ticket is marked "Spoken". It uses the browser's built-in speech recognition: **Chrome or Edge only**, and the browser may send the audio to Google or Microsoft. Other browsers show a plain message and the typed form still works.
- Supabase: run `supabase/migrations/006_chain_reports.sql` first.
- **Live progress tracker.** The ticket page shows a step bar: Ticket created > Under review > (Escalated) > In progress > Resolved > Closed, with a percentage, time stamps, who is working on it, and a plain sentence such as "Your ticket is with the support team." The Escalated step only appears for tickets that were handed to a team or went up the escalation chain. It is worked out on the server from the ticket's status and activity log (`tracking.progress`), and the page re-checks every 8 seconds while open ("Live" dot), so it moves without a refresh. This is polling, not push.


## Milestone 6: drafts, articles, screenshots, duplicates, incidents, audit log, password reset
- Supabase: run `python -m scripts.migrate_supabase --only 007` first (file `supabase/migrations/007_audit_auth_attachments_articles_incidents.sql`). SQLite upgrades itself.
- **AI drafted replies.** On a ticket, staff press **Draft reply**. The box fills with a draft that quotes the ticket, labelled as a draft. Nothing is sent until the engineer edits and presses Send. Security, Critical and access tickets get only a holding message. If the AI is off or refuses, a plain template is used.
- **Solved ticket to article.** On a solved ticket, staff press **Draft article**. Personal details are removed (and the draft is refused if some remain). Staff submit it; an admin publishes or rejects it on **Articles**. Published articles are used when answering later tickets.
- **Screenshots.** Employees can attach up to 5 images (PNG, JPG, GIF, WebP, up to 2 MB each) when creating a ticket or later. Only the owner and staff can open them. The file type is checked from its content, not its name. No SVG or HTML.
- **Duplicate warning.** While typing a new ticket, the person is told about their own similar open tickets (with a link), and only a count of other people's.
- **Major incident mode.** Staff declare an incident, link tickets (the page suggests similar open ones), post updates, and resolve. Each affected person is told once per update, in the app and by email if email is set up. Resolving moves open linked tickets to Resolved. Employees see a banner on their ticket.
- **Audit log (admin only).** Who did what and when, with search, filter and CSV export. It is append-only and never stores passwords, links or message text.
- **Password reset and email verification.** Forgot password sends a single-use link (stored only as a hash, expires in an hour). A reset signs out older sessions. Verification is enforced only if `REQUIRE_EMAIL_VERIFICATION=true` and email works. If email is off (Render free tier blocks SMTP), an admin can create a one-time reset link on **Users** and pass it on.
