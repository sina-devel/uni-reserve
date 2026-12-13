# UniReserve: University Resource Booking System

Advanced Software Engineering Lab project ([advseproject.space-z.ai](https://advseproject.space-z.ai)).
UniReserve lets students and staff book shared university resources: lab equipment, compute / GPU servers and rooms. It has approval workflows, fair-use quotas, check-in / no-show handling and a hard guarantee against double booking.

Stack (per course): FastAPI · PostgreSQL · Redis · RabbitMQ · Docker / Kubernetes.

## Mission status

| Mission | Title | Status |
|---------|-------|--------|
| 00 | Specify Before You Build | ✅ specification v0.1 (AI review exercise pending) |
| 01 | Architecture Under Pressure | ⏳ |
| 02–14 | … | ⏳ |

## Mission 00 deliverables

| Deliverable | Content |
|-------------|---------|
| [`docs/requirements.md`](docs/requirements.md) | Problem framing, stakeholders, glossary, functional & non-functional requirements, invariants summary, assumptions / open questions |
| [`docs/acceptance-criteria.md`](docs/acceptance-criteria.md) | 16 user stories with Gherkin acceptance criteria |
| [`docs/specifications/openapi.yaml`](docs/specifications/openapi.yaml) | OpenAPI 3.1 contract (validated with `openapi-spec-validator`) |
| [`docs/specifications/business-rules.md`](docs/specifications/business-rules.md) | Booking state machine, invariants INV-1…7, business rules BR-1…10, error codes, domain model |
| [`docs/specifications/quality-attribute-scenarios.md`](docs/specifications/quality-attribute-scenarios.md) | Nine 6-part quality attribute scenarios |
| [`docs/specifications/ai-spec-review.md`](docs/specifications/ai-spec-review.md) | Agentic SE challenge: vague prompt + review worksheet |
| [`docs/traceability-matrix.md`](docs/traceability-matrix.md) | Requirement → story/AC → API → design → code → test |
| [`research/research-question.md`](research/research-question.md) | Research question, hypotheses, variables, method |

## Repository layout (target)

```
docs/            requirements, specifications, ADRs, architecture
services/        domain modules (identity, catalog, booking, policy, notification, reporting, audit)
workers/         scheduled / async jobs (expiry, no-show, reminders)
gateway/
tests/           unit, integration, api, acceptance, property, contract, load, fault
infrastructure/  docker, kubernetes, monitoring
performance/     baseline, scaled, reports
research/        Engineering Research Notebook
diagrams/
```

## Validate the API spec

```bash
nix shell nixpkgs#python3Packages.openapi-spec-validator \
  --command openapi-spec-validator docs/specifications/openapi.yaml
# or: pip install openapi-spec-validator
```
