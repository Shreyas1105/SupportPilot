# SupportPilot on Vercel and Render

Vercel serves the website. Render runs the Python API and calls Cloudflare Workers AI over HTTPS. Supabase stores accounts and tickets. Keep private keys on the backend. Never commit a real .env file.

## 1. Choose one provider

### Gemini

Get a key at [Google AI Studio](https://aistudio.google.com/apikey). For local development, change the existing provider in backend/.env and fill in these variables. In Render, set the same variables under Environment. When using the blueprint for Gemini only, replace the Cloudflare credential entries in render.yaml with GEMINI_API_KEY (sync false) and GEMINI_MODEL_NAME, and set the provider to gemini.

    LLM_PROVIDER=gemini
    GEMINI_API_KEY=replace_with_your_key
    GEMINI_MODEL_NAME=gemini-3.1-flash-lite
    LLM_ALLOW_OFFLINE_FALLBACK=true

Restart the backend. From the backend folder run the following to verify the key.

    .\.venv\Scripts\python.exe -m scripts.check_gemini

The health endpoint should show gemini when configured. Skip the Cloudflare instructions and connection test below. Use synthetic tickets on the Gemini free tier. Read [Google's data terms](https://ai.google.dev/gemini-api/terms) before processing user data.

### Cloudflare Workers AI (default)

Follow the [Workers AI setup instructions](https://developers.cloudflare.com/workers-ai/get-started/rest-api/) to copy your account ID and create a Workers AI token scoped to that account. Choose Workers Free for the [daily allowance](https://developers.cloudflare.com/workers-ai/platform/pricing/).

Set these values in Render and in backend/.env for local use. Replace both placeholders and restart the backend.

    LLM_PROVIDER=cloudflare
    CLOUDFLARE_ACCOUNT_ID=your_32_character_account_id
    CLOUDFLARE_API_TOKEN=your_workers_ai_token
    LLM_ALLOW_OFFLINE_FALLBACK=true

The model is @cf/meta/llama-3.3-70b-instruct-fp8-fast. Missing credentials select local knowledge search and commands. Failed calls pause cloud requests for one minute per process, then the next request can retry. Local fallback cannot generate new answers to undocumented problems. The model receives relevant ticket text and retrieved excerpts. Use synthetic tickets for testing and check organizational approval before processing internal data.

## 2. Deploy the API

Push the extracted project to a private repository with render.yaml at its root. Select New > Blueprint on Render and connect the repository. The blueprint creates only the API, generates AUTH_SECRET and sets Python 3.11.9. For manual setup use a Python web service with the following settings.

| Setting | Value |
| --- | --- |
| Root directory | backend |
| Build | pip install -r requirements-render.txt |
| Start | uvicorn app.main:app --host 0.0.0.0 --port $PORT |
| Health check | /api/v1/health |

Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY from your existing backend configuration. Keep your migrated database. For manual setup also set a persistent random AUTH_SECRET. Set APP_URL and CORS_ORIGINS to the exact Vercel production origin including https, without a trailing slash. If you do not have that address yet, use http://localhost:5173 temporarily and replace both after step 3. Copy required Jira settings into Render separately.

Render Free has [sleep, storage and SMTP limits](https://render.com/docs/free). SQLite files on Render are temporary. Background mailbox checks and timers pause while asleep. Standard outgoing SMTP ports are blocked. Hosted email requires a reachable SMTP port or an HTTPS mail integration. Keep REQUIRE_EMAIL_VERIFICATION=false until delivery is tested.

## 3. Deploy the website

Import the same repository into [Vercel](https://vercel.com/docs/frameworks/frontend/vite). Choose frontend as Root Directory, Vite as the preset, npm run build as the build command and dist as output. Set VITE_API_URL to the HTTPS origin Render assigned, without /api/v1 or a trailing slash. Deploy. The included vercel.json handles direct links. Redeploy Vercel after any VITE_API_URL change.

## 4. Verify

Open the Render URL followed by /api/v1/health. Expect database = supabase and llm_provider = cloudflare. This checks configuration only. To test an actual model call without sending ticket data, run the following in the backend directory with the credentials configured.

    .\.venv\Scripts\python.exe -m scripts.check_workers_ai

Sign in on the Vercel site and check ticket search and chat. Creating tickets may trigger real email or Jira actions if enabled.
