# Traceability Matrix

> Mission 00 · Version 0.1
> Links every requirement → user story / acceptance criteria → API operation → design element → code → test.

**Status legend:** `SPEC` = specified (Mission 00) · `DES` = designed (M01) · `IMPL` = implemented (M02+) · `TEST` = automated test passing.
Design, code and test columns hold the **planned** location; update them when the artefact exists. A requirement is *done* only when its tests pass.

Planned module layout (to be confirmed by the Mission 01 ADR): `identity`, `catalog`, `booking` (core: availability, booking, approval, usage), `policy` (rules, quotas, certifications), `notification`, `reporting`, `audit`.

## 1. Functional requirements

| Req | Story / AC | API operation(s) | Design element (planned) | Code (planned) | Test (planned) | Status |
|-----|-----------|------------------|--------------------------|----------------|----------------|--------|
| FR-AUTH-1 | US-16 / AC-16.1 | all (bearerAuth) | API gateway / auth middleware | `services/identity/auth.py` | `tests/api/test_auth.py::test_no_token_401` | SPEC |
| FR-AUTH-2 | US-16 / AC-16.2 | `getCurrentUser` | identity: SSO claim mapping | `services/identity/claims.py` | `tests/unit/identity/test_claims.py` | SPEC |
| FR-AUTH-3 | — | (admin, v0.2) | identity: scoped roles | `services/identity/roles.py` | `tests/unit/identity/test_roles.py` | SPEC |
| FR-AUTH-4 | AC-7.3, AC-7.5, AC-9.4, AC-13.2, AC-15.3 | all (`x-roles`) | authorisation policy per endpoint | `services/*/api.py` deps | `tests/api/test_authz_matrix.py` (endpoint × role) | SPEC |
| FR-RES-1 | US-13 / AC-13.1, AC-13.2, AC-13.4 | `createResource`, `updateResource` | catalog module | `services/catalog/` | `tests/api/test_resources.py` | SPEC |
| FR-RES-2 | US-1 / AC-1.1, AC-1.2 | `listResources`, `getResource` | catalog search | `services/catalog/search.py` | `tests/api/test_resources.py::test_filter_*` | SPEC |
| FR-RES-3 | US-13 / AC-13.3 | `retireResource` | catalog → booking (cancel future) | `services/catalog/retire.py` | `tests/integration/test_retire_cancels.py` | SPEC |
| FR-RES-4 | US-1 / AC-1.3 | `getResource` | BookingPolicy schema | `services/catalog/schemas.py` | `tests/api/test_resources.py::test_policy_visible` | SPEC |
| FR-RES-5 | — | — (could) | — | — | — | SPEC |
| FR-AVL-1 | US-2 / AC-2.1, AC-2.3 | `getResourceAvailability` | booking: availability calculator | `services/booking/availability.py` | `tests/unit/booking/test_availability.py` | SPEC |
| FR-AVL-2 | — | `searchAvailability` | booking: availability search | `services/booking/availability.py` | `tests/api/test_availability_search.py` | SPEC |
| FR-AVL-3 | US-2 / AC-2.2 | `getResourceAvailability` | anonymised projection | `services/booking/availability.py` | `tests/api/test_availability.py::test_anonymous` | SPEC |
| FR-BKG-1 | US-3 / AC-3.1 | `createBooking` | booking service | `services/booking/service.py` | `tests/acceptance/test_us3_book.py` | SPEC |
| FR-BKG-2 | US-3 / AC-3.2–3.6 | `createBooking` | validator chain (ordered) | `services/policy/validators/` | `tests/unit/policy/test_validators.py` | SPEC |
| FR-BKG-3 | US-3 / AC-3.1, US-6 / AC-6.1 | `createBooking` | state machine | `services/booking/state_machine.py` | `tests/unit/booking/test_state_machine.py` | SPEC |
| FR-BKG-4 | US-4 / AC-4.1–4.3 | `createBooking`, `rescheduleBooking` | idempotency store | `services/booking/idempotency.py` | `tests/integration/test_idempotency.py` | SPEC |
| FR-BKG-5 | — | `listBookings`, `getBooking` | booking queries | `services/booking/queries.py` | `tests/api/test_bookings_list.py` | SPEC |
| FR-BKG-6 | US-9 / AC-9.1–9.4 | `cancelBooking` | state machine | `services/booking/state_machine.py` | `tests/acceptance/test_us9_cancel.py` | SPEC |
| FR-BKG-7 | — | `rescheduleBooking` | atomic cancel-and-rebook | `services/booking/service.py` | `tests/integration/test_reschedule.py` | SPEC |
| FR-BKG-8 | — | — (could) | waitlist | — | — | SPEC |
| FR-APR-1 | US-7 | `getApprovalQueue` | approval queue query | `services/booking/approval.py` | `tests/api/test_approval_queue.py` | SPEC |
| FR-APR-2 | US-7 / AC-7.1, AC-7.2 | `approveBooking`, `rejectBooking` | state machine | `services/booking/approval.py` | `tests/acceptance/test_us7_approval.py` | SPEC |
| FR-APR-3 | US-8 / AC-8.1, AC-8.2 | — (scheduled job) | expiry worker | `workers/expire_pending.py` | `tests/integration/test_expiry.py` | SPEC |
| FR-APR-4 | US-7 / AC-7.4 | `approveBooking` | validator chain reuse | `services/booking/approval.py` | `tests/acceptance/test_us7_approval.py::test_revoked_cert` | SPEC |
| FR-USE-1 | US-10 / AC-10.1, AC-10.2 | `checkInBooking` | state machine | `services/booking/usage.py` | `tests/unit/booking/test_check_in_window.py` | SPEC |
| FR-USE-2 | US-10 / AC-10.3 | — (scheduled job) | no-show worker | `workers/mark_no_show.py` | `tests/integration/test_no_show.py` | SPEC |
| FR-USE-3 | US-10 / AC-10.4 | `createBooking` | strike policy | `services/policy/strikes.py` | `tests/unit/policy/test_strikes.py` | SPEC |
| FR-USE-4 | US-10 / AC-10.5 | `checkOutBooking` | state machine + auto-complete worker | `services/booking/usage.py`, `workers/auto_complete.py` | `tests/unit/booking/test_check_out.py` | SPEC |
| FR-MNT-1 | US-11 / AC-11.1 | `createMaintenanceBlock`, `listMaintenanceBlocks` | maintenance in booking core | `services/booking/maintenance.py` | `tests/api/test_maintenance.py` | SPEC |
| FR-MNT-2 | US-11 / AC-11.2 | `createMaintenanceBlock` | transactional cancel | `services/booking/maintenance.py` | `tests/integration/test_maintenance_cancels.py` | SPEC |
| FR-POL-1 | US-6 / AC-6.2, AC-6.3 | `grantCertification`, `revokeCertification`, `listCertifications` | policy: certifications | `services/policy/certifications.py` | `tests/api/test_certifications.py` | SPEC |
| FR-POL-2 | US-12 / AC-12.1 | `listQuotaRules`, `replaceQuotaRules` | policy: quota | `services/policy/quota.py` | `tests/unit/policy/test_quota.py` | SPEC |
| FR-POL-3 | US-12 / AC-12.2, AC-12.3 | `getMyQuota` | policy: quota | `services/policy/quota.py` | `tests/api/test_quota_status.py` | SPEC |
| FR-NOT-1 | US-7 / AC-7.1, US-11 / AC-11.2 | — (events) | notification consumer | `services/notification/` | `tests/integration/test_notifications.py` | SPEC |
| FR-NOT-2 | US-14 / AC-14.1 | — (scheduled) | reminder worker | `workers/reminders.py` | `tests/integration/test_reminders.py` | SPEC |
| FR-NOT-3 | — | — (events) | notification consumer | `services/notification/` | `tests/integration/test_manager_digest.py` | SPEC |
| FR-NOT-4 | US-14 / AC-14.2 | `createBooking` | async outbox / queue | `services/booking/outbox.py` | `tests/fault/test_mail_down.py` | SPEC |
| FR-AUD-1 | US-15 / AC-15.1 | all state-changing ops | audit (same transaction) | `services/audit/` | `tests/integration/test_audit_complete.py` | SPEC |
| FR-AUD-2 | US-15 / AC-15.1, AC-15.3 | `getBookingAudit` | audit query | `services/audit/api.py` | `tests/api/test_audit.py` | SPEC |
| FR-REP-1 | US-15 / AC-15.2 | `getUtilizationReport` | reporting (read model) | `services/reporting/` | `tests/integration/test_utilization.py` | SPEC |
| FR-REP-2 | — | `getUtilizationReport` (text/csv) | reporting | `services/reporting/csv.py` | `tests/api/test_report_csv.py` | SPEC |

## 2. Invariants and business rules

| Rule | Story / AC | API operation(s) | Enforcement point (planned) | Test (planned) | Status |
|------|-----------|------------------|-----------------------------|----------------|--------|
| INV-1 | AC-3.2, AC-3.3, AC-5.1, AC-6.1 | `createBooking`, `rescheduleBooking`, `approveBooking`, `updateResource` | DB-level serialisation per resource (ADR in M01/M02) | property-based `tests/property/test_inv1_capacity.py`; concurrency `tests/load/race_last_unit.py`; runtime checker job | SPEC |
| INV-2 | AC-11.1, AC-11.2 | `createBooking`, `createMaintenanceBlock` | booking + maintenance in one transaction | `tests/property/test_inv2_maintenance.py` | SPEC |
| INV-3 | AC-3.4, AC-3.5 | `createBooking` | request validation + DB CHECK constraints | `tests/unit/booking/test_interval.py` | SPEC |
| INV-4 | AC-3.6 | `createBooking` | validator + DB constraint | `tests/unit/policy/test_self_overlap.py` | SPEC |
| INV-5 | AC-9.3 | all transition endpoints | state machine (single place) | `tests/property/test_state_machine.py` | SPEC |
| INV-6 | AC-4.1, AC-4.2 | `createBooking` | unique (userId, key) | `tests/integration/test_idempotency.py` | SPEC |
| INV-7 | AC-15.1 | all state changes | audit insert in same transaction | `tests/integration/test_audit_complete.py` | SPEC |
| BR-1 | AC-3.4 | `createBooking` | `validators/duration.py` | `tests/unit/policy/test_validators.py` | SPEC |
| BR-2 | AC-3.4 | `createBooking` | `validators/window.py` | `tests/unit/policy/test_validators.py` | SPEC |
| BR-3 | AC-6.2, AC-6.3, AC-7.4 | `createBooking`, `approveBooking` | `validators/certification.py` | `tests/unit/policy/test_validators.py` | SPEC |
| BR-4 | — | `createBooking` | `validators/department.py` | `tests/unit/policy/test_validators.py` | SPEC |
| BR-5 | AC-12.1, AC-12.3 | `createBooking` | `validators/quota.py` | `tests/unit/policy/test_quota.py` | SPEC |
| BR-6 | AC-10.4 | `createBooking` | `validators/suspension.py` | `tests/unit/policy/test_strikes.py` | SPEC |
| BR-7 | AC-13.3 | `createBooking` | `validators/resource_status.py` | `tests/unit/policy/test_validators.py` | SPEC |
| BR-8 | — | `createBooking` | `validators/quantity.py` | `tests/unit/policy/test_validators.py` | SPEC |
| BR-9 | AC-9.2 | `cancelBooking` | state machine | `tests/acceptance/test_us9_cancel.py` | SPEC |
| BR-10 | AC-10.4 | — (no-show worker) | `services/policy/strikes.py` | `tests/unit/policy/test_strikes.py` | SPEC |

## 3. Non-functional requirements

| NFR | Scenario | Design tactic (candidate, decided in M01+) | Verification (planned) | Mission | Status |
|-----|----------|-------------------------------------------|------------------------|---------|--------|
| NFR-PERF-1 | QAS-1 | Read model / Redis cache of availability, short TTL + invalidation on write | k6/Locust `performance/availability.js` | M06, M07 | SPEC |
| NFR-PERF-2 | QAS-2 | Index on (resource_id, tstzrange), short transactions | load test `performance/booking.js` | M06 | SPEC |
| NFR-CONS-1 | QAS-3 | Per-resource lock / serializable tx / exclusion constraint | `tests/load/race_last_unit.py`, property tests | M02, M12 | SPEC |
| NFR-SCAL-1 | QAS-4 | Stateless API, horizontal scaling, read replicas | scaling experiment `performance/scaled/` | M07 | SPEC |
| NFR-AVAIL-1 | QAS-5 | Replication + failover, health checks, retries with back-off | fault injection `tests/fault/db_failover` | M09, M10 | SPEC |
| NFR-REL-1 | QAS-6 | Transactional outbox + RabbitMQ, idempotent consumer | `tests/fault/test_mail_down.py` | M08, M09 | SPEC |
| NFR-SEC-1 | QAS-7 | OIDC, central authz policy, deny by default | `tests/api/test_authz_matrix.py`, OWASP checklist | M04, M05 | SPEC |
| NFR-PRIV-1 | QAS-7, AC-2.2 | Anonymous projections, 404 for others' bookings, retention job | `tests/api/test_privacy.py` | M04 | SPEC |
| NFR-MAINT-1 | QAS-8 | Validator chain (open/closed), module boundaries | change experiment + static analysis (coupling) | M03 | SPEC |
| NFR-OBS-1 | QAS-9 | Correlation IDs, RED metrics, invariant checker, alerts | alert test in staging | M11 | SPEC |
| NFR-PORT-1 | — | docker-compose → Kubernetes | CI smoke test | M02, M05 | SPEC |
| NFR-TIME-1 | — | UTC everywhere, tz-aware types | `tests/unit/test_dst.py` | M02 | SPEC |

## 4. Coverage check

- Every `M` (must) functional requirement has at least one acceptance criterion **or** an explicit planned test, except FR-AUTH-3 (admin UI-level, planned unit test only) and FR-BKG-5 (list), which should get Gherkin scenarios in v0.2.
- Every invariant has a planned property-based or concurrency test.
- Every API operation in `openapi.yaml` lists its requirements in `x-requirements`. **Reverse check:** an operation without a requirement is scope creep; a requirement without an operation or job is a gap.
