# Retail Automated Inventory Reorder Point Optimizer

A full-stack, machine learning-driven inventory optimization application designed to forecast retail store demand and dynamically calculate optimal Reorder Points (ROP) and Safety Stock levels.

## System Overview

- **ML Pipeline (`/ml`)**: Demand forecasting using historical time-series sales data, store parameters, and promotional calendar features.
- **Backend API (`/backend`)**: FastAPI application providing inventory calculation endpoints, store management, and model inference integrations.
- **Frontend UI (`/frontend`)**: Responsive React dashboard for visual demand inspection, safety stock tuning, and automated reorder alerts.
- **Database (`PostgreSQL`)**: Persistent storage for store metadata, inventory input configurations, lead times, and historical forecasts.

## Getting Started

Refer to [PROJECT_CONTEXT.md](./PROJECT_CONTEXT.md) for full architectural guidelines, technology choices, and development constraints.

### Project Structure

```text
retail-inventory-optimizer/
├── ml/             # ML data, preprocessing, training, and model artifacts
├── backend/        # FastAPI application, database models, schemas, services
├── frontend/       # React SPA frontend dashboard
├── docs/           # Documentation and specs
├── PROJECT_CONTEXT.md
├── README.md
├── .env.example
└── docker-compose.yml
```

## License
MIT
