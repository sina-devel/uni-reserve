# UniReserve: University GPU Reservation System

Advanced Software Engineering Lab project ([advseproject.space-z.ai](https://advseproject.space-z.ai)).
UniReserve lets students and staff reserve GPUs on shared university GPU nodes. It has approval workflows for restricted nodes, fair-use quotas in GPU-hours, claim / no-show handling and a hard guarantee against double booking. It is our instance of the course reference system (*CampusFlow* in the lab slides).

> **Scope (since Mission 01, requirements v0.2):** GPU reservation only. Rooms and lab equipment are out of scope, but the domain model keeps a resource `type` so they can return without a redesign. See [`docs/requirements.md`](docs/requirements.md) §0.

Stack (per course): FastAPI · PostgreSQL · Redis · Docker / Kubernetes. RabbitMQ is added in Mission 08 (until then notifications go through an outbox table in PostgreSQL, see ADR-001).

## Mission status

| Mission | Title | Status |
|---------|-------|--------|
| 00 | Specify Before You Build | ✅ specification v0.1, updated to v0.2 in M01 (AI spec review exercise pending) |
| 01 | Architecture Under Pressure | 🚧 drafts ready for team review; AI architecture review pending |
| 02–14 | … | ⏳ |

## Mission 01 deliverables

| Deliverable | Content | Status |
|-------------|---------|--------|
| [`docs/requirements.md`](docs/requirements.md) | **v0.2**: GPU-only scope, GPU-hour quotas, claim semantics, resolved open questions, architecturally significant requirements ASR-1…9 | Draft |
| [`research/quality-attributes.md`](research/quality-attributes.md) | Quality attribute ranking, utility tree, new/revised scenarios (QAS-1, 2b, 4, 8b, 10–13), trade-offs T-1…T-6, risks, hypotheses H5–H7 | Draft |
| [`docs/architecture.md`](docs/architecture.md) | C4 context / container / component views, operation → module routing, runtime flows, data and deployment views, evolution roadmap | Draft |
| [`docs/adr/ADR-001.md`](docs/adr/ADR-001.md) | Architecture style: **modular monolith** (alternatives, consequences, validation, revisit triggers) | Proposed |
| [`diagrams/architecture_001.svg`](diagrams/architecture_001.svg) | C4 container view (+ [`context.svg`](diagrams/context.svg)) | Draft |
| [`diagrams/workspace.dsl`](diagrams/workspace.dsl) | Structurizr DSL source for all C4 views | Draft |
| [`docs/agentic/m01-ai-architecture-review.md`](docs/agentic/m01-ai-architecture-review.md) | Agentic SE challenge: AI architecture proposal at spec levels L0/L3, critique rubric, experiment E-1 | Template; **runs pending** |
| `research/hypotheses.md` | H1–H7 tracked over the semester | To do |

Planned next: ADR-002 (INV-1 concurrency control), ADR-003 (availability read path), acceptance-criteria v0.2, OpenAPI 0.2.0.

## Mission 00 deliverables

| Deliverable | Content |
|-------------|---------|
| [`docs/requirements.md`](docs/requirements.md) | Problem framing, stakeholders, glossary, functional & non-functional requirements, invariants summary, assumptions / open questions (now v0.2, see above) |
| [`docs/acceptance-criteria.md`](docs/acceptance-criteria.md) | 16 user stories with Gherkin acceptance criteria (v0.2 update pending: GPU-only scenarios) |
| [`docs/specifications/openapi.yaml`](docs/specifications/openapi.yaml) | OpenAPI 3.1 contract (validated with `openapi-spec-validator`) |
| [`docs/specifications/business-rules.md`](docs/specifications/business-rules.md) | Booking state machine, invariants INV-1…7, business rules BR-1…10, error codes, domain model |
| [`docs/specifications/quality-attribute-scenarios.md`](docs/specifications/quality-attribute-scenarios.md) | Nine 6-part quality attribute scenarios |
| [`docs/specifications/ai-spec-review.md`](docs/specifications/ai-spec-review.md) | Agentic SE challenge: vague prompt + review worksheet |
| [`docs/traceability-matrix.md`](docs/traceability-matrix.md) | Requirement → story/AC → API → design → code → test |
| [`research/research-question.md`](research/research-question.md) | Research question, hypotheses, variables, method |

## Agentic SE log

Every mission records what was delegated to AI, with which inputs and constraints, what came out, what was wrong, how it was validated and what was decided (Agentic Engineering Loop). Documents drafted with AI assistance say so in their *Document history* table, together with the human reviewer.

| Mission | Log |
|---------|-----|
| 00 | [`docs/specifications/ai-spec-review.md`](docs/specifications/ai-spec-review.md) |
| 01 | [`docs/agentic/m01-ai-architecture-review.md`](docs/agentic/m01-ai-architecture-review.md) |

## Repository layout (target)

```
docs/
├── requirements.md, acceptance-criteria.md, traceability-matrix.md
├── quality-attributes.md        quality attribute priorities, utility tree, trade-offs
├── architecture.md              architecture description (C4, runtime, data, deployment)
├── adr/                         architecture decision records (ADR-001 …)
├── agentic/                     Agentic SE review logs per mission
└── specifications/              OpenAPI, business rules, quality attribute scenarios
services/        domain modules: platform, identity, catalog, policy, booking, audit, notification, reporting
app/             composition root (FastAPI app)
workers/         scheduled / async jobs (expiry, no-show, auto-complete, reminders, outbox, invariant checker)
gateway/         API gateway (Mission 05)
tests/           unit, integration, api, acceptance, property, contract, load, fault
infrastructure/  docker, kubernetes, monitoring
performance/     baseline, scaled, reports
research/        Engineering Research Notebook (raw-data/, hypotheses.md, experimental-design.md)
diagrams/        workspace.dsl (Structurizr), exported SVGs
```

## Validate the API spec

```bash
nix shell nixpkgs#python3Packages.openapi-spec-validator \
  --command openapi-spec-validator docs/specifications/openapi.yaml
# or: pip install openapi-spec-validator
```

## Render the architecture diagrams

The C4 model is maintained as code in [`diagrams/workspace.dsl`](diagrams/workspace.dsl). Re-export the SVGs whenever the model changes.

```bash
docker run -it --rm -p 8080:8080 \
  -v "$PWD/diagrams:/usr/local/structurizr" structurizr/lite
# open http://localhost:8080, then export the "Containers" view as diagrams/architecture_001.svg
# and the "SystemContext" view as diagrams/context.svg
```
