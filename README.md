# Twiggy Genie

Order food from any AI assistant over **MCP (Streamable HTTP)** or through **Genie**, Twiggy's own Gemini-powered web agent — with diet, allergen, closed-restaurant, prompt-injection, and confirmation guardrails enforced strictly in backend code.

See [PROBLEM.md](PROBLEM.md) for the full brief and [ARCHITECTURE.md](ARCHITECTURE.md) for the design, data model, and walkthrough notes.

## Repository Structure

```
data/               Seed dataset (120 restaurants, 3,000 dishes, 40 sample intents)
backend/
  app/
    main.py         FastAPI app, REST API, SSE streams, mounts /mcp
    mcp_server.py   Official MCP Python SDK (MCPServer 2.x) exposing the 8 tools at /mcp
    commerce.py     Search + ETA, menus, cart, confirmation IDs, order simulator, preference memory
    guardrails.py   Code-level diet, allergen, closed-restaurant, >₹2,000, untrusted-data checks
    agent.py        Gemini streaming agent (G1) calling the same 8 MCP tool handlers
    db.py           MongoDB Atlas (Motor) with in-memory mongomock fallback for tests
    seed.py         Idempotent dataset seeder (exact IDs R001–R120, D0001–D3000)
    security.py     PBKDF2 password hashing + HS256 JWT bearer auth
  tests/            15 pytest tests covering auth, eval token, commerce, guardrails, and MCP
  Dockerfile
web/                Next.js 15 App Router UI (login, signup, profile, streaming chat, tool trace, live cart, SSE order tracker)
evals/run_eval.py   End-to-end eval harness (runs 25–40 intents from data/intents.json)
render.yaml         Render deployment blueprint for the FastAPI + MCP backend
```

## Quick Start (Local)

### 1. Environment variables (`.env`)

Copy `.env.example` to `.env` (already gitignored) and fill in:

```env
MONGODB_URI=mongodb+srv://...     # From MongoDB Atlas (leave blank to use in-memory mongomock locally)
GEMINI_API_KEY=...                # From Google AI Studio (required for /api/chat and evals)
JWT_SECRET=<long-random-string>   # Already generated locally in .env
```

### 2. Backend (FastAPI + MCP at `/mcp`)

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Health check: `GET http://localhost:8000/health` (auto-seeds 120 restaurants and 3,000 dishes on startup).

### 3. Web App (Next.js)

```powershell
cd web
# Optional: create .env.local with NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev
```

Open `http://localhost:3000`.

## Automated Test Token & MCP Endpoint

### Get a test bearer token (`POST /api/eval/token`)

```bash
curl -X POST https://<YOUR-BACKEND-URL>/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

Returns:

```json
{
  "token": "<JWT_BEARER_TOKEN>",
  "user_id": "eval_...",
  "profile": { ... }
}
```

Use that token as `Authorization: Bearer <JWT_BEARER_TOKEN>` for both REST endpoints and the MCP server at **`/mcp`** (Streamable HTTP).

### MCP Tools Exposed at `/mcp`

1. `search_restaurants` — filters: `query`, `city`, `cuisine`, `veg_only`, `veg_type`, `jain_only`, `max_price`, `min_rating`, `max_eta_minutes`, `min_spice`, `max_spice`, `include_closed`, `limit`
2. `get_menu` — `restaurant_id` (e.g. `R001`), optional dish filters, annotates `safe_for_user` and `blocked_reasons`
3. `add_to_cart` — `dish_id` (e.g. `D0001`), `quantity`, `mode` (`"add"` | `"set"`), optional `replace_dish_id` (for swaps). `quantity=0` removes.
4. `view_cart` — itemized bill, ETA, budget check, and `requires_extra_confirmation` flag (> ₹2,000)
5. `preview_order` — returns single-use, 5-minute expiring `confirmation_id` bound to user + cart hash
6. `place_order` — requires valid `confirmation_id`; above ₹2,000 also requires `high_value_confirmed: true`
7. `track_order` — returns order + auto-advancing simulated status (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`)
8. `cancel_order` — cancels while `PLACED`, `ACCEPTED`, or `PREPARING`

### Test `/mcp` with MCP Inspector

```bash
npx @modelcontextprotocol/inspector
```

1. Set **Transport Type** to `Streamable HTTP`.
2. Set **URL** to `http://localhost:8000/mcp` (or `https://<your-render-url>/mcp`).
3. Under **Authentication / Custom Headers**, add header:
   - Key: `Authorization`
   - Value: `Bearer <TOKEN_FROM_/api/eval/token>`
4. Click **Connect** → **List Tools** → verify all 8 tools appear and run `get_menu` (`restaurant_id: "R001"`), `add_to_cart` (`dish_id: "D0001"`), `preview_order`, and `place_order`.

## Deploy

### Backend on Render

1. Push this repo to a **public GitHub repository** (verify `.env` is NOT committed).
2. In Render, click **New → Web Service** (or **Blueprint** using `render.yaml`).
3. Settings if creating manually:
   - **Root Directory**: `backend` (wait: if deploying from `backend`, copy `data/` or use Docker via `backend/Dockerfile` with **Root Directory** = repo root so `data/` is available — using the **Dockerfile** at repo root is recommended, or set **Root Directory** = `.` and build/start commands `pip install -r backend/requirements.txt` and `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
   - **Health Check Path**: `/health`
   - **Environment Variables**:
     - `MONGODB_URI` — your MongoDB Atlas connection string
     - `GEMINI_API_KEY` — your Google AI Studio API key
     - `JWT_SECRET` — any long random string
     - `CORS_ORIGINS` — your Vercel URL (e.g. `https://twiggy-genie.vercel.app`)
     - `GEMINI_MODEL` — `gemini-3.5-flash-lite`
4. Deploy and confirm `https://<your-service>.onrender.com/health` returns `{"status": "ok", "database": "mongodb", "restaurants": 120, "dishes": 3000, "gemini_configured": true}`.

> **Note on `data/` on Render:** If you use native Python runtime on Render, keep **Root Directory** as `.` (repo root) so `backend/app/config.py` resolves `ROOT_DIR / "data"` cleanly.

### Web App on Vercel

1. In Vercel, click **Add New → Project** and import the same GitHub repo.
2. Set **Root Directory** to `web`.
3. Add Environment Variable:
   - `NEXT_PUBLIC_API_URL` = `https://<your-service>.onrender.com` (no trailing slash)
4. Click **Deploy**.
5. Copy the Vercel URL back into Render's `CORS_ORIGINS` env var if you want strict CORS allowlisting.

## Verification Results (Real Runs)

### Automated Test Suite (`pytest`)
Run with:
```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend\tests -c backend\pytest.ini -v
```
Latest verified run: **15 passed in 33.17s** (in-memory `mongomock` DB, full 120 restaurants + 3,000 dishes seeded):
- `test_health_and_seed`, `test_signup_login_and_profile`, `test_eval_token_contract`, `test_auth_required_and_per_user_isolation`
- `test_search_filters_and_eta`, `test_closed_restaurant_blocked`, `test_allergen_guardrail_blocked`, `test_diet_guardrails_veg_jain_eggetarian`
- `test_confirmation_id_rules_and_replay_expiry_cart_change`, `test_high_value_order_requires_extra_confirmation`, `test_prompt_injection_flagged_as_untrusted_data`, `test_swap_dish_in_cart`
- `test_mcp_exposes_exact_8_tools`, `test_mcp_http_requires_bearer_auth`, `test_mcp_full_ordering_flow_and_guardrails`

### Live HTTP `/mcp` Smoke Test
Verified against `uvicorn app.main:app --port 8011`:
- `GET /health` → `200 OK` (`120` restaurants, `3000` dishes)
- `POST /api/eval/token` → `200 OK` (created isolated user `eval_100f1cc04f50`)
- `POST /mcp` (`initialize`) → `200 OK`
- `POST /mcp` (`tools/list`) → `200 OK` (exact 8 tools returned)
- `POST /mcp` (`tools/call` `get_menu` `R001`) → `200 OK`, `isError=False`
- `POST /mcp` (`tools/call` `add_to_cart` `D0001`) → `200 OK`, `isError=False`
- `POST /mcp` (`tools/call` `preview_order`) → `200 OK`, `total=399`, issued `cnf_...`
- `POST /mcp` (`tools/call` `place_order`) → `200 OK`, `ORD-A329E9E4`, status `PLACED`

### Web App Build (`next build`)
Latest verified run: **passed** with zero TypeScript/ESLint/build errors (`/`, `/login`, `/signup`, `/profile`).

### End-to-End LLM Evals (M6)
*Pending your `GEMINI_API_KEY` in `.env`.* No fabricated numbers are included here. Once `GEMINI_API_KEY` is configured and the backend is running, run:

```powershell
.\backend\.venv\Scripts\python.exe evals\run_eval.py --base-url http://localhost:8000 --limit 25 --out evals\results.json
```

This tests 25 intents (or pass `--limit 40` for all 40) and prints task success rate, constraint violations, average tool calls, mean/p50 latency, and estimated Gemini cost. Paste the real summary table here after running it.
