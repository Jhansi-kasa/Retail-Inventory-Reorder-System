# Retail Automated Inventory Reorder Point Optimizer — Project Context

## 1. Executive Overview
The **Retail Automated Inventory Reorder Point Optimizer** is an end-to-end, production-grade Machine Learning and Web Application system. It combines time-series demand forecasting with safety stock and reorder point (ROP) calculations to assist retail store managers and supply chain planners in optimizing stock levels, preventing stockouts, and reducing holding costs.

---

## 2. Core Architecture & Technology Stack

```
                                  ┌─────────────────────────────┐
                                  │      React + Vite Frontend  │
                                  │  (Recharts, Tailwind CSS)   │
                                  └──────────────┬──────────────┘
                                                 │ REST API (Axios)
                                                 ▼
                                  ┌─────────────────────────────┐
                                  │       FastAPI Backend       │
                                  │   (SQLAlchemy, Pydantic)    │
                                  └──────┬───────────────┬──────┘
                                         │               │
                                 Read /  │               │ ML Inference
                                 Write   ▼               ▼ (Joblib)
                         ┌──────────────────┐  ┌──────────────────┐
                         │ PostgreSQL DB    │  │  ML Model Engine │
                         │ (Stores, Config, │  │ (XGBoost/LightGBM│
                         │  Inventory Params│  │  Scikit-Learn)   │
                         └──────────────────┘  └──────────────────┘
```

### Technology Breakdown
- **ML Engine (`/ml`)**: Python 3.10+, Pandas, NumPy, Scikit-learn, XGBoost / LightGBM, Joblib, PyTest.
- **Backend Service (`/backend`)**: FastAPI, Pydantic v2, SQLAlchemy 2.0, PostgreSQL, Uvicorn, PyTest.
- **Frontend Dashboard (`/frontend`)**: React 18+, Vite, Tailwind CSS, Recharts, Axios.
- **Database (`/backend` / Docker)**: PostgreSQL 15+.
- **Infrastructure & Containerization**: Docker, Docker Compose, `.env` configuration management.

---

## 3. Directory Layout & Subproject Boundaries

```text
retail-inventory-optimizer/
├── ml/                      # Machine Learning Subproject (Independent Python package/env)
│   ├── data/raw/            # Raw Rossmann dataset files (git-ignored)
│   ├── data/processed/      # Cleaned and feature-engineered datasets
│   ├── notebooks/           # Exploratory Data Analysis & Prototyping
│   ├── src/                 # Reusable ML pipeline packages (preprocessing, training, evaluation, inference)
│   ├── tests/               # Unit and integration tests for ML logic
│   └── models/              # Serialized model artifacts (.joblib / .json)
├── backend/                 # FastAPI Service Subproject (Independent Python package/env)
│   ├── app/
│   │   ├── api/             # API route handlers & endpoints
│   │   ├── core/            # Config, security, DB session setup
│   │   ├── models/          # SQLAlchemy ORM Database Models
│   │   ├── schemas/         # Pydantic Schemas / Request & Response DTOs
│   │   └── services/        # Business logic & ML inference service adapters
│   └── tests/               # Backend API and service tests
├── frontend/                # React UI Single Page Application (Independent Node package)
├── docs/                    # Architecture diagrams, API specs, deployment guides
├── PROJECT_CONTEXT.md       # Primary project context & operational guidelines
├── README.md                # Project overview and setup documentation
├── .env.example             # Template environment variables
└── docker-compose.yml       # Multi-container local deployment configuration
```

---

## 4. Critical Dataset Constraint & Application Design Rule

> [!IMPORTANT]
> **Dataset Limitation (Rossmann Store Sales)**:
> The Rossmann dataset provides historical daily sales, store customer counts, promotions, store types, assortments, state holidays, school holidays, and competitor distance/open dates.
> 
> **It does NOT provide**:
> 1. Current inventory levels
> 2. Supplier lead time (days)
> 3. Stockout event history
> 4. Historical reorder quantities
> 
> **Architecture Requirement**:
> - Inventory levels, Lead Time ($L$), and Service Level Z-score ($Z$) MUST be treated strictly as **application-level inputs and configurations**, managed via backend database settings and frontend user controls.
> - Under **no circumstances** should inventory, lead times, or stockout events be fabricated into the dataset or hardcoded as synthetic model outputs.

### Reorder Point (ROP) Calculation Formula
The backend inventory service calculates ROP dynamically using forecasted demand ($\hat{d}$) and configured parameters:
$$\text{Reorder Point (ROP)} = d_{\text{lead}} + \text{Safety Stock}$$
$$\text{Where } d_{\text{lead}} = \text{Forecasted Daily Demand} \times \text{Lead Time (days)}$$
$$\text{Safety Stock} = Z \times \sigma_{\text{demand}} \times \sqrt{\text{Lead Time}}$$

---

## 5. Engineering & Development Rules

1. **Incremental Execution**: Build component by component. Do not attempt monolithic end-to-end implementation in a single pass.
2. **Subproject Isolation**: Keep `/ml`, `/backend`, and `/frontend` cleanly separated with independent dependency manifests (`requirements.txt`, `pyproject.toml`, `package.json`).
3. **No Mocks or Fake Metrics**: Never generate synthetic predictions, fake evaluation metrics (e.g., RMSE/MAE), or mock API responses disguised as real model outcomes.
4. **Data Leakage Prevention**:
   - Strictly apply time-based splits for validation and test sets.
   - Fit feature scaling, encodings, and aggregations strictly on training time windows before applying to validation/test sets.
5. **Architectural Simplicity**: Maintain clear, readable, standard Python/JS code. Avoid over-engineering, unnecessary microservices, or superfluous dependencies.
6. **Preserve Working Code**: Inspect existing code before modification; do not break functional features.
7. **Testing Discipline**: Write tests for essential business logic, model pipeline transformations, API contracts, and inventory math.
8. **Plan Before Major Changes**: Document architectural proposals and gain alignment prior to major structural alterations.
