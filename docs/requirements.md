# UniReserve — Requirements Specification

> Mission 00 — *Specify Before You Build*
> Version 0.1 · Status: Draft for review · Last updated: 2026-12-03

UniReserve is a university-wide system for booking shared resources: lab equipment, compute servers / GPU nodes, and bookable rooms (labs, studios, meeting rooms). It is the single system that all 14 lab missions will be built on, from a 100-user pilot in one department up to 100,000 users across the whole university.

Related documents:

- [`acceptance-criteria.md`](acceptance-criteria.md): user stories with Gherkin acceptance criteria
- [`specifications/`](specifications/): OpenAPI contract, domain model, business rules and invariants, quality attribute scenarios
- [`traceability-matrix.md`](traceability-matrix.md): requirement → story → API → design → code → test

---

## 1. Problem framing

### 1.1 Current situation (as-is)

Each department manages its shared resources independently: spreadsheets, paper sign-up sheets on lab doors, e-mail threads with a lab technician, or a shared calendar. This causes:

| # | Problem | Consequence |
|---|---------|-------------|
| P1 | No single view of what exists and when it is free | Users e-mail around; equipment sits idle while others wait |
| P2 | Double bookings and silent overwrites in shared calendars | Lost experiment time, conflicts between research groups |
| P3 | No enforcement of rules (training required, max duration, fair share) | Untrained users on dangerous equipment; a few users monopolise GPUs |
| P4 | No-shows are invisible | Booked slots are wasted with no consequence |
| P5 | No usage data | Departments cannot justify purchases or plan maintenance |
| P6 | Approvals happen by e-mail | Slow, untraceable, and lost when staff are away |

### 1.2 Goal (to-be)

A single, trustworthy booking service where **a confirmed booking is a guarantee**: the resource will be available, the user is allowed to use it, and nobody else holds it at the same time.

### 1.3 Business goals and success measures

| ID | Goal | Measure (end of first full semester) |
|----|------|--------------------------------------|
| BG-1 | Eliminate double bookings | 0 conflicting confirmed bookings (verified by invariant check job) |
| BG-2 | Increase utilisation of expensive equipment | Booked-and-used hours / available hours up ≥ 20 % vs. baseline survey |
| BG-3 | Reduce waste from no-shows | No-show rate < 10 % of confirmed bookings |
| BG-4 | Reduce admin effort for approvals | Median approval decision time < 24 h; no approvals by e-mail |
| BG-5 | Provide usage evidence for planning | Monthly utilisation report per department available self-service |

### 1.4 Scope

**In scope (this course):**

- Resource catalogue (equipment, compute nodes, rooms) owned by departments
- Availability search and time-slot booking
- Booking policies: duration limits, booking window, quotas, eligibility / certification, approval
- Approval workflow for restricted resources
- Check-in / check-out and no-show handling
- Maintenance blocks
- Notifications (e-mail; in-app later)
- Audit log and utilisation reports

**Out of scope (explicitly):**

- Payment, internal charge-back, invoicing
- Physical access control integration (door locks, badge readers)
- Automatic provisioning of compute (creating VMs / SSH accounts). UniReserve only grants the *time reservation*; provisioning is a future integration
- Recurring bookings (weekly series): deferred to a later version, see [OQ-3](#7-assumptions-and-open-questions)
- Native mobile apps

### 1.5 Growth scenario

The lab narrative requires the system to grow:

| Stage | Users | Resources | Peak traffic (estimate) |
|-------|-------|-----------|-------------------------|
| Pilot (1 department) | 100 | ~50 | < 5 req/s |
| Faculty rollout | 5,000 | ~1,000 | ~50 req/s |
| University-wide | 100,000 | ~20,000 | ~500 req/s, spikes ~2,000 req/s when popular slots open (e.g. Monday 08:00 GPU release) |

---

## 2. Stakeholders

| ID | Stakeholder | Role in system | Main concerns |
|----|-------------|----------------|---------------|
| SH-1 | **Student** (BSc/MSc/PhD) | Books resources | Find free slots quickly, fair access, clear rules |
| SH-2 | **Academic staff / Researcher** | Books resources, often longer / priority use | Reliable reservations for experiments and teaching |
| SH-3 | **Resource Manager** (per department) | Owns the department catalogue, sets policies, approves requests | Control, safety, utilisation, low admin effort |
| SH-4 | **Lab Technician** | Checks users in/out, records maintenance | Know who is coming, block resources for repair |
| SH-5 | **System Administrator** (central IT) | Operates the platform, manages roles and departments | Availability, security, observability |
| SH-6 | **Department Head / University Management** | Consumes reports | Utilisation evidence for budgeting and purchasing |
| SH-7 | **Data Protection Officer** | Indirect | GDPR-style handling of personal data, retention |
| SH-8 | **University Identity Provider (SSO)** | External system | Authentication, user attributes (department, role) |
| SH-9 | **University Mail Service** | External system | Delivery of notifications |

Roles used in the system: `STUDENT`, `STAFF`, `RESOURCE_MANAGER` (scoped to one or more departments), `TECHNICIAN` (scoped), `SYSTEM_ADMIN`.

---

## 3. Glossary

| Term | Definition |
|------|------------|
| **Resource** | A bookable thing owned by exactly one department. Type is one of `EQUIPMENT`, `COMPUTE`, `ROOM`. |
| **Capacity** | Number of identical units that can be held at the same time (e.g. a GPU server with 8 GPUs has capacity 8; a microscope has capacity 1; a room's capacity is 1, since it is booked as a whole). |
| **Booking** | A reservation of `quantity` units of one resource for a half-open interval `[start, end)`. |
| **Active booking** | A booking in state `PENDING`, `CONFIRMED` or `CHECKED_IN`. Active bookings **hold capacity**. |
| **Slot granularity** | Bookings start and end on multiples of 15 minutes (UTC-aligned). |
| **Booking policy** | Per-resource rules: min/max duration, booking window, approval requirement, eligibility, cancellation cutoff. |
| **Quota** | Maximum booked hours per user per resource category per ISO week. |
| **Certification** | A record that a user is trained to use a resource category (e.g. "Laser safety level 2"). Granted by a Resource Manager. |
| **Maintenance block** | A time interval during which a resource cannot be booked. |
| **No-show** | A confirmed booking not checked in within the grace period (15 min) after start. |
| **Strike** | A penalty counter; one per no-show. |

---

## 4. Functional requirements

Priority uses MoSCoW: **M** = Must, **S** = Should, **C** = Could.

### 4.1 Identity and access (FR-AUTH)

| ID | Requirement | Prio |
|----|-------------|------|
| FR-AUTH-1 | The system shall authenticate users via the university SSO (OIDC). No local passwords. | M |
| FR-AUTH-2 | The system shall derive a user's department and base role (`STUDENT`/`STAFF`) from SSO claims on each login. | M |
| FR-AUTH-3 | A System Administrator shall be able to grant and revoke `RESOURCE_MANAGER` and `TECHNICIAN` roles scoped to a department. | M |
| FR-AUTH-4 | Every API operation shall enforce role- and department-based authorisation as defined in the OpenAPI spec (`x-roles`). | M |

### 4.2 Resource catalogue (FR-RES)

| ID | Requirement | Prio |
|----|-------------|------|
| FR-RES-1 | A Resource Manager shall create, update and retire resources of their department, with: name, type, category, description, location, capacity, booking policy, and optional required certification. | M |
| FR-RES-2 | Any authenticated user shall list and search resources by text, type, category, department and location. | M |
| FR-RES-3 | Retiring a resource shall prevent new bookings and cancel future active bookings with reason `RESOURCE_RETIRED`, notifying affected users. | M |
| FR-RES-4 | A resource shall expose its booking policy to users so they understand the rules before booking. | S |
| FR-RES-5 | A Resource Manager shall attach images and documents (manuals, safety sheets) to a resource. | C |

### 4.3 Availability (FR-AVL)

| ID | Requirement | Prio |
|----|-------------|------|
| FR-AVL-1 | A user shall view the availability of a resource for a time range (max 31 days), returned as free/busy intervals with remaining capacity. | M |
| FR-AVL-2 | A user shall search for resources of a category that have at least *N* free units for a given interval. | S |
| FR-AVL-3 | Availability shall not reveal the identity of other bookers to users without manager rights (privacy). | M |

### 4.4 Booking (FR-BKG)

| ID | Requirement | Prio |
|----|-------------|------|
| FR-BKG-1 | A user shall request a booking for a resource, interval and quantity, with an optional purpose text. | M |
| FR-BKG-2 | The system shall validate a request against all business rules (§5) and reject it with a specific machine-readable error code if any rule fails. | M |
| FR-BKG-3 | If the resource does not require approval and all rules pass, the booking shall be `CONFIRMED` immediately; otherwise it shall be `PENDING`. | M |
| FR-BKG-4 | Booking creation shall be idempotent: repeating a request with the same `Idempotency-Key` within 24 h returns the original result and creates no new booking. | M |
| FR-BKG-5 | A user shall list their own bookings filtered by state and time range. | M |
| FR-BKG-6 | A user shall cancel their own `PENDING` or `CONFIRMED` booking. Cancelling later than the resource's cancellation cutoff counts as a late cancellation (recorded, no strike in v1). | M |
| FR-BKG-7 | A user shall modify the time of a `PENDING` or `CONFIRMED` booking; this is treated as an atomic cancel-and-rebook (the original is kept if the new interval is not available). | S |
| FR-BKG-8 | When a request fails only because capacity is full, the user shall be able to join a waitlist; when capacity frees up, the first waitlisted user is notified and has 30 min to confirm. | C |

### 4.5 Approval (FR-APR)

| ID | Requirement | Prio |
|----|-------------|------|
| FR-APR-1 | A Resource Manager shall see all `PENDING` bookings for their department's resources, oldest first. | M |
| FR-APR-2 | A Resource Manager shall approve or reject a `PENDING` booking; rejection requires a reason. | M |
| FR-APR-3 | A `PENDING` booking not decided within 48 h, or by its start time (whichever comes first), shall become `EXPIRED` and release its capacity. | M |
| FR-APR-4 | Approval shall re-check eligibility at decision time (certification may have been revoked meanwhile). | M |

### 4.6 Usage: check-in, check-out, no-show (FR-USE)

| ID | Requirement | Prio |
|----|-------------|------|
| FR-USE-1 | The booker or a Technician shall check in a `CONFIRMED` booking from 15 min before start until 15 min after start. | M |
| FR-USE-2 | A `CONFIRMED` booking not checked in by start + 15 min shall become `NO_SHOW`, release remaining capacity, and add one strike to the booker. | M |
| FR-USE-3 | A user with ≥ 3 strikes in the last 30 days shall be suspended from creating new bookings for 14 days. | S |
| FR-USE-4 | A `CHECKED_IN` booking shall become `COMPLETED` at check-out or automatically at its end time. Early check-out releases the remaining time. | M |

### 4.7 Maintenance (FR-MNT)

| ID | Requirement | Prio |
|----|-------------|------|
| FR-MNT-1 | A Resource Manager or Technician shall create a maintenance block for a resource with a reason. | M |
| FR-MNT-2 | Creating a maintenance block that overlaps active bookings shall require explicit confirmation and then cancel those bookings with reason `MAINTENANCE`, notifying the users. | M |

### 4.8 Certifications and quotas (FR-POL)

| ID | Requirement | Prio |
|----|-------------|------|
| FR-POL-1 | A Resource Manager shall grant and revoke certifications to users, optionally with an expiry date. | M |
| FR-POL-2 | A Resource Manager shall configure weekly hour quotas per resource category and per base role. | S |
| FR-POL-3 | A user shall see their remaining quota for the current week. | S |

### 4.9 Notifications (FR-NOT)

| ID | Requirement | Prio |
|----|-------------|------|
| FR-NOT-1 | The system shall e-mail the booker when a booking is confirmed, rejected, expired, cancelled by the system, or marked no-show. | M |
| FR-NOT-2 | The system shall send a reminder 1 h before a confirmed booking starts. | S |
| FR-NOT-3 | The system shall notify Resource Managers of new pending requests (immediately or as a daily digest, configurable). | S |
| FR-NOT-4 | Notification delivery failures shall not fail or delay the booking operation that triggered them. | M |

### 4.10 Audit and reporting (FR-AUD / FR-REP)

| ID | Requirement | Prio |
|----|-------------|------|
| FR-AUD-1 | Every booking state change shall be recorded in an append-only audit log with actor, timestamp, previous state, new state and reason. | M |
| FR-AUD-2 | A Resource Manager shall view the audit history of any booking on their department's resources. | M |
| FR-REP-1 | A Resource Manager / Department Head shall get a utilisation report per resource and month: available hours, booked hours, used hours, no-show hours. | S |
| FR-REP-2 | Reports shall be exportable as CSV. | C |

---

## 5. Business rules and invariants (summary)

Full definitions, rationale and enforcement points are in [`specifications/business-rules.md`](specifications/business-rules.md).

**Invariants** are properties that must hold *at every point in time* for the stored data, under any concurrency:

| ID | Invariant |
|----|-----------|
| **INV-1** | For every resource and every instant *t*, the sum of `quantity` over active bookings covering *t* is ≤ the resource's `capacity`. **Capacity is never exceeded.** |
| **INV-2** | No active booking overlaps a maintenance block of the same resource. |
| **INV-3** | Every booking satisfies `start < end`, both aligned to 15 min, and `1 ≤ quantity ≤ capacity`. |
| **INV-4** | A user never has two active bookings on the same resource with overlapping intervals. |
| **INV-5** | A booking's state only changes along the state machine in `business-rules.md`; terminal states (`REJECTED`, `CANCELLED`, `EXPIRED`, `NO_SHOW`, `COMPLETED`) never change again. |
| **INV-6** | One `Idempotency-Key` per user maps to at most one booking. |
| **INV-7** | The audit log is append-only; every state change has exactly one audit entry. |

**Business rules** are checked when a booking is requested or approved:

| ID | Rule |
|----|------|
| BR-1 | Duration within the resource's `[minDuration, maxDuration]`. |
| BR-2 | Start is at least `minLeadTime` (default 0) in the future and at most `bookingWindowDays` (default 30) ahead. |
| BR-3 | If the resource requires a certification, the user holds a valid, unexpired one at request time *and* at approval time. |
| BR-4 | If the resource is restricted to departments, the user belongs to one of them. |
| BR-5 | The booking does not push the user above their weekly quota for the resource category. |
| BR-6 | The user is not suspended (FR-USE-3). |
| BR-7 | The resource is not retired. |

---

## 6. Non-functional requirements

Each NFR is refined into a measurable six-part scenario in [`specifications/quality-attribute-scenarios.md`](specifications/quality-attribute-scenarios.md).

| ID | Quality attribute | Requirement | Scenario |
|----|-------------------|-------------|----------|
| NFR-PERF-1 | Performance | Availability queries: p95 ≤ 300 ms, p99 ≤ 800 ms at 500 req/s. | QAS-1 |
| NFR-PERF-2 | Performance | Booking creation: p95 ≤ 500 ms at 100 req/s sustained. | QAS-2 |
| NFR-CONS-1 | Consistency / correctness | Under any concurrency INV-1…INV-7 hold; with 200 concurrent requests for the last free unit, exactly one succeeds. | QAS-3 |
| NFR-SCAL-1 | Scalability | Grow from 100 to 100,000 users by adding instances, without redesigning the booking core; throughput scales ≥ 70 % linearly up to 4 API instances. | QAS-4 |
| NFR-AVAIL-1 | Availability | 99.5 % monthly availability for booking and availability APIs during semester; RTO ≤ 15 min, RPO ≤ 1 min. | QAS-5 |
| NFR-REL-1 | Reliability | Failure of the notification channel or mail service must not affect booking operations; notifications are delivered at-least-once within 5 min after recovery. | QAS-6 |
| NFR-SEC-1 | Security | All endpoints authenticated (except health); authorisation enforced server-side; OWASP API Top 10 reviewed. | QAS-7 |
| NFR-PRIV-1 | Privacy | Other users' identities are visible only to managers / technicians of the owning department; personal data in audit logs retained ≤ 2 years. | QAS-7 |
| NFR-MAINT-1 | Maintainability / Modifiability | A new resource type or booking-policy rule can be added by changing ≤ 1 module plus tests, within 2 person-days. | QAS-8 |
| NFR-OBS-1 | Observability | Every request has a correlation ID; RED metrics (rate, errors, duration) per endpoint; an invariant-violation or error-rate alert fires within 5 min. | QAS-9 |
| NFR-USAB-1 | Usability | A first-time student can find and book a free resource in ≤ 2 min without help (UI out of course scope; measured on API-level flow + any thin client). | — |
| NFR-PORT-1 | Deployability | Whole system runs locally with one `docker compose up`; production target is Kubernetes. | — |
| NFR-TIME-1 | Correctness (time) | All times stored and exchanged in UTC (RFC 3339); clients render in Europe/… local time zone. DST transitions must not create or lose slots. | — |

### 6.1 Quality attribute priorities (initial)

To be confirmed with trade-off analysis and an ADR in Mission 01.

1. **Consistency of bookings** (INV-1): a double booking breaks the core promise.
2. **Availability** of booking during peak release times
3. **Performance** of availability search (read-heavy, ~20:1 read:write)
4. **Modifiability** (departments keep inventing new policies)
5. **Observability**
6. Scalability beyond the faculty stage

Known tension: strict consistency for INV-1 (serialised writes per resource) vs. availability/throughput under spike load. Caching availability (performance) vs. showing stale free slots (correctness of what users see). See QAS-1/QAS-3.

---

## 7. Assumptions and open questions

Decisions made here to remove ambiguity are marked **Assumption**. Each should be confirmed with the course instructor or a stakeholder. If one changes, update this file and the traceability matrix.

| ID | Question | Current assumption |
|----|----------|--------------------|
| OQ-1 | Does a `PENDING` booking hold capacity? | **Assumption: yes.** Otherwise two conflicting requests could both be approved. Pending bookings expire after 48 h (FR-APR-3). |
| OQ-2 | Do staff get priority over students (pre-emption)? | **Assumption: no pre-emption in v1.** Priority can be modelled via different quotas / booking windows per role. |
| OQ-3 | Recurring bookings (e.g. weekly teaching lab)? | **Out of scope for v1**, but the data model must allow a `seriesId` later. |
| OQ-4 | Can a booking span multiple resources atomically (room + projector)? | **No in v1.** One booking = one resource. |
| OQ-5 | Late cancellation penalties? | Recorded but no strike in v1. |
| OQ-6 | Time zone of the university? | Single time zone; stored in UTC. |
| OQ-7 | Are compute bookings tied to actual provisioning? | No (out of scope); reservation only. |
| OQ-8 | Can a manager override rules (e.g. book beyond quota for a visitor)? | **Assumption: yes**, via `override=true` with a mandatory reason, recorded in the audit log. INV-1…INV-4 can never be overridden. |
