# UniReserve: Architecture

> Mission 01 (*Architecture Under Pressure*) · Version 0.1 · Status: Draft for team review · Last updated: 2026-12-14
> Scope: GPU reservation only ([`requirements.md`](requirements.md) v0.2)

This document describes the initial architecture of UniReserve and why it looks the way it does. Every element is traced back to a quality attribute scenario (QAS), an architecturally significant requirement (ASR) or an acceptance criterion (AC). It is the reference for all later missions and is evaluated with ATAM in Mission 13.

| Read this together with | For |
|-------------------------|-----|
| [`requirements.md`](requirements.md) §8 | ASR-1…ASR-9 |
| [`quality-attributes.md`](../research/quality-attributes.md) | Priorities, utility tree, trade-offs T-1…T-6, risks R-1…R-5 |
| [`adr/ADR-001.md`](adr/ADR-001.md) | Architecture style: modular monolith |
| [`specifications/business-rules.md`](specifications/business-rules.md) | State machine, invariants, validation order |
| [`../diagrams/workspace.dsl`](../diagrams/workspace.dsl) | C4 model source (Structurizr DSL) |

---

## 1. Architectural drivers (summary)

| Driver | Source | What it demands |
|--------|--------|-----------------|
| **K-1 Consistency** (never traded) | INV-1…7, QAS-3, QAS-10 | Every booking decision is made against committed data in one database transaction, serialised per GPU node |
| **K-2 Security & privacy** (never traded) | NFR-SEC-1, NFR-PRIV-1, QAS-7 | Server-side, deny-by-default authorisation; anonymous availability |
| **1 Availability at peak** | QAS-10, QAS-2b, QAS-5, QAS-6 | Hot nodes and failing dependencies (mail) must not take the system down |
| **2 Read performance** | QAS-1 | Fast availability view and GPU search (~20:1 read:write) |
| **3 Modifiability** | QAS-8, QAS-8b | New policy rules and resource types without touching the booking core |
| **4 Observability** | QAS-9 | Correlation IDs, RED metrics, invariant checker from the start |
| **5 Scalability** | QAS-4 | Stateless API that scales horizontally; booking core unchanged |

**Main pressure:** with the GPU scope, users grow ~1,000× but GPUs only ~40×. The architecture is under pressure from **many concurrent writes on few database rows** (popular nodes at slot release), not from data volume ([`quality-attributes.md`](../research/quality-attributes.md) §1).

**Constraints:** course stack (FastAPI, PostgreSQL, Redis; RabbitMQ only from Mission 08; Docker → Kubernetes), one `docker compose up` (NFR-PORT-1), small team, one semester.

---

## 2. Relation to the course reference architecture

The Mission 01 brief starts from *Student → Web Application → FastAPI → PostgreSQL + Redis*: "simple, but extensible". UniReserve keeps that shape and adds only what the requirements force:

| Element | Course diagram | UniReserve | Why |
|---------|:-:|:-:|-----|
| Web client | ✓ | ✓ (thin) | UI is outside course scope (NFR-USAB-1); Swagger UI is enough in M02 |
| FastAPI | ✓ | ✓ modular monolith | ADR-001 |
| PostgreSQL | ✓ | ✓ | Single source of truth for all invariants (K-1) |
| Redis | ✓ | ✓ **planned / optional** | Hypothesis H6: not needed at faculty stage. Decided by measurement (ADR-003) |
| Worker | — | **added** | Time-driven transitions (ASR-7) and outbox delivery (ASR-6) cannot run inside a request |
| University SSO, Mail | — | **external** | FR-AUTH-1, FR-NOT-1 |

---

## 3. Context view (C4 Level 1)

![UniReserve system context](../diagrams/context.svg)

| Actor / system | Interaction | Requirements |
|----------------|-------------|--------------|
| Student / Staff | Search GPU nodes, view availability, book, cancel, claim, release, view quota | FR-RES-2, FR-AVL-*, FR-BKG-*, FR-USE-*, FR-POL-3 |
| Resource Manager | Manage nodes and policies, quotas, certifications, approve/reject, audit, reports | FR-RES-1/3, FR-APR-*, FR-POL-1/2, FR-AUD-2, FR-REP-* |
| Cluster Operator (`TECHNICIAN`) | Maintenance blocks; claim/release on behalf of users | FR-MNT-*, FR-USE-1 |
| University SSO (OIDC) | Authenticates users; department and base role come from token claims | FR-AUTH-1, FR-AUTH-2 |
| University Mail (SMTP) | Delivers notifications; may be down without affecting bookings | FR-NOT-*, QAS-6 |

**Out of scope:** UniReserve does not provision anything on GPU nodes (no Slurm/Kubernetes jobs, SSH accounts or blocking of unbooked use; OQ-7).

---

## 4. Container view (C4 Level 2)

![UniReserve container view](../diagrams/architecture_001.svg)

| Container | Technology | Responsibility | State | Scaling | Supports |
|-----------|------------|----------------|-------|---------|----------|
| **Web Client** | Browser SPA; Swagger UI in M02 | UI; OIDC sign-in (authorization code + PKCE); sends bearer token | None on server | Static files / CDN | NFR-USAB-1 |
| **API** | Python 3.12, FastAPI, Uvicorn | All HTTP endpoints of `openapi.yaml`; validation; booking transactions | **Stateless**: no sessions or caches in memory | Horizontal from M07 (behind a load balancer) | ASR-1, 3, 4, 5, 8 |
| **Worker** | Python 3.12, same image as API, different entry point | Expiry, no-show, auto-complete, reminders, outbox delivery, invariant checker | Stateless; work claimed from DB | 1 replica in M02, ≥ 2 from M07 (`SKIP LOCKED`) | ASR-6, 7, 9; QAS-6, 9, 11 |
| **Database** | PostgreSQL 16 (+ `btree_gist`) | Bookings, catalogue, policy, audit, outbox, idempotency keys; constraints and locks | All persistent state | Single primary until M10; replicas for reads/failover later | K-1, ASR-1, 4 |
| **Cache** *(planned)* | Redis 7 | Availability cache, TTL ≤ 5 s, invalidated after commit | Disposable; can be flushed anytime | Single node; Sentinel in M10 | QAS-1 (if H6 fails) |

**Container rules:**

1. **The database decides.** A booking decision is never made from the cache or from in-memory data (§3.3 in `quality-attributes.md`).
2. **The API and the worker communicate only through the database** (outbox table, booking states). Neither calls the other directly. This keeps both independently restartable and replicable.
3. **The cache is optional.** The system must behave correctly with Redis stopped. Only latency may change.

---

## 5. Component view of the API (C4 Level 3)

The modules, their responsibilities and the enforced dependency rules are defined in [ADR-001 §3](adr/ADR-001.md). Summary:

```
identity ◄── catalog ◄── policy ◄── booking ──► audit
                                       │
                                       └──────► notification
reporting ──► (read-only views)        all modules ──► platform
```

### 5.1 Code layout

```
services/
├── platform/        db session, clock (QAS-13), errors (RFC 9457), correlation-ID middleware, config
├── identity/        api.py (public interface) · routes.py · claims.py · roles.py · authz.py
├── catalog/         api.py · routes.py · models.py · search.py
├── policy/          api.py · routes.py · validators/ · quota.py · certifications.py · strikes.py · ports.py (UsageReader)
├── booking/         api.py · routes.py · service.py · state_machine.py · availability.py · approval.py
│                    usage.py · maintenance.py · resources.py (retire, capacity) · idempotency.py · usage_reader.py
├── audit/           api.py · models.py
├── notification/    api.py · outbox.py · templates/ · sender.py
└── reporting/       api.py · routes.py · views.sql
app/main.py          composition root: builds the FastAPI app, includes routers, wires ports
workers/             main.py (scheduler) · expire_pending.py · mark_no_show.py · auto_complete.py
                     reminders.py · deliver_outbox.py · invariant_checker.py
```

- `<module>/api.py` is the only file other modules may import (import-linter contract, ADR-001 rule 1).
- `<module>/routes.py` holds the FastAPI routers. The traceability matrix currently names `services/*/api.py` for routers; update it to `routes.py`.
- `app/main.py` is the only place that knows all modules. It wires `booking.usage_reader` into `policy`'s `UsageReader` port.

### 5.2 Operation → module routing

| Operation(s) (`operationId`) | Module | Note |
|------------------------------|--------|------|
| `getHealth` | platform | Liveness / readiness |
| `getCurrentUser` | identity | |
| `listResources`, `getResource`, `createResource` | catalog | |
| `updateResource` | **booking** | Delegates descriptive changes to `catalog`; a capacity decrease is checked under the node lock (`CAPACITY_BELOW_COMMITTED`, AC-13.4). ADR-001 rule 4 |
| `retireResource` | **booking** | Cancels future active bookings under the node lock (AC-13.3) |
| `getResourceAvailability`, `searchAvailability` | booking | Search asks `catalog` for nodes of the GPU class, then computes remaining GPUs |
| `listMaintenanceBlocks`, `createMaintenanceBlock` | booking | Under the node lock (INV-2) |
| `createBooking`, `listBookings`, `getBooking`, `rescheduleBooking`, `cancelBooking`, `checkInBooking`, `checkOutBooking` | booking | |
| `getApprovalQueue`, `approveBooking`, `rejectBooking` | booking (approval) | |
| `getBookingAudit` | booking → audit | `booking` checks that the caller may see the booking (404 otherwise, AC-15.3), then reads `audit` |
| `getMyQuota`, `listQuotaRules`, `replaceQuotaRules`, `*Certification*` | policy | |
| `getUtilizationReport` | reporting | |

---

## 6. Runtime views

### 6.1 Create a booking (`POST /bookings`), the critical path

The concurrency mechanism is **proposed** here and decided in ADR-002 ([`quality-attributes.md`](../research/quality-attributes.md) T-1, T-6, QAS-10). The validation order follows [`business-rules.md`](specifications/business-rules.md) §3 so that error codes stay deterministic.

```mermaid
sequenceDiagram
    autonumber
    actor U as User (Web Client)
    participant API as API (booking)
    participant POL as policy
    participant DB as PostgreSQL
    U->>API: POST /bookings (Bearer token, Idempotency-Key)
    API->>API: authenticate JWT, authorise (identity)
    API->>DB: look up (userId, Idempotency-Key)
    alt key already used
        API-->>U: stored response (same body) or 422 IDEMPOTENCY_KEY_REUSED
    end
    API->>POL: INV-3, BR-7, BR-6, BR-4, BR-3, BR-1, BR-2, BR-8 (no lock)
    API->>DB: pre-check BR-5, INV-4, INV-2, INV-1 on committed data (no lock)
    alt pre-check fails
        API-->>U: 409 / 422 with code (fast-fail)
    end
    API->>DB: BEGIN, lock user, lock node row (FOR UPDATE)
    API->>DB: re-check BR-7, BR-5, INV-4, INV-2, INV-1
    API->>DB: INSERT idempotency key, booking, audit entry, outbox message
    API->>DB: COMMIT
    API-->>U: 201 CONFIRMED or PENDING
```

| Phase | What happens | Why |
|-------|--------------|-----|
| 1. Authenticate, authorise | JWT signature (cached JWKS), `iss`, `aud`, `exp`; `identity.authorize()` | K-2, FR-AUTH-4 |
| 2. Idempotency look-up | Same key + same body hash → stored response; different body → `422` | INV-6, AC-4.1, AC-4.2 |
| 3. Lock-free validation | Cheap, user-specific rules first | Keeps lock hold time short (sensitivity point S-1) |
| 4. **Fast-fail pre-check** | Same checks as phase 6 on committed data, without a lock | QAS-10: most requests at a full node are rejected without waiting for the lock. A stale read can only cause a false *rejection*, never a false *confirmation* |
| 5. Locks | Per-user lock, then node row via `catalog.lock_resource()`. **Fixed order: user → node** (prevents deadlocks) | INV-1 across instances (ASR-1); quota across nodes (QAS-12) |
| 6. Re-check under lock | Node status (a retire may have happened), GPU-hours, own overlap, maintenance, capacity | Authoritative decision |
| 7. Writes, one transaction | Idempotency row, booking, audit entry (`audit.record`), outbox message (`notification.enqueue`) | ASR-4, INV-7, FR-NOT-4 |
| 8. After commit | Invalidate the availability cache entry for the node (if ADR-003 adds Redis) | QAS-1 freshness ≤ 5 s |

Timeouts: `lock_timeout` and `statement_timeout` are set per transaction. A lock timeout returns `503` + `Retry-After`, never an unhandled `5xx` (QAS-3, S-4).

### 6.2 Race for the last GPU (QAS-3, AC-5.1)

Node `GPU-01`, 7 of 8 GPUs booked; 200 concurrent requests for 1 GPU, spread over 2+ API instances.

1. Most requests pass phase 4 (capacity looks free) and queue on the node row lock in PostgreSQL. The lock is shared by all API instances, because it is in the database.
2. The first request to get the lock re-checks (7 + 1 ≤ 8), inserts and commits → `201`.
3. Each following request gets the lock, re-checks (8 + 1 > 8) → `409 CAPACITY_EXCEEDED`.
4. Requests arriving after the commit fail already at phase 4, without the lock.

Result: exactly one `201`, 199 × `409`, no `5xx`. This is test `tests/load/race_last_unit.py` (M02, 50 runs).

### 6.3 Approve a request (AC-7.1, AC-7.4)

`BEGIN` → lock the booking row → state must be `PENDING` (else `409 INVALID_STATE_TRANSITION`) → re-check BR-3, BR-4, BR-7 → `PENDING → CONFIRMED` + audit + outbox → `COMMIT`. No node lock is needed, because a pending booking already holds its GPUs (OQ-1). A concurrent retire also locks the booking rows it cancels, so the two serialise.

### 6.4 No-show (worker; AC-10.3, QAS-11)

Every minute: select `CONFIRMED` bookings with `start + 15 min < now()` using `FOR UPDATE SKIP LOCKED LIMIT 100`. For each one, in its own transaction: `CONFIRMED → NO_SHOW`, add a strike (`policy.add_strike`), audit, outbox, and suspend the user if this is the third strike in 30 days (BR-10). With 2 worker replicas, `SKIP LOCKED` ensures that each booking is processed exactly once. The state guard (`WHERE state = 'CONFIRMED'`) makes a retry harmless. Expiry, auto-complete and reminders follow the same pattern.

### 6.5 Mail service down (QAS-6, AC-14.2)

The booking commits with its outbox row. The SMTP outage is noticed only by the worker's `deliver_outbox` job: on failure it sets `attempts + 1` and `next_attempt_at` with exponential back-off (capped at 1 min, so delivery happens ≤ 5 min after recovery). Booking latency is unaffected. Delivery is at-least-once; each message has a unique `message_id` header so duplicates can be counted (QAS-6 allows ≤ 1 %).

---

## 7. Data view

Each module owns its tables (ADR-001 rule 6). Only the module's own code reads or writes them.

| Module | Tables |
|--------|--------|
| identity | `departments`, `users`, `scoped_roles` |
| catalog | `resources` (capacity, status, `version`, policy columns, `gpu_model`, `gpu_memory_gb`), `certification_types` |
| policy | `certifications`, `quota_rules` (`gpu_hours_per_week`), `strikes` |
| booking | `bookings`, `maintenance_blocks`, `idempotency_keys` |
| audit | `audit_entries` |
| notification | `outbox` |
| reporting | views only (`v_utilisation_monthly`, …) |

### 7.1 Where each invariant is enforced

| Invariant | Database | Application | Test (planned) |
|-----------|----------|-------------|----------------|
| INV-1 capacity | — (cross-row sum, not expressible as a constraint) | Node row lock + re-check (§6.1, ADR-002) | Property test, race test, invariant checker job |
| INV-2 maintenance | — | Node row lock: booking and maintenance both take it | `tests/property/test_inv2_maintenance.py` |
| INV-3 well-formed | `CHECK (start_at < end_at)`, 15-min alignment, `quantity >= 1`, `end_at - start_at <= '14 days'` | `quantity <= capacity` under lock | `tests/unit/booking/test_interval.py` |
| INV-4 no self-overlap | `EXCLUDE USING gist (user_id WITH =, resource_id WITH =, tstzrange(start_at, end_at, '[)') WITH &&) WHERE (state IN ('PENDING','CONFIRMED','CHECKED_IN'))` | Pre-check for a clean error code | `tests/unit/policy/test_self_overlap.py` |
| INV-5 legal transitions | Optional trigger rejecting updates of terminal rows (decide in M02) | `state_machine.py` is the only code that changes `state` | `tests/property/test_state_machine.py` |
| INV-6 idempotency | `UNIQUE (user_id, idempotency_key)` | Body hash comparison | `tests/integration/test_idempotency.py` |
| INV-7 audit | App DB role has `INSERT, SELECT` only on `audit_entries`; purge runs with a separate role | `audit.record()` inside the caller's transaction | `tests/integration/test_audit_complete.py` |

### 7.2 Key indexes

- `bookings`: GiST on `(resource_id, tstzrange(start_at, end_at))` for overlap and availability (QAS-1, QAS-2); B-tree on `(state, start_at)` for worker jobs; `(user_id, start_at)` for quota and "my bookings".
- `outbox`: partial index on `next_attempt_at WHERE sent_at IS NULL`.
- All timestamps are `timestamptz` in UTC (NFR-TIME-1).

---

## 8. Deployment view

### 8.1 Local / Mission 02 (`docker compose up`, NFR-PORT-1)

| Service | Image | Purpose |
|---------|-------|---------|
| `api` | `unireserve:<git-sha>` (`uvicorn app.main:app`) | API, port 8000 |
| `worker` | same image (`python -m workers.main`) | Background jobs |
| `postgres` | `postgres:16` | Database; migrations with Alembic on start |
| `redis` | `redis:7` (compose profile `cache`, off by default) | Only if ADR-003 / H6 requires it |
| `keycloak` | `quay.io/keycloak/keycloak` | Fake university SSO with test users (alice, bob, maria, carl) matching the Gherkin background |
| `mailpit` | `axllent/mailpit` | Fake SMTP; tests read sent mails through its API |

### 8.2 Target (Kubernetes, M05 → M10)

`api` Deployment with HPA behind an Ingress (M07) · `worker` Deployment with ≥ 2 replicas (M07) · PostgreSQL with streaming replication and automated failover (M10, e.g. CloudNativePG) · RabbitMQ (M08) · API gateway (M05) · Prometheus, Grafana, Loki, OpenTelemetry collector (M11). The `deployment` view in `workspace.dsl` covers the local environment only; add a Kubernetes environment when it exists.

---

## 9. Cross-cutting concepts

| Concept | Decision | Supports |
|---------|----------|----------|
| **Authentication** | No separate auth service. The external SSO authenticates; the API only **validates** JWTs (signature via cached JWKS, `iss`, `aud`, `exp`) in `identity`. The course brief asks this explicitly: a separate service would add a network hop to every request without any requirement that needs it. In M05 the gateway may take over token validation. | FR-AUTH-1, NFR-SEC-1 |
| **Authorisation** | `identity.authorize(user, action, department)` used as a FastAPI dependency on every route; deny by default; other users' bookings return `404` (not `403`) | FR-AUTH-4, NFR-PRIV-1, QAS-7 |
| **Errors** | RFC 9457 Problem Details with `code` and `correlationId`; one exception → problem mapper in `platform` | FR-BKG-2, `openapi.yaml` |
| **Time** | One injectable clock (`platform.clock`); no direct `datetime.now()` elsewhere (static check); UTC everywhere | QAS-13, NFR-TIME-1 |
| **Transactions** | One transaction per command. Locks, audit and outbox inside; network calls (SMTP, IdP) never inside a transaction | K-1, S-1 |
| **Observability** | `X-Correlation-ID` middleware (generate if missing, return in header and in Problem bodies); structured JSON logs; Prometheus `/metrics` with RED per route; invariant checker in the worker every minute exporting `invariant_violations_total` (alert in M11) | NFR-OBS-1, QAS-9 |
| **Configuration** | Environment variables (12-factor); no secrets in the image | NFR-PORT-1 |
| **Connection pools** | Separate pools for booking writes and reads (bulkhead), sized with S-3/S-4; decided together with ADR-002 | QAS-2b, R-1 |

---

## 10. Quality attribute coverage

| Scenario | Tactic | Where | Decided in | Verified in |
|----------|--------|-------|------------|-------------|
| QAS-3 race for last GPU | Per-node row lock + re-check | booking, DB | ADR-002 (planned) | M02 race test |
| QAS-10 Monday release | Fast-fail pre-check, `lock_timeout` | booking | ADR-002 | M06 spike test (H7) |
| QAS-2b hot nodes | Short transactions, bulkhead pools | API, DB | ADR-002 | M06 |
| QAS-12 quota under parallel requests | Per-user lock, lock order user → node | booking | ADR-002 | M12 property test |
| QAS-11 jobs once | `FOR UPDATE SKIP LOCKED` + state guard | worker | this document | M07 |
| QAS-1 availability / search | GiST index; Redis cache if needed | booking, cache | ADR-003 (planned) | M06 (H6) |
| QAS-2 sustained booking load | Indexes, short transactions | booking, DB | ADR-002 | M06 |
| QAS-4 growth | Stateless API, horizontal scaling; cache / read replica | API | ADR-001 | M07 |
| QAS-5 DB failure | Writes refused (`503` + `Retry-After`) until failover; replication later | API, DB | T-4; ADR in M10 | M10 |
| QAS-6 mail down | Transactional outbox + retry with back-off | notification, worker | ADR-001 §3.3 | M08/M09 fault test |
| QAS-7 unauthorised access | Central deny-by-default policy, `404` for others' data | identity | this document | M04 authz matrix |
| QAS-8 / 8b modifiability | Validator chain; `catalog` boundary; import-linter | policy, catalog | ADR-001 | M03 change experiment |
| QAS-9 silent violation | Invariant checker + correlation IDs | worker, platform | this document | M11 |
| QAS-13 testability | Injectable clock | platform | this document | M02 |

---

## 11. Decisions

| ID | Decision | Status | Record |
|----|----------|--------|--------|
| D-1 | Modular monolith, one database | Proposed | [ADR-001](adr/ADR-001.md) |
| D-2 | INV-1 concurrency control: node row lock, fast-fail pre-check, per-user lock, lock order | Planned | ADR-002 |
| D-3 | Availability read path: PostgreSQL first, Redis only if measurements require it | Planned | ADR-003 |
| D-4 | Token validation inside the API, no auth service | Proposed | §9 (candidate ADR-004) |
| D-5 | Transactional outbox in PostgreSQL until Mission 08 | Proposed | ADR-001 §3.3; ADR in M08 |
| D-6 | Worker as a separate process from the same image | Proposed | ADR-001 §3.3 |
| D-7 | Single PostgreSQL primary until Mission 10; writes refused during failover | Accepted risk (R-3) | `quality-attributes.md` T-4 |

---

## 12. Evolution roadmap

The architecture is meant to grow by **adding infrastructure around the monolith**, not by redesigning the booking core.

| Mission | Change | Architecture impact |
|---------|--------|--------------------|
| M02 Monolith | API + worker + PostgreSQL in compose; CI with unit/integration tests and import-linter; race test | Baseline for H5 |
| M03 Maintainability | QAS-8 / 8b change experiments | Validates module boundaries |
| M04 API design | Review of contract, pagination, errors, authorisation matrix | `openapi.yaml` v0.3 |
| M05 API gateway | Three APIs behind one public API. Candidates: core (identity, catalog, policy, booking, audit), reporting, notification | New ADR; extraction follows module boundaries (ADR-001 §5.2) |
| M06 Performance | Load and spike tests; Redis if H6 fails; fast-fail if H7 confirms | ADR-003; tuning of S-1…S-4 |
| M07 Load balancing | N API replicas; ≥ 2 worker replicas | QAS-4, QAS-11 |
| M08 Async | Worker publishes outbox to RabbitMQ; notification consumer | Booking code unchanged |
| M09 Fault tolerance | Timeouts, retries, circuit breakers for SMTP and IdP | |
| M10 High availability | PostgreSQL replication + failover; Redis Sentinel | QAS-5, closes R-3 |
| M11 Observability | Traces (OpenTelemetry), dashboards, SLOs, invariant alert | QAS-9 |
| M12 Testing | Six test families against the scenarios in this document | |
| M13 ATAM | Evaluates this document with the utility tree in `quality-attributes.md` | |

---

## 13. Risks and open questions

| ID | Risk / question | Mitigation / next step |
|----|-----------------|------------------------|
| R-1 | Hot-node lock queueing exhausts the connection pool (QAS-10, QAS-2b) | Fast-fail, `lock_timeout`, bulkhead pools (ADR-002); measure in M06 |
| R-2 | Quota overrun with parallel requests on different nodes (QAS-12) | Per-user lock (ADR-002). **Team: is BR-5 hard or soft?** |
| R-3 | Single PostgreSQL primary | Accepted until M10 |
| R-4 | Duplicate job execution with several workers (QAS-11) | `SKIP LOCKED` + state guard |
| R-5 | Fleet size estimates wrong (OQ-14) | Confirm with central IT |
| R-6 | Module boundaries erode | import-linter in CI from M02 |
| R-7 | IdP outage blocks new sign-ins | Already-issued tokens stay valid until `exp`; JWKS cached. Logged-out users cannot sign in (accepted) |
| OQ | Does the course require a real web client, or is Swagger UI acceptable? | Ask the instructor |

---

## 14. Impact on other artefacts

| Artefact | Change |
|----------|--------|
| `traceability-matrix.md` | Fill the *Design element* column from §5.2 and §7.1; `services/*/api.py` routers → `routes.py`; set covered rows `SPEC` → `DES` |
| `specifications/business-rules.md` | Mention the fast-fail pre-check and lock order next to the validation order (after ADR-002) |
| `README.md` | Add the Mission 01 deliverables table |

---

## Document history

| Version | Date | Change | Produced by |
|---------|------|--------|-------------|
| 0.1 | 2026-12-14 | Initial version: context, container and component views, runtime flows, data, deployment, roadmap | Drafted with an AI assistant from requirements v0.2, quality-attributes.md and ADR-001; **reviewed by: _____ (to fill in)** |
