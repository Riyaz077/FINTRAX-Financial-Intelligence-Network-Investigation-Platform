# Financial Crime Intelligence Platform

**Graph-Based Fraud Detection · Financial Investigation · Explainable Risk Intelligence**

An interactive financial crime intelligence platform designed to identify suspicious transaction patterns, explore connected financial networks, prioritize risk alerts, and manage investigations through a structured case-management workflow.

Built around a **graph-first investigation experience**, the platform combines transaction analysis, network intelligence, anomaly detection, evidence-backed explanations, and investigation reporting in one unified workspace.

> **Important:** All included demo data is simulated. Risk scores are heuristic indicators, not confirmed fraud findings or calibrated fraud probabilities.

---

## Overview

Financial crime rarely exists as an isolated transaction. Suspicious activity can emerge through connected accounts, repeated transfers, shared identifiers, unusual transaction sequences, and coordinated financial networks.

The Financial Crime Intelligence Platform helps analysts move beyond individual transaction monitoring by connecting financial entities, identifying suspicious relationships, tracing fund movements, and turning generated alerts into structured investigations.

The platform follows a complete investigation lifecycle:

**Data Ingestion → Graph Construction → Risk Detection → Alert Prioritization → Investigation → Evidence Collection → Case Resolution → Reporting**

---

## Core Capabilities

### 01 · Intelligent Data Ingestion
- Upload CSV, TXT, JSON, JSONL, and XLSX datasets.
- Automatic transaction-column detection and mapping.
- Manual column mapping for custom dataset structures.
- Row-level validation with rejected-record explanations.
- Dataset versioning and data-quality assessment.
- Missing-field capability checks to identify unavailable detection methods.
- 50 MB upload limit with extension validation.

### 02 · Graph-Based Financial Intelligence
- Construct directed, weighted transaction networks using NetworkX.
- Discover relationships between financial accounts.
- Explore connected entities and suspicious neighbourhoods.
- Detect transaction cycles and potential circular fund movements.
- Trace funds across multiple transaction hops.
- Identify influential accounts using PageRank and betweenness centrality.
- Discover connected communities using Louvain clustering.

### 03 · Multi-Method Fraud Detection
- Structuring and transaction splitting patterns.
- Unusual transaction velocity.
- Pass-through and rapid fund movement.
- Round-trip transaction cycles.
- Shared-device and shared-IP indicators.
- Isolation Forest-based anomaly detection.
- Configurable detection thresholds.
- Evidence-backed alert explanations linked to triggering transactions.

### 04 · Explainable Risk Intelligence
- Heuristic risk scoring for suspicious transactions and entities.
- Detection-specific contributing factors.
- Transaction-level supporting evidence.
- Transparent explanations for generated alerts.
- Clear distinction between risk scores and actual fraud probabilities.
- Detection capability reporting based on available dataset fields.

### 05 · Interactive Investigation Workspace
- Explore transaction networks through an interactive graph canvas.
- Select and inspect connected accounts.
- Expand graph neighbourhoods.
- Trace multi-hop transaction paths.
- Investigate suspicious transaction relationships.
- Save relevant graph findings as case evidence.

### 06 · Alert & Case Management
- Centralized suspicious-activity alert management.
- Duplicate alert suppression.
- Convert alerts into investigation cases.
- Assign investigation priorities and statuses.
- Add investigation notes and evidence.
- Maintain case history and validated status transitions.
- Enforce role-based restrictions on case resolution and closure.

### 07 · Financial Crime Copilot
- Local, rule-based investigation assistant.
- Answers questions using stored platform data.
- Supports investigation-oriented queries.
- No external LLM dependency.
- No unrestricted AI-generated SQL or Cypher execution.

### 08 · Investigation Reporting
Generate investigation reports in:
- PDF
- JSON
- CSV

Reports support structured investigation information and evidence-based findings.

---

## Architecture & Technology

| Layer | Technology |
|---|---|
| Application | Python |
| Server | Python standard-library WSGI |
| Data Processing | Pandas / supported Python libraries |
| Graph Intelligence | NetworkX |
| Community Detection | Louvain |
| Anomaly Detection | Scikit-learn Isolation Forest |
| Database | SQLite |
| Authentication | PBKDF2 password hashing and signed expiring tokens |
| Frontend | HTML, CSS, JavaScript |
| Reporting | PDF, JSON, CSV |
| Testing | Python unittest |

**Designed for local execution:** No Node.js, Docker, PostgreSQL, Neo4j, GPU, or external API keys are required for the current implementation.

---

## Security & Access Control

The platform includes foundational security controls for local demonstration and testing:

- Password hashing using PBKDF2.
- Signed, expiring authentication tokens.
- Role-based access control.
- Three built-in roles: Analyst, Senior Investigator, and Admin.
- Restricted case-resolution permissions for analysts.
- Admin-only audit-log access.
- Parameterized SQL queries.
- Upload validation and file-size restrictions.
- Path-traversal-safe static file serving.

**Security note:** This implementation is intended for local evaluation and controlled demonstrations. It is not yet production-hardened for handling real financial or personally identifiable information.

---

## Installation & Setup

### Prerequisites

- Python 3.10 or later
- Visual Studio Code (recommended)
- Windows PowerShell or a compatible terminal

### 1. Clone the repository

```bash
git clone <your-repository-url>
cd financial-crime-intelligence
```

### 2. Create a virtual environment

```powershell
python -m venv .venv
```

### 3. Activate the environment

```powershell
.venv\Scripts\activate
```

### 4. Install dependencies

```powershell
pip install -r requirements.txt
```

### 5. Configure login passwords

Set the passwords before starting the application:

```powershell
$env:FCIP_ADMIN_PASSWORD="your-admin-password"
$env:FCIP_SENIOR_PASSWORD="your-senior-password"
$env:FCIP_ANALYST_PASSWORD="your-analyst-password"
```

If passwords are not configured, the application generates random passwords and prints them once in the console.

### 6. Start the application

```powershell
python app.py
```

### 7. Open the platform

Navigate to:

**http://127.0.0.1:8000**

Sign in using one of the configured accounts:

| Username | Role |
|---|---|
| `admin` | Administrator |
| `senior` | Senior Investigator |
| `analyst` | Analyst |

### 8. Load the demonstration dataset

Navigate to:

**Data Ingestion → Load Synthetic Demo Data**

The platform loads simulated financial activity and runs the detection workflow.

You can also upload the included dataset:

```text
sample_data/transactions.csv
```

---

## Dataset Compatibility

The platform supports the following upload formats:

| Format | Supported |
|---|---|
| CSV | Yes |
| TXT | Yes |
| JSON | Yes |
| JSONL | Yes |
| XLSX | Yes |
| Parquet | Not implemented |
| XML | Not implemented |
| SQLite | Not implemented |
| ZIP archives | Not implemented |
| Direct database connectors | Not implemented |

Automatic mapping is available for supported transaction fields. Manual mapping can be supplied through the `X-Mapping` request header.

Example:

```http
X-Mapping: {"src":"from_acct","dst":"to_acct","amount":"amt"}
```

The mapping keys identify the platform's expected fields, while the values identify the corresponding uploaded column names.

---

## Testing & Validation

Automated tests are included to validate core platform functionality.

**Current test coverage: 13 automated tests.**

Run the complete test suite:

```powershell
python -m unittest discover -s tests -v
```

The implemented test coverage includes the platform's ingestion, graph intelligence, detection, investigation workflow, security, and application functionality.

The interface has been syntax-checked and its HTML delivery is covered by tests. It has not yet been validated through a full real-browser testing session.

---

## Public Demo Deployment

A restricted public-demo mode is available for controlled demonstrations.

Set:

```powershell
$env:FCIP_DEMO_MODE="1"
```

The application then:
- Automatically signs visitors in as a guest.
- Provides senior-investigator-level access.
- Restricts administrative and audit-log access.
- Loads and analyses synthetic demonstration data.
- Disables visitor uploads.
- Uses a shared demonstration workspace.

**Deployment considerations:**
- Demo data resets when the host restarts the container.
- Visitors share the same demonstration environment.
- Never upload or process real financial data in public demo mode.
- A Dockerfile is included for container-based deployment.
- Render and Hugging Face Spaces (Docker) are potential deployment targets.

Streamlit Community Cloud is not compatible with this application because it is not a Streamlit project.

---

## Known Limitations & Future Roadmap

This is a functional foundational implementation, not the complete enterprise architecture originally envisioned.

The following capabilities are not currently implemented:

- React, TypeScript, and Cytoscape.js frontend.
- FastAPI, SQLAlchemy, and PostgreSQL backend.
- Neo4j persistent graph integration.
- Graph Neural Networks (GCN, GAT, GraphSAGE).
- SHAP-based model explainability.
- Supervised models such as XGBoost and Random Forest.
- DOCX and XLSX investigation reports.
- Parquet, XML, SQLite, ZIP, and direct database ingestion.
- Sanctions, PEP, and adverse-media integrations.
- What-if simulation laboratory.
- Model registry and model-version management.
- Dedicated user-management interface.
- Background job processing.
- Production-grade deployment security and monitoring.

### Planned Enterprise Evolution

The next development phase can extend the platform with:

1. A dedicated React and TypeScript investigation interface.
2. Cytoscape.js-powered advanced graph exploration.
3. Neo4j-based persistent financial relationship intelligence.
4. Graph Neural Network-based entity and network risk detection.
5. SHAP-powered explainability and feature attribution.
6. Advanced cross-dataset entity resolution.
7. Real-time transaction-stream processing.
8. Enterprise identity, access, and governance management.
9. Advanced investigation analytics and automated reporting.
10. Production-grade deployment, monitoring, and security.

These are roadmap items, not claims about existing functionality.

---

## Responsible Use

This platform is an analytical and investigative support system. Its outputs should be treated as indicators requiring human review.

- An anomaly does not establish financial crime.
- A high-risk score is not a probability of fraud.
- Shared identifiers do not independently prove suspicious intent.
- Synthetic examples do not represent real financial-crime incidents.
- Investigation conclusions must be supported by verified evidence and appropriate review.

The platform should not be used as the sole basis for adverse decisions against individuals or organizations.

---

## Project Philosophy

**From isolated transactions to connected financial intelligence.**

The objective is to transform raw financial activity into an explainable investigation environment where analysts can discover relationships, trace suspicious fund movements, understand risk indicators, and manage cases through an evidence-driven workflow.

---

**Designed and Developed by Mohamed Riyaz S**
