# CodeGuard AI — Code Change Review & Impact Analysis

> Compare two versions of Python code and see **what changed**, **what it affects**, **what the scan finds**, and
> **what to look at first** — explained in plain language, in English or Arabic.

CodeGuard AI is a web platform for reviewing code changes, especially edits made with AI assistance. A change can
do exactly what was asked in the part of the code it touched and still break something somewhere else. CodeGuard
puts the change and its surroundings in one connected view so the reviewer can decide with confidence.

**Stack:** Python · FastAPI · PostgreSQL · React + TypeScript (Vite, Tailwind CSS) — plus Gemini, ChatGPT (OpenAI) or Claude (Anthropic) for the optional AI explanations.

---

## What it does

Each project requirement maps to a concrete feature:

| # | Requirement (from the project proposal) | Where it lives |
|---|---|---|
| 1 | Input two versions of Python code | **New review** page — paste in a code editor, upload files or whole folders, **pick two points of a local Git repository** (commits, branches or your uncommitted work), or load a demo. Multi-file reviews supported. |
| 2 | Show the changes between the versions | **Changes** tab — split/unified diff with intra-line highlights, folding, symbol-level semantic changes (added / removed / modified / renamed; signature vs. body vs. cosmetic). |
| 3 | Show relationships between changed parts and other components | **Impact** tab — interactive call/usage graph, dependents, call paths, broken references, new dependencies and capabilities. |
| 4 | A preliminary scan with a defined set of rules | **40 rules** (security, bug risk, quality, change impact) with a light taint tracker. Browse them on the **Rules** page. |
| 5 | Merge comparison + relationships + scan into one summary | **Overview** tab — risk score with a transparent breakdown, "where to look first" ranking, KPIs. |
| 6 | Simple explanation using AI | **AI explanation** card — Gemini, ChatGPT or Claude when a key is added (in **Settings** or `.env`), otherwise a built-in offline explainer. English and Arabic. |
| 7 | Clear web UI that supports the review | Dark/light themes, full RTL Arabic UI, command palette, keyboard shortcuts, triage and approval workflow, Markdown/JSON export. |

### What makes it more than a linter

* **Findings are tied to the change.** Every finding is *new*, *existing* or *fixed* by this change — a good refactor
  shows "4 fixed", not a wall of old warnings.
* **Impact analysis.** A static call/usage graph (imports, calls, methods via `self`/typed variables, inheritance,
  decorators, constants) finds who depends on changed code, to a configurable depth, with a confidence level per edge.
* **Breakage detection.** If `charge(user, amount)` becomes `charge(user, amount, currency)` and another module still
  calls the old form, CodeGuard binds the call against the *new* signature and reports it — as it does for
  `from x import removed_name`.
* **Diff-aware rules.** Security decorators removed, validation guards or `try/except` dropped, tests deleted,
  secure defaults flipped (`verify=True → False`).
* **Cosmetic changes are recognised.** Formatting, comments, docstrings and type-hint-only edits don't create noise.
* **Evidence-graded severity.** An SQL string built from an HTTP request parameter is *critical*; the same string
  built from a local constant is *medium* — and the finding says which evidence it used.

### Reviewing a whole project from Git

Open **New review → From Git** and give it one of:

* **a project folder** on this computer — type or paste the path, or press **Browse…** to pick it (repositories are
  highlighted). Any folder inside the repository works;
* **a repository URL** — `https://github.com/owner/repo`, `https://gitlab.com/group/repo.git`, `git@host:owner/repo.git`;
* **a GitHub pull request** — `https://github.com/owner/repo/pull/12`. The two sides are filled in for you: where the
  pull request branched off, and its latest commit (for an already-merged PR: the target branch just before the merge).

Then pick the two sides with the searchable pickers (type part of a branch name, commit message, author or id):

* **Before** — the last commit (`HEAD`), a branch, or one of the recent commits.
* **After** — the same choices, plus **Uncommitted changes** for local folders: the files as they are on disk right
  now, including new files you haven't added yet. This is the default when the repository has uncommitted work, so the
  common case ("review what I / the AI just changed") is one click.

CodeGuard reads the files itself with `git` (nothing in your repository is modified), lists every changed file, and
adds **context files**: unchanged Python files that import the changed modules, so the impact map can show — and the
breakage check can catch — callers that the change didn't touch. Binary and oversized files are skipped and listed.
`.git`, virtual environments, `node_modules`, caches and build folders are ignored.

Remote repositories are cloned once into `.devdata/repos` **without file contents** (`--filter=blob:none`, bare, no
checkout — so no hooks run); each review then downloads only the files it needs in a single request, and the clone
is refreshed when you open it again. Private repositories work over SSH or with a Git credential helper that is
already set up; CodeGuard never asks for passwords.

### Re-running a review

* **Reviews from Git** have a **Re-run** button: it analyses the same range again — picking up new commits on a
  branch and your latest uncommitted edits — and opens the new run.
* **Pasted or uploaded reviews** have **Edit & re-run**: the code is loaded back into the editor; change it and
  analyse again.

Either way the new review shows **Compared with the previous run** on its overview: the risk score before and after,
which issues were fixed, which are new and how many are still open. Findings you acknowledged or dismissed keep that
decision in the new run.

---

## Quick start

### Option A — Docker (one command)

```bash
cp .env.example .env            # optional: add an API key (or add it later in Settings)
docker compose up --build
# → http://localhost:8000   (API docs: http://localhost:8000/api/docs)
```

### Option B — Windows, no Docker (one step)

Requires Python 3.11+ and Node 20+. **Double-click `start.bat`** (or run `powershell -ExecutionPolicy Bypass -File start.ps1`).
The first run installs everything, starts a bundled local PostgreSQL 16 (nothing is installed system-wide), creates `.env`,
loads the demo scenarios, starts the API and the UI, and opens http://localhost:5173. Later runs just start it. To get
model-written explanations, open **Settings** in the app and paste a Gemini, ChatGPT (OpenAI) or Claude (Anthropic) API
key — or put it in `.env`. Press Enter or simply close the window to stop it; logs are in `.devdata/logs`.

Prefer your own PostgreSQL? Create an empty database, set `DATABASE_URL` in `.env`, and run the API — the schema is
created by Alembic migrations on startup.

### Manual (any OS)

```bash
# backend
cd backend
python -m venv .venv && .venv/Scripts/activate        # source .venv/bin/activate on macOS/Linux
pip install -r requirements-dev.txt
python scripts/dev_db.py start                        # optional bundled PostgreSQL → prints DATABASE_URL
uvicorn app.main:app --reload --port 8000

# frontend (second terminal)
cd frontend && npm install && npm run dev             # http://localhost:5173 (proxies /api to :8000)

# demo data (optional)
python backend/scripts/seed.py
```

---

## Configuration

All settings are environment variables (or a `.env` file at the repository root); see [`.env.example`](.env.example).
The AI provider, keys and models can also be changed in the app's **Settings** page; values saved there take
precedence over `.env` (set `AI_SETTINGS_EDITABLE=false` to lock them on a shared installation).

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://codeguard:codeguard@localhost:5432/codeguard` | PostgreSQL connection |
| `AUTO_MIGRATE` | `true` | Run Alembic migrations on startup |
| `AI_PROVIDER` | `auto` | `auto` (the first of Gemini, OpenAI, Anthropic that has a key, else offline) · `gemini` · `openai` · `anthropic` · `offline` |
| `AI_SETTINGS_EDITABLE` | `true` | Allow the Settings page to change the provider and store keys |
| `GEMINI_API_KEY` | *(empty)* | Enables Gemini-written explanations (Google AI Studio key) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Fast default (~3 s per explanation) |
| `GEMINI_FALLBACK_MODEL` | `gemini-3.5-flash` | Tried if the primary model is retired / overloaded / rate limited |
| `GEMINI_THINKING_LEVEL` | `low` | `minimal … high`; empty omits the setting |
| `OPENAI_API_KEY` | *(empty)* | Enables ChatGPT-written explanations (OpenAI platform key) |
| `OPENAI_MODEL` / `OPENAI_REASONING_EFFORT` | `gpt-6.2-sol` / `low` | OpenAI model and reasoning effort; empty effort omits the setting |
| `ANTHROPIC_API_KEY` | *(empty)* | Enables Claude-written explanations |
| `ANTHROPIC_MODEL` / `ANTHROPIC_EFFORT` | `claude-opus-5-5` / `medium` | Claude model and reasoning depth (`low … max`) |
| `AI_SEND_CODE` | `true` | `false` sends only analysis metadata to the model — **no source code** |
| `MAX_FILES` / `MAX_FILE_BYTES` / `MAX_TOTAL_BYTES` | 200 / 500 KB / 12 MB | Input limits (per review) |
| `GIT_IMPORT_ENABLED` | `true` | Allow **From Git** reviews of folders on the API's machine, and the folder picker (`false` in Docker) |
| `GIT_REMOTE_ENABLED` | `true` | Allow reviews of repositories / pull requests by URL |
| `GIT_CACHE_DIR` | `.devdata/repos` | Where remote repositories are cached |
| `CORS_ORIGINS` | Vite dev origins | Allowed browser origins |

---

## How it works

```
 before/after files ─▶ ① line diff (+ intra-line)          ┐
                    ─▶ ② AST parse → symbols (functions, classes, methods, constants)
                    ─▶ ③ symbol diff: added / removed / modified / renamed (signature, body, cosmetic …)
                    ─▶ ④ project graphs (before & after): calls, uses, inherits, decorates …
                    ─▶ ⑤ impact: reverse reachability from changed symbols, call-binding checks
                    ─▶ ⑥ rule scan on both versions → findings: introduced / existing / resolved
                    ─▶ ⑦ risk score + review-focus ranking  ──▶ stored in PostgreSQL ──▶ UI
                                                                    └─▶ ⑧ AI explanation (Gemini, ChatGPT, Claude or offline)
```

Everything under `backend/app/analysis/` is plain Python with no web or database dependency, which is why it is
exhaustively unit-tested.

### Risk model (0–100)

| Component | What drives it |
|---|---|
| New findings | severity × confidence × (in changed code?) — saturating |
| Broken references | call sites that no longer match a changed signature, removed symbols still imported/used |
| Blast radius | dependents of changed code weighted by distance and confidence; public API signature changes |
| New capabilities | network, process execution, dynamic code, deserialization… that the change newly introduces |
| Size & complexity | lines changed, cyclomatic-complexity increase |
| Fixes | previously existing findings the change resolves (reduce the score) |

Floors keep the score honest: a new *critical* finding means at least **Critical**, broken references at least
**High**. Levels: Low < 25 ≤ Medium < 50 ≤ High < 75 ≤ Critical. The UI shows every component, so the number is
never a black box.

### Rules

40 rules — **15 security** (injection, secrets, deserialization, weak crypto, TLS, SSRF, XSS, path traversal …),
**18 bug-risk / quality** (swallowed exceptions, mutable defaults, unreachable code, complexity, debug leftovers …)
and **7 change-impact** rules that only make sense when comparing two versions (removed auth decorator, removed
guards, broken calls, removed-but-still-referenced symbols, weakened security defaults, deleted tests). Each has an
English and Arabic description, remediation advice, CWE reference and a bad/good example.

### AI explanations

The analysis is the source of truth; the model only *explains* it. The prompt contains structured evidence (symbol
changes, findings, broken references, impacted callers, a bounded diff excerpt) and asks for a fixed JSON structure
(headline, summary, what changed, risks, checklist, tests). Code in the prompt is framed as untrusted data.

* **Gemini** — official `google-genai` SDK with JSON-schema structured output, retry with backoff on 429/5xx, an automatic
  fallback model, and a low thinking level so an explanation takes seconds.
* **ChatGPT (OpenAI)** — the Responses API over plain HTTPS with strict JSON-schema structured output; handles refusals,
  truncation and models that do not accept a reasoning setting.
* **Claude (Anthropic)** — official `anthropic` SDK, structured outputs, server-side refusal fallback where the model
  supports it, graceful handling of refusals / truncation / rate limits.
* **Offline explainer** — deterministic, evidence-based text generated from the same analysis, in English and
  Arabic. Used when there is no key, and automatically as a fallback if an API call fails (the UI says so).

API keys come from `.env` (git-ignored) or from the Settings page, which stores them in the local database. They are
never sent to the browser: the Settings page only shows whether a key is set and its last four characters. A **Test**
button sends one tiny request to check a key before you rely on it.

---

## API

Interactive docs at `/api/docs`. Main endpoints:

| Method & path | Description |
|---|---|
| `POST /api/reviews` | Analyse two versions (one or many files) and store the review |
| `POST /api/git/inspect` · `/api/git/preview` · `/api/git/review` | Open a local folder or repository URL / pull request (branches, recent commits, suggested range) · list the files a range would analyse · analyse it and store the review |
| `POST /api/git/browse` · `/api/git/rerun/{id}` | List folders for the folder picker · analyse a Git review's range again and compare |
| `GET /api/reviews/{id}/inputs` | The submitted code, for "Edit & re-run" |
| `GET /api/reviews` | List with search, risk/decision filters, sorting, paging |
| `GET/PATCH/DELETE /api/reviews/{id}` | Read, rename / record a decision, delete |
| `GET /api/reviews/{id}/files/{file_id}` | File contents + diff + symbol changes |
| `GET /api/reviews/{id}/findings` · `PATCH …/{finding_id}` | Filter findings · triage (acknowledge / dismiss) |
| `GET /api/reviews/{id}/graph` | Relationship graph |
| `GET/POST /api/reviews/{id}/explanation` | Read / generate the AI explanation (`language=en\|ar`) |
| `GET /api/reviews/{id}/export?format=markdown\|json` | Download a report |
| `GET /api/stats` · `/api/rules` · `/api/samples` · `/api/config` · `/api/health` | Dashboard data, catalog, demos, config, liveness |

---

## Project structure

```
backend/
  app/
    analysis/        diff · parser · symbol diff · graph · impact · risk · rules (scanner, taint, catalog) · samples
    ai/              Gemini / OpenAI / Anthropic providers · offline explainer · prompts · context builder
    api/ services/   FastAPI routers · persistence, report export, Git import
    models.py        SQLAlchemy models (PostgreSQL, JSONB)        main.py   app factory, SPA serving
  alembic/           migrations                scripts/   dev PostgreSQL, seeding
  tests/             pytest (engine, rules, graph, API on a real PostgreSQL, AI with a fake client)
frontend/
  src/
    pages/ components/   UI (design system in components/ui, review tabs in components/review)
    i18n/                English + Arabic dictionaries (typed, plural-aware)
    api/ lib/            typed client + TanStack Query hooks · diff rows, syntax highlighting, uploads
Dockerfile · docker-compose.yml · start.bat · start.ps1 · scripts/
```

---

## Testing

```powershell
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
# or: backend\.venv\Scripts\python -m pytest backend\tests   and   cd frontend && npm test && npm run build
```

* **354 backend tests** — diff, symbol diff, graph resolution, Git import (local folders, partial clones, pull requests, re-runs), AI settings, 40 rules (positive *and* negative cases), end-to-end
  scenarios, the HTTP API against a **real PostgreSQL** (the suite starts the bundled dev server and a throw-away
  database automatically, or use `TEST_DATABASE_URL`), SPA serving / security headers, and the AI layer.
* **Frontend** — diff-row building, syntax highlighting and i18n plural rules (vitest), strict TypeScript, production build.
* The engine was also run over 120 real standard-library modules with synthetic edits (no failures, ~75 ms each).
* The Gemini, OpenAI and Anthropic integrations are tested with fake clients — **no network and no key are needed to
  run the suite**. Use the **Test** button in Settings to check a real key; any provider failure during a review falls
  back to the offline explainer.
* The Docker image and `docker-compose.yml` follow the standard multi-stage pattern but were authored on a machine
  without Docker; the same production mode (FastAPI serving the built UI) was verified directly with uvicorn.

---

## Design notes & limitations

* **Static, best-effort analysis.** Names are resolved statically (imports, `self`, annotated/constructed variables,
  inheritance). Dynamic behaviour (`getattr`, monkey-patching, plugin registries) can be missed; unresolved receivers
  fall back to low-confidence name matches that are labelled as such and excluded from breakage claims.
* **Python only** is analysed in depth; other text files are diffed.
* **Git import needs `git`** on the API's machine. Very large ranges (more changed files than `MAX_FILES`) are refused
  with a hint to pick closer commits. Remote URLs are fetched by the API, so only enable `GIT_REMOTE_ENABLED` on a
  server whose network you are happy for it to reach.
* **Single-user tool:** there is no authentication. Put it behind your own access control before exposing it.
* The scan is a *preliminary* review aid, not a replacement for tests, SonarQube/CodeQL-class tools or a human reviewer.

---

## نبذة بالعربية

**CodeGuard AI** منصة ويب لمراجعة التعديلات البرمجية وتحليل أثرها، وخصوصًا التعديلات المنفّذة بمساعدة الذكاء
الاصطناعي. تُدخل نسختين من كود Python (قبل التعديل وبعده) فتعرض المنصة: ما الذي تغيّر، وأي الأجزاء الأخرى تعتمد
عليه (وأيها سيتعطل)، وما الملاحظات البرمجية والأمنية التي يكشفها الفحص (40 قاعدة)، ثم تجمع ذلك في درجة خطورة
وقائمة «من أين تبدأ المراجعة» وشرح مبسّط بالذكاء الاصطناعي. الواجهة كاملة بالعربية (من اليمين إلى اليسار) وبالإنجليزية،
وبمظهرين فاتح وداكن.

يمكن أيضًا مراجعة مشروع كامل مباشرة من **Git**: مجلد على الجهاز (مع زر «تصفّح»)، أو رابط مستودع، أو رابط طلب دمج على
GitHub، ثم اختيار نقطتين من السجل (إيداع أو فرع أو التغييرات غير المودَعة). تقرأ المنصة الملفات المتغيّرة بنفسها وتضيف
الملفات التي تستخدمها لتظهر في خريطة الأثر، ويمكن **إعادة تشغيل** المراجعة بعد التعديل لمقارنة النتيجة بالتشغيل السابق.

التقنيات: **Python + FastAPI** للخلفية، **PostgreSQL** لقاعدة البيانات، **React + TypeScript** للواجهة.
