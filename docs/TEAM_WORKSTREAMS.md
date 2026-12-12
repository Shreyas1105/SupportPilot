# Milestones 3, 4 and 5: workstreams and how to commit them

The project is split into workstreams so each teammate can take one, **read it, run it, and be able to explain it**, then commit it from **their own** Git account. History should show who actually committed what. Do not commit as someone else or backdate commits.

Rule of thumb: you should be able to answer "what does this do, why was it built this way, and how do I test it?" for every file you commit. The "Be ready to explain" lines and `docs/TEST_PLAN.md` help.

Combine or split workstreams to match your team size. Each is independent enough to be committed on its own branch.

## Milestone 3: real integrations, bigger data

| ID | Workstream | Files | Be ready to explain |
|---|---|---|---|
| M3-A | **Jira integration** | `backend/app/integrations/errors.py`, `backend/app/integrations/jira.py`, Jira parts of `backend/app/config.py`, `backend/app/pipeline.py` (`sync_jira`) | REST API v3 with an API token, issue creation, status transitions, what happens when Jira is down |
| M3-B | **Email in and out** | `backend/app/integrations/notifier.py`, `backend/app/integrations/inbox.py`, `supabase/migrations/004_inbound_emails.sql`, email parts of `config.py`, `backend/app/main.py` | SMTP vs IMAP, App Passwords, de-duplication by Message-ID, SPF/DKIM check, reply threading by ticket ID |
| M3-C | **Integration tests** | `backend/tests/fakes.py`, `backend/tests/conftest.py`, `backend/tests/test_integrations.py` | Why fake servers instead of mocks, what each test proves |
| M3-D | **Dataset and ML model** | `backend/ml/scenarios.py`, `backend/ml/generate_dataset.py`, `backend/ml/lexicon.py`, `backend/ml/challenge_set.py`, `backend/ml/train_category.py`, `backend/ml/data/*`, `backend/ml/models/*` | TF-IDF word + character features, logistic regression, why scenario hold-out gives a lower and more honest score (88.9%) than random splits |
| M3-E | **Knowledge base and retrieval** | `backend/scripts/kb_articles.py`, `backend/scripts/build_kb.py`, `backend/scripts/eval_queries.py`, `backend/scripts/evaluate.py`, `backend/data/knowledge_base_combined.csv`, `backend/app/services/knowledge.py` | 90 articles, ChromaDB vs TF-IDF fallback, hit@1 / hit@3, off-topic false accepts |
| M3-F | **Integrations page + docs** | `frontend/src/pages/Integrations.jsx`, `frontend/src/lib/api.js` (integration calls), `backend/.env.example`, `README.md` (Milestone 3 section) | What each status tile means, where each credential comes from |

## Milestone 4: tracking, feedback, tiered answers

| ID | Workstream | Files | Be ready to explain |
|---|---|---|---|
| M4-A | **Data model, SLA, migration** | `supabase/migrations/005_ticket_tracking.sql`, `backend/app/db/repo.py`, SLA parts of `backend/app/tracking.py` (`parse_minutes`, `init_sla`, `sla_view`, `sweep`) | New tables, SLA states (on track / at risk / breached / met), the background sweep, auto-close |
| M4-B | **Tiered answers** | `backend/app/answers.py`, `backend/app/agents/agents.py`, `backend/app/pipeline.py` | Verified vs AI-suggested vs restricted, why Security / Critical / access changes never get generated answers, the safety filter |
| M4-C | **Ticket tracking logic** | `backend/app/tracking.py` (assign, comments, status, feedback, reopen, timeline, notifications, `present`) | Who may do what, Need help flow, reopen window, internal notes hidden from employees |
| M4-D | **API layer** | `backend/app/routers/tickets.py`, `backend/app/routers/tracking.py`, `backend/app/routers/ops.py`, `backend/app/schemas.py`, `backend/app/main.py` | Endpoints, role checks, 404 for other people's tickets, analytics numbers |
| M4-E | **Ticket page UI** | `frontend/src/pages/TicketDetail.jsx`, `frontend/src/components/Conversation.jsx`, `frontend/src/components/FeedbackPanel.jsx` | Timeline, reply box, assignment, feedback panel, unverified banner |
| M4-F | **Queue, notifications, analytics UI** | `frontend/src/components/NotificationBell.jsx`, `frontend/src/components/Layout.jsx`, `frontend/src/pages/Tickets.jsx`, `frontend/src/pages/Analytics.jsx`, `frontend/src/lib/api.js`, `frontend/src/lib/format.js` | Queue tabs, bell polling, outcome statistics |
| M4-G | **Tests, tools, docs** | `backend/tests/test_tracking.py`, `backend/scripts/migrate_supabase.py`, `backend/scripts/clear_tickets.py`, `docs/TEST_PLAN.md`, `docs/STATUS.md`, `README.md` (Milestone 4 section) | What the tests cover, how to run each tool |

Some files appear in more than one row (for example `config.py`, `tracking.py`, `api.js`). Commit those in the order below so each commit builds on the last, and let the person with the larger part commit the whole file.

## How to commit your workstream (every teammate does this on their own computer)

One person first sets up the repository and pushes the finished code to `main` (or everyone starts from the same zip). Then:

```powershell
git config user.name  "Your Name"            # your real name, as on GitHub
git config user.email "you@your-email.com"   # the email linked to YOUR GitHub account

git checkout -b milestone-3/jira             # one branch per workstream (use the ID)
git add backend/app/integrations/errors.py backend/app/integrations/jira.py
git commit -m "M3-A: Jira Cloud integration (create issues, sync status)"
git push -u origin milestone-3/jira
```

Then open a **Pull Request** on GitHub, ask a teammate to review it, and merge. Reviews and PR descriptions are part of real history, so write what the change does and how you tested it.

Suggested order: M3-A, M3-B, M3-C, M3-D, M3-E, M3-F, then tag the result:
```powershell
git tag milestone-3 && git push origin milestone-3
```
Then M4-A to M4-G in that order, and `git tag milestone-4 && git push origin milestone-4`.

## Honest note for the README
Add a short "How this was built" section to `README.md` saying which parts were written with AI assistance (Claude) and who reviewed and tested them. Mentors respect that far more than a surprise, and the test plan lets each of you show that you understand your part.

## Milestone 5: escalation chain, executive summary, voice tickets
| ID | Workstream | Files | What the owner should be able to explain |
|---|---|---|---|
| M5-A | **Escalation chain** | `chain_step` in `backend/app/tracking.py`, `ESCALATION_CHAIN` in `config.py`, `supabase/migrations/006_chain_reports.sql`, chain tests in `tests/test_tracking.py` | Level 1 vs level 2, why it stops on first reply, why demo tickets are skipped |
| M5-B | **Executive summary (backend)** | `backend/app/reports.py`, `backend/app/routers/reports.py`, `backend/tests/test_reports.py`, weekly hook in `tracking.start_background` | Why the text is rule-based (no invented facts), weekly "once only" check, what happens without SMTP |
| M5-C | **Reports page** | `frontend/src/pages/Reports.jsx`, `App.jsx`, `Layout.jsx`, `lib/api.js` | Period selector, print/PDF, send-now, history |
| M5-D | **Voice tickets** | `frontend/src/pages/NewTicket.jsx`, `source: "voice"` in `backend/app/schemas.py`, Spoken badge in `TicketDetail.jsx` | Web Speech API, privacy note, why it never auto-submits, unsupported-browser fallback |
| M5-E | **Progress tracker** | `progress()` in `backend/app/tracking.py`, `frontend/src/components/ProgressTracker.jsx`, `frontend/src/pages/TicketDetail.jsx` (placement and 8 s refresh), progress tests in `tests/test_tracking.py` | How the step is derived from status + log, why the Escalated step is conditional, polling vs push |
| M6-A | **AI drafts + article from solved ticket** | `backend/app/drafts.py`, `articles.py`, `routers/articles.py`, `frontend/src/pages/Articles.jsx`, `components/StaffTicketTools.jsx` | Scrubbing personal details, fallbacks when the model refuses, admin approval before an article is used |
| M6-B | **Screenshots + duplicate warning** | `backend/app/attachments.py`, `similar.py`, `frontend/src/components/Attachments.jsx`, `pages/NewTicket.jsx` | Magic-byte checks, who may open a file, TF-IDF similarity and its threshold |
| M6-C | **Major incident mode** | `backend/app/incidents.py`, `routers/incidents.py`, `frontend/src/pages/Incidents.jsx` | One notice per person, resolve rules, similar-ticket suggestions |
| M6-D | **Audit log** | `backend/app/audit.py`, `routers/audit.py`, `frontend/src/pages/Audit.jsx` | Append-only, secret stripping, CSV formula safety, admin-only |
| M6-E | **Password reset + verification** | `backend/app/accounts.py`, `routers/auth.py`, `routers/admin.py`, `frontend/src/pages/ForgotPassword.jsx`, `ResetPassword.jsx`, `VerifyEmail.jsx`, `Users.jsx` | Hashed single-use tokens, session sign-out, why verification is opt-in, admin one-time link |

Commit each row under whoever really did that part. Do not change commit authors or dates.
