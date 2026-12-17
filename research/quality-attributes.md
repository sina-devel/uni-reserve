# UniReserve: Quality Attributes

> Mission 01 (*Architecture Under Pressure*) · Version 0.1 · Status: Draft for team review · Last updated: 2026-12-14
> Scope: GPU reservation only (see [`requirements.md`](../docs/requirements.md) v0.2, §0)

This document turns the NFRs and quality attribute scenarios from Mission 00 into **architecture drivers**. It has three parts:

1. a **justified priority ranking** of the quality attributes,
2. a **utility tree** that rates every scenario by importance and difficulty,
3. a **trade-off analysis**, with sensitivity points, trade-off points and risks.

Together they are the evidence base for [`ADR-001`](../docs/adr/ADR-001.md) and the later ADRs. Mission 13 (ATAM) reuses the utility tree and the risk list directly.

Related documents:

- [`specifications/quality-attribute-scenarios.md`](../docs/specifications/quality-attribute-scenarios.md): the six-part scenarios QAS-1…9 (Mission 00)
- [`requirements.md`](../docs/requirements.md) §6 (NFRs) and §8 (architecturally significant requirements, ASR-1…9)
- [`architecture.md`](../docs/architecture.md), [`adr/`](../docs/adr/): the decisions these drivers support

All numbers marked **(est.)** are back-of-envelope estimates. They are hypotheses to verify with measurements in Mission 02 (baseline) and Mission 06 (performance), not facts.

---

## 1. Why the GPU scope changes the pressure

The mission asks for a platform that grows from 100 to 100,000 users. With the GPU-only scope, the number of *users* grows ~1,000×, but the number of *bookable things* grows only ~40×:

| Stage | Users | GPUs (est.) | Users per GPU | Peak req/s |
|-------|-------|-------------|---------------|------------|
| Pilot | 100 | ~30 | ~3 | < 5 |
| Faculty | 5,000 | ~250 | ~20 | ~50 |
| University | 100,000 | ~1,200 | **~83** | ~500, spikes ~2,000 |

**Consequence:** contention per GPU rises ~25× from pilot to university. The data stays small. Even 2 years of bookings is only on the order of 10⁶ rows (§5.1), which an indexed PostgreSQL table handles easily. The pressure is **many concurrent writes on the same few rows** (popular nodes at slot release time). Adding API instances does not relieve that, because all instances compete for the same lock in the same database.

This shapes the whole ranking below. The hard problems are consistency and availability *under contention*, not data volume or horizontal scale.

---

## 2. Quality attributes in scope

The lab brief names five quality attributes: Performance, Scalability, Availability, Maintainability and Observability. We add three, each with a reason:

| QA | In brief? | Why it is here | NFRs | Scenarios |
|----|-----------|----------------|------|-----------|
| **Consistency** (correctness of bookings) | Added | The core promise of the system: a confirmed booking is a guarantee (BG-1). The main risk of the GPU scope. | NFR-CONS-1, INV-1…7 | QAS-3, QAS-10, QAS-11, QAS-12 |
| **Security & privacy** | Added (in slide NFR list) | Department-scoped roles and anonymous availability are functional promises (FR-AUTH-4, FR-AVL-3). | NFR-SEC-1, NFR-PRIV-1 | QAS-7 |
| **Availability** (incl. fault isolation) | Yes | Booking must work exactly when demand peaks; mail outages must not affect it. | NFR-AVAIL-1, NFR-REL-1 | QAS-2b, QAS-5, QAS-6 |
| **Performance** | Yes | Read-heavy (~20:1) availability and GPU search. | NFR-PERF-1, NFR-PERF-2 | QAS-1, QAS-2 |
| **Maintainability / Modifiability** | Yes | Departments keep inventing policy rules; other resource types should return later. | NFR-MAINT-1 | QAS-8, QAS-8b |
| **Observability** | Yes | Silent invariant violations must be detected; later missions depend on metrics. | NFR-OBS-1 | QAS-9 |
| **Scalability** | Yes | Growth from 100 to 100,000 users without redesign. | NFR-SCAL-1 | QAS-4 |
| **Testability** | Added (in slide NFR list) | Most acceptance criteria depend on "the current time is …". Time-driven rules must be testable without waiting. | — | QAS-13 |

---

## 3. Priority ranking

We separate **constraints** (never traded away) from **ranked attributes** (traded against each other when they conflict).

### 3.1 Constraints: not negotiable

| ID | Constraint | Reason it is not tradeable |
|----|-----------|----------------------------|
| **K-1** | **Consistency of bookings.** INV-1…INV-7 hold under any concurrency and any failure. | One double-booked GPU node means a lost training run and a broken promise (P2, BG-1). Users return to chat channels and `nvidia-smi`. |
| **K-2** | **Security & privacy.** Server-side, deny-by-default authorisation; no identity leaks in availability. | Legal and trust requirement (SH-7). A partial solution is not acceptable. |

### 3.2 Ranked attributes

| Rank | Quality attribute | Linked goal / problem | Cost if it is missed | Why this rank |
|------|-------------------|-----------------------|----------------------|---------------|
| **1** | **Availability** of booking at peak, incl. fault isolation | BG-1, BG-4, P1 | Down at Monday 08:00 or before a deadline means the whole semester's trust is lost | The system is used in bursts. Being unavailable at the burst is worse than being slow (rank 2). |
| **2** | **Performance** of the read path (availability, GPU search) | BG-2, P1, NFR-USAB-1 | Users give up or refresh in a loop, which makes the load worse | ~20:1 read:write. Reads are where most latency is felt. Writes are limited by K-1 anyway. |
| **3** | **Modifiability** | BG-2, P3 | Every new department rule turns into a risky change in the booking core | Policy changes are frequent and predictable (QAS-8). Getting module boundaries right now is cheap. Fixing them later is expensive (Mission 03). |
| **4** | **Observability** | BG-1, BG-5 | Invariant violations and hot-node queuing go unnoticed | Basic hooks (correlation IDs, RED metrics, an invariant checker) are cheap now. Full stack in Mission 11. |
| **5** | **Scalability** beyond the faculty stage | Growth narrative | University stage needs more instances or replicas | Ranked last on purpose. (a) Data stays small (§1). (b) A stateless API on one instance is expected to cover the faculty stage (hypothesis H5). (c) The real university-stage risk is contention, which ranks 1 and K-1 already cover. Horizontal scaling is added in Mission 07. |

Testability is not ranked. It is an **enabler**: QAS-13 is cheap and needed for every test family in Mission 12.

**Changes vs. the v0.1 initial ranking** ([`requirements.md`](../docs/requirements.md) §6.1): the order is the same. Consistency moved from "rank 1" to constraint K-1, and Security was made explicit as K-2. In practice, consistency is never traded against anything, so listing it as rank 1 hid that.

### 3.3 Conflict resolution rules

These rules turn the ranking into decisions. ADRs should cite them.

| When … conflicts with … | … this wins | Concretely |
|--------------------------|-------------|------------|
| Consistency vs. availability of writes | **Consistency** (CP for writes) | During DB failover, return `503` + `Retry-After`. Never accept a booking that cannot be checked against committed data. |
| Consistency vs. write latency | **Consistency** | Per-node serialisation stays, even if it adds queueing at hot nodes. Reduce queueing with fast-fail (T-1), not by weakening the check. |
| Read performance vs. freshness | **Performance**, within a **5 s staleness budget** | Availability may come from a cache. A booking *decision* is never made from the cache. |
| Modifiability vs. delivery time | **Modifiability at module boundaries only** | Modular monolith, not microservices (T-3). |
| Notification reliability vs. simplicity | **Simplicity until Mission 08** | Outbox table in PostgreSQL + worker now. RabbitMQ in Mission 08. |

---

## 4. Utility tree

Ratings are **(Importance, Difficulty)** with H/M/L. *Importance* means value for stakeholders. *Difficulty* means architectural risk or effort to achieve. **(H, H)** leaves are the main architecture drivers.

```
Utility
├── Consistency (K-1)
│   ├── No overbooking under races ............ QAS-3  (H,H)  QAS-10 (H,H)
│   ├── Time-driven jobs act exactly once ..... QAS-11 (H,M)
│   └── Quotas hold under parallel requests ... QAS-12 (M,M)
├── Security & privacy (K-2)
│   └── Department-scoped authorisation ....... QAS-7  (H,M)
├── Availability
│   ├── Hot node does not starve the system ... QAS-2b (H,H)
│   ├── DB primary failure .................... QAS-5  (H,H)
│   └── Mail outage isolated .................. QAS-6  (H,M)
├── Performance
│   ├── Availability & GPU search ............. QAS-1  (H,M)
│   └── Booking under sustained load .......... QAS-2  (H,M)
├── Modifiability
│   ├── New policy rule ....................... QAS-8  (M,L)
│   └── Re-add a resource type ................ QAS-8b (M,M)
├── Observability
│   └── Detect silent invariant violation ..... QAS-9  (M,M)
├── Scalability
│   └── Faculty → university growth ........... QAS-4  (M,H)
└── Testability
    └── Time-driven rules testable ............ QAS-13 (M,L)
```

| Scenario | QA | Refinement | (I, D) | ASR | Addressed by (planned) | Verified in |
|----------|----|------------|--------|-----|------------------------|-------------|
| QAS-3 | Consistency | 200 requests race for the last GPU | **(H,H)** | ASR-1 | ADR-002 | M02, M12 |
| **QAS-10** (new) | Consistency + Availability | Monday 08:00 release, 1,000 concurrent requests | **(H,H)** | ASR-1 | ADR-002 + fast-fail | M06 |
| QAS-11 (new) | Consistency | No-show/expiry jobs run once with 2 workers | (H,M) | ASR-7 | Worker design (`SKIP LOCKED`) | M07 |
| QAS-12 (new) | Consistency | Parallel bookings on different nodes vs. quota | (M,M) | ASR-1 | ADR-002 (lock order) | M12 |
| QAS-7 | Security | Student approves own booking / reads others' | (H,M) | ASR-8 | `identity` + authz policy | M04 |
| **QAS-2b** (new) | Availability | Load concentrated on hot nodes | **(H,H)** | ASR-1 | ADR-002, pool bulkhead | M06 |
| QAS-5 | Availability | PostgreSQL primary crash | **(H,H)** | — | Replication + failover | M10 |
| QAS-6 | Availability | SMTP down for 2 h | (H,M) | ASR-6 | Outbox + worker | M08, M09 |
| QAS-1 (rev.) | Performance | Availability / GPU search at 500 req/s | (H,M) | ASR-2 | ADR-003 (cache) | M06 |
| QAS-2 | Performance | 100 bookings/s sustained | (H,M) | ASR-1 | ADR-002, indexes | M06 |
| QAS-8 | Modifiability | New department rule | (M,L) | ASR-5 | ADR-001 (validator chain) | M03 |
| QAS-8b (new) | Modifiability | Re-add `ROOM` resource type | (M,M) | ASR-5 | ADR-001 (`catalog` boundary) | M03 |
| QAS-9 | Observability | Silent INV-1 violation | (M,M) | ASR-9 | Invariant checker job | M11 |
| QAS-4 (rev.) | Scalability | Users ×20, traffic ×10 | (M,H) | ASR-3 | ADR-001 (stateless API) | M07 |
| QAS-13 (new) | Testability | Tests set "now" | (M,L) | ASR-7 | Injectable clock | M02 |

**Drivers for Mission 01:** QAS-3, QAS-10, QAS-2b (contention, addressed now by ADR-001/002) and QAS-5 (addressed later, in M10, but the design must not block it).

---

## 5. New and revised scenarios (six-part)

Copy these into [`specifications/quality-attribute-scenarios.md`](../docs/specifications/quality-attribute-scenarios.md) once reviewed.

### 5.1 QAS-1 (revised): Availability and GPU search under peak load → NFR-PERF-1

| Part | Value |
|------|-------|
| Source | 100,000 users (university stage) |
| Stimulus | 500 req/s of availability views (`GET /resources/{id}/availability`, 7-day range) and GPU searches (`GET /availability/search`, one GPU class, N ≥ 1) |
| Artifact | Availability read path |
| Environment | Normal operation; **~200 nodes, ~1,200 GPUs; ~2 M bookings in DB (est.: ~4,000 bookings/day incl. cancellations × 2-year retention ≈ 2–3 M)** |
| Response | Free/busy intervals with remaining GPUs; data at most 5 s stale relative to committed bookings |
| Response measure | p95 ≤ 300 ms, p99 ≤ 800 ms, error rate < 0.1 % |

*Change vs. v0.1:* 20,000 → ~200 resources. A GPU search scans tens of nodes per class, not thousands. Per-node history is larger (~10⁴ bookings per node), so the `(resource_id, tstzrange)` index matters more than total volume.

### 5.2 QAS-2b (new): Hot nodes must not starve the system → NFR-PERF-2, NFR-AVAIL-1

| Part | Value |
|------|-------|
| Source | Authenticated users before a conference deadline |
| Stimulus | 100 booking requests/s for 10 min, **80 % of them on 5 % of nodes** (≈ 10 `gpu-a100` nodes) |
| Artifact | `POST /bookings`, DB connection pool, availability read path |
| Environment | Normal operation, 1 API instance (faculty stage) |
| Response | Bookings on hot nodes are confirmed or rejected with a specific code. **Requests on other nodes and all read endpoints are unaffected.** |
| Response measure | Booking p95 ≤ 500 ms on hot nodes, ≤ 300 ms on others. Availability p95 still meets QAS-1. 0 timeouts caused by connection-pool exhaustion. 0 invariant violations. |

### 5.3 QAS-10 (new, headline): Monday 08:00 GPU release → NFR-CONS-1, NFR-AVAIL-1

Written in the style of the lab brief ("1,000 concurrent enrolments, p99 < 2 s").

| Part | Value |
|------|-------|
| Source | 1,000 students (scripted clients included) |
| Stimulus | 1,000 concurrent `POST /bookings` within 10 s for the `gpu-a100` class (10 nodes × 4 GPUs = 40 GPUs) for the same interval. Worst case: all 1,000 target the same node. |
| Artifact | Booking core + database |
| Environment | Peak; university stage; 2+ API instances |
| Response | GPUs are allocated until capacity is full; every other request gets `409 CAPACITY_EXCEEDED` |
| Response measure | **p99 ≤ 2 s**; 0 responses 5xx; successful GPUs = capacity exactly (never more); INV-1 holds; other endpoints meet QAS-1 during the spike |

**Why this is hard (est.):** suppose a booking transaction holds the per-node lock for 5–10 ms. Then one node processes 100–200 bookings/s *in series*. If 1,000 requests all wait for that lock, the last one waits **5–10 s**, so p99 fails by a factor of 3–5. Each waiting request also holds a DB connection, which exhausts the pool and stalls unrelated reads (QAS-2b).

**Candidate tactic (fast-fail, to be decided in ADR-002):** read the committed remaining capacity *without* the lock first. If it is already insufficient, reject immediately with `409`. Only requests that might succeed take the lock and re-check. This is safe because the asymmetry favours correctness: a stale read can only cause a **false rejection** (the user retries), never a **false confirmation**, since confirmation always re-checks under the lock.

### 5.4 QAS-11 (new): Time-driven jobs act exactly once → INV-5, FR-USE-2, FR-APR-3

| Part | Value |
|------|-------|
| Source | Scheduler |
| Stimulus | No-show and expiry jobs run every minute on **2 worker replicas**; 500 bookings become due in the same minute |
| Artifact | Worker process, booking state machine |
| Environment | Normal operation |
| Response | Each due booking transitions once; each no-show adds exactly one strike; each transition has exactly one audit entry |
| Response measure | 0 duplicate transitions, strikes or audit entries in 50 runs; all due bookings processed ≤ 60 s after due time |

### 5.5 QAS-12 (new): Quota holds under parallel requests → BR-5

| Part | Value |
|------|-------|
| Source | One user with 2 GPU-hours of quota left in class `gpu-a100` |
| Stimulus | 2 concurrent requests, each for 2 GPU-hours, on **two different** `gpu-a100` nodes |
| Artifact | Booking core (`policy` quota validator) |
| Environment | Normal operation, 2 API instances |
| Response | Exactly one request succeeds; the other gets `422 QUOTA_EXCEEDED` |
| Response measure | Used quota never exceeds the limit in 50 repeated runs |

*Why this scenario exists:* a lock per **node** serialises requests for the same node only. Requests for different nodes by the same user run in parallel, so both can read "2 GPU-hours left" and both succeed. INV-4 (no self-overlap) is safe because it concerns a single node. BR-5 is not. See T-6.

### 5.6 QAS-8b (new): Re-add a resource type → NFR-MAINT-1

| Part | Value |
|------|-------|
| Source | University management |
| Stimulus | "Seminar rooms should be bookable again" (`type = ROOM`, capacity 1) |
| Artifact | `catalog` module, resource-type validation |
| Environment | Development time |
| Response | `ROOM` accepted; existing booking, policy and availability logic reused unchanged |
| Response measure | Changes in `catalog` + tests only; ≤ 2 person-days; all existing tests pass; booking schema unchanged |

### 5.7 QAS-4 (revised): Faculty → university growth → NFR-SCAL-1

| Part | Value |
|------|-------|
| Source | University management decision |
| Stimulus | Users 5,000 → 100,000; read traffic ×10; GPUs ~250 → ~1,200 |
| Artifact | Whole system |
| Environment | Deployed on Kubernetes |
| Response | Capacity added by scaling stateless API instances and read caches/replicas; booking domain model unchanged |
| Response measure | **Read path:** throughput at 4 instances ≥ 0.7 × 4 × single-instance, with QAS-1 latencies held. **Write path, measured separately:** aggregate throughput across *distinct* nodes scales the same way. Throughput on a *single* node is limited by lock hold time and is covered by QAS-10, not by this scenario. |

*Change vs. v0.1:* the original measure mixed reads and writes. With the GPU scope, single-node write throughput cannot scale with API instances, so measuring them together would make QAS-4 fail for the wrong reason or hide the real limit.

### 5.8 QAS-13 (new): Time-driven rules are testable → testability

| Part | Value |
|------|-------|
| Source | Developer / CI |
| Stimulus | A test sets "now" to `2026-12-07T09:00Z` and advances it to `10:16` (AC-10.3) |
| Artifact | All modules using time, workers |
| Environment | Test |
| Response | All time-dependent logic reads time from one injectable clock |
| Response measure | Every Gherkin scenario with "the current time is …" runs in < 1 s without `sleep`; 0 direct calls to the system clock outside the clock module (static check) |

---

## 6. Trade-off analysis

Each trade-off names the quality attributes in tension, the options, our preference (from §3.3), and the decision it feeds.

### T-1: Consistency vs. throughput and latency at hot nodes

| | |
|-|-|
| **Tension** | K-1 (INV-1) vs. Availability (rank 1) and Performance (rank 2) |
| **Options** | (a) row lock per node (`SELECT … FOR UPDATE`); (b) `SERIALIZABLE` transactions + retry; (c) slot table of 15-min cells with `CHECK used ≤ capacity`; (d) one row per GPU + exclusion constraint |
| **Analysis** | (a) is simple and correct, but serialises all writes on a node (QAS-10 queueing). (b) causes retry storms under exactly the contention we expect, which risks 5xx in QAS-3. (c) gives finer-grained locks and cheap reads, but adds write amplification and a second representation to keep in sync. (d) is elegant but meaningless with count-based GPUs (OQ-10). |
| **Preference** | (a) + fast-fail pre-check + `lock_timeout` as the Mission 02 baseline. Revisit with (c) if QAS-10 fails in Mission 06. |
| **Feeds** | ADR-002 |

### T-2: Read performance vs. freshness

| | |
|-|-|
| **Tension** | Performance (rank 2) vs. what users see being correct |
| **Options** | (a) query PostgreSQL directly; (b) Redis cache with short TTL; (c) cache + invalidation on every booking write; (d) read replica |
| **Analysis** | Stale data has asymmetric costs. Showing a GPU as free when it is taken produces a `409` on booking (annoying but safe). Showing it as busy when it is free loses a booking (worse for BG-2). Neither violates K-1 as long as decisions never use the cache. At ~200 nodes, (a) may already meet QAS-1 (hypothesis H6). |
| **Preference** | Start with (a) and measure. Add (c) with TTL ≤ 5 s only if QAS-1 fails. Redis stays in the architecture as the planned tactic. |
| **Feeds** | ADR-003 |

### T-3: Modifiability vs. simplicity (architecture style)

| | |
|-|-|
| **Tension** | Modifiability (rank 3) and Scalability (rank 5) vs. delivery effort, operational cost and K-1 |
| **Options** | (a) layered monolith; (b) modular monolith; (c) microservices (booking, catalog, policy, notification …) |
| **Analysis** | (c) would turn booking + audit + state change (ASR-4) into a distributed transaction (saga or 2PC) and would move the INV-1 check across a network hop, under exactly the contention that QAS-10 describes. Independent scaling (c's main benefit) does not help, because the bottleneck is one DB row (§1). (a) gives no boundary between `booking` and `policy`, so QAS-8 fails. (b) keeps one transaction and one deployable and enforces boundaries in code. |
| **Preference** | (b) modular monolith |
| **Feeds** | ADR-001 |

### T-4: Availability vs. consistency during database failure

| | |
|-|-|
| **Tension** | Availability (rank 1) vs. K-1 |
| **Options** | (a) keep accepting bookings on a promoted replica that may lag; (b) refuse writes until failover completes, serve reads from cache/replica |
| **Analysis** | With asynchronous replication, (a) can confirm a booking that conflicts with an unreplicated one, which violates INV-1 after recovery. This contradicts QAS-5 ("0 invariant violations after recovery"). |
| **Preference** | (b): writes return `503` + `Retry-After`; reads degrade gracefully. Single primary is an accepted risk until Mission 10 (R-3). |
| **Feeds** | `architecture.md` (deployment view, risks); ADR in M10 |

### T-5: Notification reliability vs. infrastructure simplicity

| | |
|-|-|
| **Tension** | Availability/fault isolation (FR-NOT-4) vs. not adding RabbitMQ before Mission 08 |
| **Options** | (a) send e-mail inside the request; (b) background task in the API process; (c) transactional outbox table in PostgreSQL + worker; (d) RabbitMQ now |
| **Analysis** | (a) fails QAS-6 directly. (b) loses messages when the instance restarts. (c) writes the message in the same transaction as the booking, so nothing is lost, and needs no new infrastructure. At-least-once delivery means possible duplicates, so the consumer must be idempotent (QAS-6 allows ≤ 1 %). (d) is premature. |
| **Preference** | (c) now; in Mission 08 the worker publishes from the outbox to RabbitMQ. |
| **Feeds** | `architecture.md`; ADR in M08 |

### T-6: Fairness (quota) vs. write concurrency

| | |
|-|-|
| **Tension** | BR-5 correctness (QAS-12) vs. lock contention and deadlock risk |
| **Options** | (a) accept a soft quota (small overrun possible); (b) also lock the user's row, in a fixed order (user → node) to avoid deadlocks; (c) a per-user advisory lock |
| **Analysis** | (b) adds a second lock, but it is per user and rarely contended (one user rarely sends many parallel requests). A fixed lock order prevents deadlocks. (a) is simplest, but scripted clients (QAS-3/QAS-10 sources) can exploit it to hog GPUs, which is exactly P3. |
| **Preference** | (b), unless measurements show a cost. **Team must confirm:** is BR-5 hard or soft? |
| **Feeds** | ADR-002; update BR-5 in `business-rules.md` |

---

## 7. Sensitivity points, trade-off points, risks

ATAM vocabulary, prepared for Mission 13.

### 7.1 Sensitivity points (one parameter strongly affects one QA)

| ID | Parameter | Affects | Note |
|----|-----------|---------|------|
| S-1 | Lock hold time of the booking transaction | Performance, Availability (QAS-10) | Keep validation that needs no lock (BR-1…BR-8 except quota) *before* the transaction; only the capacity check, insert, audit and outbox go inside |
| S-2 | Cache TTL / invalidation | Performance vs. freshness (QAS-1) | Budget ≤ 5 s |
| S-3 | DB connection pool size per instance | Availability (QAS-2b) | Waiting writers hold connections. Consider a separate pool for booking writes (bulkhead) |
| S-4 | `lock_timeout` / statement timeout | Availability vs. false rejections | Too low gives `409`/`503` under load; too high exhausts the pool |
| S-5 | Worker polling interval | No-show/expiry timeliness (QAS-11) | ≤ 60 s required by AC-10.3 (15 min grace) |

### 7.2 Trade-off points (one decision affects several QAs in opposite directions)

| ID | Decision | Helps | Hurts |
|----|----------|-------|-------|
| TP-1 | Per-node lock (ADR-002) | Consistency, simplicity | Hot-node latency, pool usage |
| TP-2 | Modular monolith (ADR-001) | Consistency (single transaction), modifiability, simplicity | Independent scaling and deployment of modules |
| TP-3 | Refuse writes during failover (T-4) | Consistency | Write availability for up to RTO (15 min) |
| TP-4 | User lock for quota (T-6) | Fairness | Small extra latency, lock-ordering discipline |

### 7.3 Risks and non-risks

| ID | Type | Description | Mitigation / when |
|----|------|-------------|-------------------|
| R-1 | **Risk** | Hot-node lock queueing exhausts the connection pool and stalls unrelated endpoints (QAS-10, QAS-2b) | Fast-fail, `lock_timeout`, bulkhead pool; measure in M06 |
| R-2 | **Risk** | Quota can be exceeded with parallel requests on different nodes (QAS-12) | T-6 option (b); property test in M12 |
| R-3 | **Risk** | Single PostgreSQL primary is a single point of failure | Accepted until M10 (replication, failover) |
| R-4 | **Risk** | Worker replicas process the same due booking twice (QAS-11) | `FOR UPDATE SKIP LOCKED` + state guard; test in M07 |
| R-5 | **Risk** | Fleet estimates (OQ-14) are wrong by 10×, which changes QAS-1/QAS-4 numbers | Confirm with central IT |
| N-1 | Non-risk | Data volume: ~2–3 M bookings over 2 years is small for indexed PostgreSQL | — |
| N-2 | Non-risk | Read scaling: stateless API + cache/replica is a well-known tactic | Verify in M07 |

---

## 8. Hypotheses for the research notebook

These are architecture assumptions written so that later missions can confirm or reject them with evidence. Add them to `research/hypotheses.md`.

| ID | Hypothesis | Test | Mission |
|----|-----------|------|---------|
| **H5** | A modular monolith on **one** API instance with a per-node row lock meets QAS-2 and QAS-3 at the faculty stage without architecture change. | Load test + race test against the M02 monolith | M02, M06 |
| **H6** | At ~200 nodes, availability queries served directly from PostgreSQL (no cache) meet QAS-1 at the faculty stage (50 req/s); a cache is needed only at the university stage. | Load test with and without Redis | M06 |
| **H7** | The per-node lock *alone* fails QAS-10 (p99 > 2 s when 1,000 requests target one node); with the fast-fail pre-check it passes. | Spike test, both variants | M06 |

---

## 9. Team review checklist

This draft was produced with an AI assistant. Before accepting it (Agentic Engineering Loop: Human Review → Experimental Validation → Decision), check:

- [ ] Do we agree that Consistency and Security are constraints, not ranked attributes (§3.1)?
- [ ] Is Availability really more important than read Performance for our stakeholders (§3.2)?
- [ ] Are the fleet estimates and the "1,000 requests within 10 s" spike plausible? Confirm with the instructor or central IT (R-5).
- [ ] Is BR-5 a hard or a soft limit (T-6, QAS-12)?
- [ ] Do the lock-time estimates in §5.3 match a quick experiment? (A small script against local PostgreSQL is enough.)
- [ ] Do all new scenarios (QAS-2b, 8b, 10–13) have testable response measures?
- [ ] Record accepted/rejected points in the Mission 01 AI review log.

---

## Document history

| Version | Date | Change | Produced by |
|---------|------|--------|-------------|
| 0.1 | 2026-12-14 | Initial version: ranking, utility tree, new/revised QAS, trade-offs, risks, hypotheses H5–H7 | Drafted with an AI assistant from requirements v0.2 and the Mission 00 scenarios; **reviewed by: _____ (to fill in)** |
