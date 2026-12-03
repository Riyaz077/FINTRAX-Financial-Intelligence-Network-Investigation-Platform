# Financial Crime Intelligence Platform

Graph-based fraud detection, investigation and case management. **All demo data is simulated.**

## What this build actually contains (and what it does not)
Implemented and covered by automated tests (13 tests, run with `python -m unittest discover -s tests`):
- **Ingestion**: CSV/TXT/JSON/JSONL/XLSX, 50 MB limit, extension whitelist, automatic column mapping + manual override
  (`X-Mapping` header), row-level validation with every rejected row stored with a reason, dataset versioning, quality %,
  capability notes when fields are missing (e.g. no device column → shared-device detection is reported unavailable).
- **Graph** (NetworkX): directed weighted graph, time-ordered cycle detection, Louvain communities, PageRank/betweenness,
  neighbourhood expansion, multi-hop fund tracing.
- **Detection**: structuring, velocity, pass-through, round-trip cycles, shared device, shared IP, Isolation Forest.
  Thresholds are parameters of `POST /api/detect`. Scores are **heuristic risk scores, not fraud probabilities**;
  every alert carries an explanation built from the actual transactions that triggered it.
- **Workflow**: alerts (duplicate-suppressed) → cases (validated status transitions, evidence, notes, history) → PDF/JSON/CSV report.
- **Security**: PBKDF2 passwords, signed expiring tokens, roles (analyst / senior_investigator / admin), analysts cannot
  resolve or close cases, admin-only audit log, parameterized SQL only, path-traversal-safe static serving.
- **UI**: dark single-page app: collapsible sidebar, canvas graph workspace (click/expand/trace/save-as-evidence), alerts, cases, copilot, ingestion.
- **Copilot**: local rule-based assistant that answers only from stored data. No LLM, no generated SQL/Cypher.

**Not implemented** (the original spec is much larger): React/TypeScript/Cytoscape frontend, FastAPI/SQLAlchemy/PostgreSQL,
Neo4j, GNNs, SHAP, supervised ML (XGBoost/RF), DOCX/XLSX reports, Parquet/XML/SQLite/ZIP/DB-connector ingestion, sanctions/PEP
integrations, what-if lab, model registry, user-management UI, background job queue, Docker. See "Known limitations".

## Run on Windows (VS Code terminal, PowerShell)
```powershell
cd financial-crime-intelligence
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
$env:FCIP_ADMIN_PASSWORD="choose-a-password"; $env:FCIP_SENIOR_PASSWORD="choose-a-password"; $env:FCIP_ANALYST_PASSWORD="choose-a-password"
python app.py
```
Open http://127.0.0.1:8000, sign in as `admin`, `senior` or `analyst`. If you do not set passwords, random ones are printed once in the console.
Then **Data Ingestion → Load synthetic demo data** (also runs detection), or upload `sample_data/transactions.csv`.
Port: 8000 (`PORT` env var). Only Python 3.10+ is required; no Node, Docker, Neo4j, GPU or API keys.

## Tests
`python -m unittest discover -s tests -v`

## Troubleshooting
- `ModuleNotFoundError`: activate the venv and re-run `pip install -r requirements.txt`.
- "Cannot map required fields": send a mapping, e.g. header `X-Mapping: {"src":"from_acct","dst":"to_acct","amount":"amt"}`.
- Port busy: `$env:PORT=8001`.

## Known limitations
- The UI was syntax-checked (`node --check`) and its HTML is served and asserted by tests, but it has **not been exercised in a real browser** here.
- Detection is batch over a stored dataset; nothing is real-time streaming.
- SQLite + stdlib WSGI server: suitable for local/demo use, not production hardening (no TLS, rate limiting, CSRF review).
- Cycle detection is bounded (length ≤ 4, 200 cycles); Louvain on large graphs and betweenness (sampled) are not tuned for millions of edges.
- Risk weights are expert-set heuristics, not learned; no labelled evaluation beyond the demo labels.

## Public demo deployment (no login for visitors)
Set `FCIP_DEMO_MODE=1`. Visitors are signed in automatically as a `guest` (senior-investigator rights, no admin/audit access),
synthetic data is loaded and analysed at startup, and uploads are disabled. All visitors share one sandbox and the data
resets whenever the host restarts the container. Do not put real data in a demo deployment.
A `Dockerfile` is included (binds 0.0.0.0 and honours the host's `PORT`). Deploy on Render or Hugging Face Spaces (Docker).
Streamlit Community Cloud cannot host this app: it only runs Streamlit scripts.
