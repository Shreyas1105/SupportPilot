<div align="center">

# SupportPilot

**An IT help desk that turns support requests into guided fixes or clear handoffs to engineers.**

React 18 &nbsp;·&nbsp; FastAPI &nbsp;·&nbsp; Python 3.11 &nbsp;·&nbsp; Supabase &nbsp;·&nbsp; Gemini

[Quick start](#quick-start) &nbsp;·&nbsp; [Ticket workflow](#ticket-workflow) &nbsp;·&nbsp; [Configuration](#configuration) &nbsp;·&nbsp; [Deployment](#deployment) &nbsp;·&nbsp; [Testing](#testing)

</div>

---

> **“My VPN disconnects every ten minutes during meetings.”**

An employee can search for **VPN Keeps Disconnecting**, ask the support assistant, or open a ticket. SupportPilot checks the issue against its knowledge base and suggests steps with sources when it finds a reliable match. If the connection still drops, the employee can request help on the same ticket. The engineer can see what the employee tried and pick up the conversation.

## What each person can do

| Role | Main tasks |
| --- | --- |
| **Employee** | Search guides, submit tickets by typing or speaking, attach screenshots, follow progress, reply and confirm a fix. |
| **Support engineer** | Take ownership of tickets, request more information, add private notes, review AI suggestions, manage incidents and draft articles. |
| **Administrator** | Assign tickets to engineers, approve access requests, publish articles, manage users, review audit logs and monitor service levels. |

All three roles can use the **[knowledge base](backend/data/knowledge_base_combined.csv)**. It includes 90 guides across Access, Email, Hardware, Network, Security, Software and VPN. Articles written by staff become searchable after an administrator publishes them.

## Ticket workflow

```mermaid
flowchart TD
    A["Portal, assistant or support mailbox"] --> B["Classify the issue and assess impact"]
    B --> C{"Requires human review?"}
    C -->|Yes| D["Route to a support team"]
    C -->|No| E["Search the knowledge base"]
    E --> F{"Is the answer supported and confident enough?"}
    F -->|No| D
    F -->|Yes| G["Share numbered steps and sources"]
    G --> H{"Did the fix work?"}
    H -->|Yes| I["Close the ticket"]
    H -->|Still need help| D
    D --> J["Engineer investigates and replies"]
    J --> H
    style B fill:#EAF1FC,stroke:#6089C9,color:#462E25
    style D fill:#F7ECE6,stroke:#462E25,color:#462E25
    style G fill:#EAF1FC,stroke:#6089C9,color:#462E25
    style I fill:#462E25,stroke:#462E25,color:#F7ECE6
```

### How SupportPilot decides when to escalate

1. **Diagnosis** uses the ticket text and category to identify the issue. The form previews priority and severity before submission. A detected security incident overrides a conflicting manual category.
2. **Knowledge retrieval** finds relevant procedures using local TF-IDF search or an optional ChromaDB index.
3. **Resolution** uses the retrieved material to generate steps. The application checks citations and supporting evidence before marking an answer as verified.
4. **Escalation** routes security incidents, critical outages, qualifying access changes and low-confidence answers to staff. When enabled, general AI suggestions are labeled as unverified and require review.

Engineers can track response deadlines, group related tickets into incidents and turn successful fixes into new guides. With email enabled, requesters receive verified or staff-approved steps directly in their inbox. Jira synchronization is optional.

## Quick start

Use **Python 3.11**, **Node.js with npm** and two PowerShell terminals. Start each terminal in the repository root. A fresh installation uses SQLite and the bundled knowledge base. No cloud credentials are required for this walkthrough.

### 1. Start the API

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

If the Windows launcher cannot find Python, check `python --version`. With Python 3.11 on your PATH, use `python -m venv .venv` instead. On macOS and Linux, create the environment with `python3.11 -m venv .venv` and use `.venv/bin/python`.

### 2. Start the website

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open **[SupportPilot](http://localhost:5173)** and create an account. The [API health check](http://localhost:8000/api/v1/health) shows the configured database, retrieval method and language model. The [interactive API documentation](http://localhost:8000/docs) lists the available endpoints.

### 3. Try a ticket

1. Open **Knowledge base** and search for `VPN`.
2. Select **New ticket**. Choose **VPN** or leave **Detect automatically** selected.
3. Enter the subject `VPN keeps disconnecting` and describe when the connection drops. To dictate, place the cursor in **Subject** or **Details** before starting the microphone.
4. Review **Live triage**, submit the ticket and open its timeline.
5. Go to **Support assistant** and type `Show my tickets`. To add a reply, first check the ticket by ID, then type `Reply: The problem also happens on a wired connection.` Review the proposed change before confirming.

### 4. Create the first administrator

New accounts start with employee access. After registering the intended administrator, run the following from `backend/` against the same database. Replace the example address with the registered email.

```powershell
.\.venv\Scripts\python.exe -m scripts.make_admin you@example.com
```

Sign in again. Use **Approvals** to review subsequent staff access requests.

> [!WARNING]
> **Delete permanently** removes the account from the database. Reassign open tickets and assets first. Ticket history and audit records remain. Registering the same email again creates a separate account.

## Configuration

Use [backend/.env.example](backend/.env.example) as a reference. For a fresh setup, run this once from the repository root to create a local configuration without overwriting an existing file.

```powershell
if (!(Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }
```

### Choose a language model

| Mode | Backend settings | Best suited to |
| --- | --- | --- |
| Local | `LLM_PROVIDER=offline` | Testing ticket flows, local commands and knowledge-based answers without an API key |
| Gemini | `LLM_PROVIDER=gemini`, `GEMINI_API_KEY`, `GEMINI_MODEL_NAME` | Chat interpretation, suggested fixes and staff drafts |
| Cloudflare Workers AI | `LLM_PROVIDER=cloudflare`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | Hosted Llama inference using the included Render blueprint |

For Gemini, edit the existing entries in `backend/.env` and set the key privately.

```dotenv
LLM_PROVIDER=gemini
GEMINI_API_KEY=
GEMINI_MODEL_NAME=gemini-3.1-flash-lite
LLM_ALLOW_OFFLINE_FALLBACK=true
```

Restart the API after changing settings. Run `python -m scripts.check_gemini` or `python -m scripts.check_workers_ai` from `backend/` with the virtual environment activated to test a live connection. A successful health check alone does not verify a provider key.

> [!IMPORTANT]
> Keep API keys, database credentials and `AUTH_SECRET` on the backend. Never commit a real `.env` file or put secrets in `VITE_*` variables. Cloud providers may receive ticket text and knowledge excerpts. Use synthetic examples for demos and review the provider's data terms before processing internal requests.

### Connect optional services

| Service | Setup |
| --- | --- |
| Supabase | Set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`. Use `SUPABASE_DB_URL` only for migrations. |
| Jira | Set `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` and `JIRA_PROJECT_KEY`. Check your project's issue type and workflow transitions. |
| Outgoing email | Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` and `EMAIL_FROM`. Set `APP_URL` so recipients can open tickets. |
| Incoming email | Configure `IMAP_HOST`, `IMAP_USER` and `IMAP_PASSWORD` for a dedicated support mailbox. Replies with a ticket ID can update the existing conversation. |

For Supabase, install the deployment dependencies and migration driver from `backend/`. Review the [SQL migrations](supabase/migrations) and back up existing data before applying changes. Migration 008 removes seeded demo tickets and their related data.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-render.txt "psycopg[binary]>=3.1"
.\.venv\Scripts\python.exe -m scripts.migrate_supabase --status
.\.venv\Scripts\python.exe -m scripts.migrate_supabase
```

## Deployment

Deploy the frontend and backend from the **same repository**. Follow the [deployment guide](DEPLOY.md) for provider setup, hosting limits and connection checks.

| Platform | Root directory | Configuration |
| --- | --- | --- |
| Vercel | `frontend/` | Vite, `npm run build`, output `dist`. Set `VITE_API_URL` to the Render API origin. |
| Render | `backend/` | Use [render.yaml](render.yaml) or install `requirements-render.txt` and run `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. |
| Supabase | [supabase/migrations](supabase/migrations) | Persistent PostgreSQL storage for deployed environments. |

Set `APP_URL` and `CORS_ORIGINS` on Render to the Vercel website origin. Use a persistent `AUTH_SECRET`. The blueprint defaults to Cloudflare, so select Gemini explicitly if you use it. Check your hosting plan's SMTP and background processing limits before relying on email or scheduled jobs.

## Testing

Run the backend checks from `backend/` in a dedicated terminal.

```powershell
.\.venv\Scripts\python.exe -m pip install pytest httpx
$env:LLM_PROVIDER = "offline"
$env:PYTHON_DOTENV_DISABLED = "1"
.\.venv\Scripts\python.exe -m pytest -q
```

Run `npm.cmd run build` from `frontend/` to verify the production bundle. See the [test plan](docs/TEST_PLAN.md) for additional checks.

## Repository guide

| Directory | Contents |
| --- | --- |
| [frontend/src](frontend/src) | React pages, Tailwind styles, role-based navigation and API client |
| [backend/app](backend/app) | FastAPI routes, authentication, ticket lifecycle, integrations and agents |
| [backend/rag_pipeline](backend/rag_pipeline) | Retrieval, model providers, prompts and grounding checks |
| [backend/ml](backend/ml) and [backend/severity_priority](backend/severity_priority) | Category and priority models, training code and severity rules |
| [backend/tests](backend/tests) | API, ticket workflow, provider and integration tests |
| [supabase/migrations](supabase/migrations) | Versioned SQL for database setup and upgrades |
