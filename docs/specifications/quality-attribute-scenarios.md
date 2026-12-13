# Quality Attribute Scenarios

> Mission 00 · Version 0.1 · Six-part format: **Source · Stimulus · Artifact · Environment · Response · Response measure**

Each scenario is meant to be *testable*: the response measure becomes a load test, fault-injection test or alert threshold in later missions (06 Performance, 07 Scaling, 09/10 Reliability, 11 Observability, 12 Testing, 13 ATAM).

---

### QAS-1: Availability search under peak load (Performance) → NFR-PERF-1

| Part | Value |
|------|-------|
| Source | 5,000 students |
| Stimulus | Request availability of GPU resources for the next 7 days, 500 req/s total |
| Artifact | Availability API (`GET /resources/{id}/availability`, `GET /availability/search`) |
| Environment | Normal operation, university-wide stage, 20,000 resources, 2 M bookings in DB |
| Response | Free/busy intervals returned; data at most 5 s stale relative to committed bookings |
| Response measure | p95 ≤ 300 ms, p99 ≤ 800 ms, error rate < 0.1 % |

### QAS-2: Booking creation under load (Performance) → NFR-PERF-2

| Part | Value |
|------|-------|
| Source | Authenticated users |
| Stimulus | 100 booking requests/s sustained for 10 min, spread over 1,000 resources |
| Artifact | `POST /bookings` |
| Environment | Normal operation |
| Response | Each request is confirmed, set pending, or rejected with a specific error code |
| Response measure | p95 ≤ 500 ms; 0 invariant violations |

### QAS-3: Race for the last free unit (Consistency) → NFR-CONS-1, INV-1

| Part | Value |
|------|-------|
| Source | 200 clients (e.g. a script at "slot release" time) |
| Stimulus | 200 concurrent `POST /bookings` for the same resource, same interval, where exactly 1 unit is free |
| Artifact | Booking core + database |
| Environment | Normal operation, 2+ API instances |
| Response | Exactly one request succeeds; all others receive `409 CAPACITY_EXCEEDED` |
| Response measure | Successful bookings = 1 in 100 % of 50 repeated runs; no request returns 5xx; p99 ≤ 2 s |

### QAS-4: Growth from faculty to university (Scalability) → NFR-SCAL-1

| Part | Value |
|------|-------|
| Source | University management decision |
| Stimulus | Users grow from 5,000 to 100,000; traffic ×10 |
| Artifact | Whole system |
| Environment | Deployed on Kubernetes |
| Response | Capacity added by scaling stateless API instances and read replicas / caches; no change to the booking domain model |
| Response measure | Throughput at 4 API instances ≥ 0.7 × 4 × single-instance throughput, with QAS-1 latencies held |

### QAS-5: Primary database node failure (Availability) → NFR-AVAIL-1

| Part | Value |
|------|-------|
| Source | Infrastructure fault |
| Stimulus | PostgreSQL primary crashes during working hours |
| Artifact | Data layer |
| Environment | Normal operation, 50 req/s |
| Response | Fail over to replica; reads may continue in degraded mode; writes resume after failover; clients get `503` with `Retry-After` and not wrong answers |
| Response measure | Booking writes available again within 15 min (RTO); ≤ 1 min of committed data lost (RPO); 0 invariant violations after recovery |

### QAS-6: Mail service is down (Reliability) → NFR-REL-1, FR-NOT-4

| Part | Value |
|------|-------|
| Source | External mail service |
| Stimulus | SMTP unreachable for 2 h |
| Artifact | Notification component |
| Environment | Normal operation |
| Response | Bookings continue normally; notifications are queued and retried with back-off; delivered after recovery |
| Response measure | Booking latency unaffected (QAS-2 still met); 100 % of notifications delivered within 5 min after recovery; no duplicates visible to the user beyond 1 % |

### QAS-7: Unauthorised access attempt (Security / Privacy) → NFR-SEC-1, NFR-PRIV-1

| Part | Value |
|------|-------|
| Source | Authenticated student (malicious or curious) |
| Stimulus | Calls `POST /bookings/{id}/approve` for their own pending booking, or `GET /bookings?resourceId=…` to see who booked a resource |
| Artifact | API authorisation layer |
| Environment | Normal operation |
| Response | Request denied; no data of other users returned; attempt logged |
| Response measure | 100 % of such requests return 403 / filtered data (verified by an authorisation test matrix for every endpoint × role) |

### QAS-8: New booking rule from a department (Modifiability) → NFR-MAINT-1

| Part | Value |
|------|-------|
| Source | Resource Manager of Physics |
| Stimulus | Requests a new rule: "Laser lab bookings must not start after 18:00" |
| Artifact | Booking policy module |
| Environment | Development time |
| Response | Rule added as a new policy validator without touching booking persistence, API contract (except an optional policy field), or other validators |
| Response measure | ≤ 1 module changed + tests; ≤ 2 person-days; all existing tests pass |

### QAS-9: Silent double booking (Observability) → NFR-OBS-1

| Part | Value |
|------|-------|
| Source | Latent bug introduced in a release |
| Stimulus | A booking that violates INV-1 is committed |
| Artifact | Monitoring / invariant checker |
| Environment | Production |
| Response | A periodic invariant-check job detects the violation; alert raised with resource ID and booking IDs; correlation IDs allow tracing the requests |
| Response measure | Alert within 5 min of commit; root cause identifiable from logs/traces in ≤ 30 min |
