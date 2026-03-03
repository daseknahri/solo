# Phase 01 - Project Setup and Architecture Skeleton

## Objective
Create a production-ready baseline for backend, frontend, infra, and CI.

## TODO
- [ ] Initialize monorepo structure: `backend/`, `frontend/`, `infra/`, `docs/`.
- [ ] Configure backend FastAPI app with health check endpoint.
- [ ] Configure frontend React + TypeScript app shell with routing.
- [ ] Set up PostgreSQL connection and migration tool.
- [ ] Add Redis and Celery worker skeleton.
- [ ] Add S3-compatible storage client abstraction.
- [ ] Implement auth skeleton (owner + teacher access model).
- [ ] Add logging, request IDs, and error middleware.
- [ ] Add `.env.example` files for backend/frontend/worker.
- [ ] Set up CI pipeline: lint, test, build.
- [ ] Add containerization (`docker-compose`) for local run.

## Deliverables
- Running local stack with frontend + backend + db + worker.
- CI checks running on push.
- Basic auth and owner/teacher access scaffolding.

## Exit Tests
- [ ] `docker-compose up` runs all services.
- [ ] Frontend can call backend health endpoint.
- [ ] CI passes with no skipped mandatory steps.
