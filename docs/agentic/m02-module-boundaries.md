# Mission 02 AI Challenge: Do the Module Boundaries Really Contain Change?

> **Task (from the course):** Ask an AI: "For this monolith, propose the module boundaries." Then, for each proposal, show with a simple test whether the boundary really limits the effect of a change. Also evaluate AI-generated tests by running them, not by how the code looks.
> **Principle:** AI proposes a hypothesis, a human runs the experiment, evidence decides.

**Status:** §1–§2 define the experiment, and §4 contains the evaluation of the AI-generated M02 tests, already run. The AI boundary-proposal runs (§3) are to be done **by the team**, because judging them is the exercise. Store raw outputs in `research/raw-data/m02-boundaries/`.

---

## 1. Baseline: our boundaries (ADR-001)

| CampusFlow (course) | UniReserve module | Owns |
|---------------------|-------------------|------|
| `course` | `catalog` | GPU nodes, booking policy, certification types |
| `student` | `identity` | users, departments, scoped roles, authorisation |
| `enrollment` | `booking` | bookings, state machine, availability, idempotency, maintenance |
| — | `policy` | validator chain BR-1…BR-8, certifications, GPU-hour quotas |
| `notification` | `notification` | outbox, mail delivery |
| — | `audit` | append-only audit log |
| — | `platform` | shared kernel: DB session, clock, errors, logging, metrics |

The boundaries are checked in CI from Mission 02 on:

- `lint-imports` with 6 contracts (`.importlinter`): the layer order `booking → policy → catalog → identity → platform`; `audit` and `notification` as leaves; `policy` and `catalog` never import `booking`.
- `tests/unit/test_module_boundaries.py`: other modules may import a module only through its `api.py`.

## 2. Experiment design

### 2.1 Prompt (use exactly this text)

> For this monolith, propose the module boundaries. For each module, list what it owns, its public interface, and which other modules it may depend on.

Attach: `docs/requirements.md`, `docs/specifications/business-rules.md`, `docs/specifications/openapi.yaml`. Do **not** attach ADR-001, `architecture.md` or the code, because they contain our answer. Use ≥ 2 runs, each in a fresh session.

### 2.2 Change scenarios (the "simple tests")

For each boundary proposal, apply each change on a throwaway branch, then measure. A boundary **holds** for a change if only the module that owns the concept (plus its tests) has to change, and no other module's tests break.

| # | Change | Owner (expected) | Requirement |
|---|--------|------------------|-------------|
| C1 | New booking rule: max 2 active bookings per user per GPU class | `policy` | QAS-8 |
| C2 | Rename an internal catalog field (`gpu_model` → `accelerator_model` in the table and model) | `catalog` | NFR-MAINT-1 |
| C3 | Notifications get a different subject format and a second channel (log sink) | `notification` | FR-NOT-1 |
| C4 | Re-admit resource type `ROOM` (QAS-8b) | `catalog` | C-2, QAS-8b |
| C5 | Quota period changes from ISO week to calendar month | `policy` | FR-POL-2 |

How to measure, for every (proposal, change) pair:

```bash
git switch -c exp/<proposal>-<change>
# ... make the change ...
git diff --stat main -- services/ | awk '{print $1}' | cut -d/ -f2 | sort -u   # modules touched
lint-imports                                                                 # boundaries still hold?
pytest tests/unit tests/integration                                          # which tests broke?
```

For an AI proposal that differs from ours (e.g. it merges `booking` and `policy`, or puts quotas in `booking`), first move the code to match the proposal. Then run the same five changes. Example: if the AI puts `course` and `enrollment` (here: `catalog` and `booking`) in one module, make C2 and check whether booking's tests break.

### 2.3 Result table (to fill in)

| Proposal | C1 | C2 | C3 | C4 | C5 | Modules touched (sum) | Foreign tests broken (sum) |
|----------|----|----|----|----|----|-----------------------|----------------------------|
| Ours (ADR-001) | | | | | | | |
| AI run 1 | | | | | | | |
| AI run 2 | | | | | | | |

Cell format: `modules touched / foreign tests broken`, e.g. `1 / 0`.

## 3. AI run log (to fill in)

| Run | Date | Model / tool & version | Proposal (one line) | Differences to ADR-001 | Unfounded assumptions |
|-----|------|------------------------|---------------------|------------------------|-----------------------|
| 1 | | | | | |
| 2 | | | | | |

**Verdict:** _____ · What we took from the AI proposals: _____ · What we rejected, and on which evidence from §2.3: _____

## 4. Evaluating AI-generated tests by execution (done)

The Mission 02 code **and its tests** were drafted with an AI assistant. A test suite that passes says nothing about whether it would notice a bug. So each important rule was broken on purpose ("mutation"), one at a time, in a throwaway container, and the suite was run. A useful test suite must fail.

| Mutant | Rule broken | Result | Caught by |
|--------|-------------|--------|-----------|
| M1 | Node row lock removed (`FOR UPDATE` dropped in `catalog.lock_resource`) | **Caught**, but only in run 3 of 3: 3 confirmations, 10 of 8 GPUs booked | `tests/load/race_last_unit.py` |
| M2 | No audit entry on state transitions | **Caught** | `test_lifecycle.py::test_audit_history_has_one_entry_per_transition` |
| M3 | Quota rule BR-5 checked first instead of last | **Caught** | `test_validators.py::test_chain_order_matches_business_rules` |
| M5 | Late-cancellation flag inverted (BR-9) | **Caught** | `test_lifecycle.py::test_owner_cancels_and_late_cancellation_is_flagged` |
| M8 | Closed instead of half-open intervals in availability | **Caught** | `test_interval_and_availability.py` |
| M9 | Every user may view every booking (privacy) | **Caught** | `test_lifecycle.py::test_other_students_cannot_see_or_cancel` |
| M10 | Quota rule disabled | **Caught** | `test_validators.py::test_br5_counts_gpu_hours_not_hours` |
| M11 | Application pre-check for own overlap (INV-4) removed | **Survived, as intended:** the database exclusion constraint still rejects the request with `409 OVERLAPPING_OWN_BOOKING` | equivalent behaviour |
| M12 | Pending bookings expire after 480 h instead of 48 h | **Caught** | `test_worker_jobs.py::test_pending_booking_expires_after_48_hours` |

Reproduce with `docker compose --profile test run --rm tests sh scripts/mutation_check.sh` ([`scripts/mutation_check.sh`](../../scripts/mutation_check.sh): each mutant is a `sed` expression, and the file is restored afterwards).

**Findings**

1. **One race run is not evidence.** Without the lock, 2 of 3 runs still passed. The race window is small, so the race test must be repeated: CI runs it 5×, and the ADR-002 evidence uses 50 runs. This was not visible from reading the test code.
2. **Mutation testing also found a bug in the application.** The first mutation run failed with PostgreSQL "too many clients". The lazy engine initialisation in `services/platform/db.py` was not thread-safe: the first burst of concurrent requests created several connection pools. Fixed with a lock. The normal test suite had not shown this.
3. **Defence in depth works.** M11 shows that the database constraint alone keeps INV-4, with the same error code for the user.
4. Not covered yet: the per-user lock for quota across nodes (QAS-12) has no concurrency test. To do in M12.

## 5. Lessons learned (to fill in)

*(3–5 bullet points)*

---

## Document history

| Version | Date | Change | Produced by |
|---------|------|--------|-------------|
| 0.1 | 2026-12-17 | Experiment design, change scenarios, mutation evaluation of the M02 tests | Drafted with an AI assistant; mutation results produced by running the suite; **reviewed by: _____ (to fill in)** |
