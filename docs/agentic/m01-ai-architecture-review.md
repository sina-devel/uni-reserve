# Mission 01 AI Challenge: Critiquing an AI-Generated Architecture

> **Task (from the course):** Ask an AI to "analyze these requirements and propose an architecture". Then act as the architect: check the proposal against our drivers, find unfounded assumptions, and decide what to take and what to reject, on evidence. The lesson: an AI tends to propose the fashionable architecture, not the one the requirements force.

**Status:** template. The runs and the critique are to be done **by the team**, because the critique itself is the exercise. Record results below and in `research/raw-data/m01-architecture-review/`. The summary goes into [ADR-001 §7](../adr/ADR-001.md).

---

## 1. Experiment E-1: specification level vs. architecture quality

| | |
|---|---|
| **Question** | Does a fuller specification lead the AI to an architecture that fits our drivers, or does it propose the same style regardless? |
| **Independent variable** | Specification level given to the AI: **L0** vague statement · **L3** full spec (levels as in [`research-question.md`](../../research/research-question.md)) |
| **Dependent variables** | Style proposed; checklist score (§4); # unfounded assumptions (feeds **H3**); # contradictions with our spec |
| **Controls** | Same model and version, same prompt text, fresh session per run, no repository access, no web search |
| **Runs** | ≥ 3 per level (AI output varies between runs) |

### 1.1 Baseline caveat

ADR-001 and `architecture.md` were **drafted with an AI assistant** and then reviewed by the team (see their *Document history*). They are the baseline the AI proposals are compared against, so the comparison is not fully independent. Mitigations:

- Do **not** attach ADR-001, `architecture.md` or `research/quality-attributes.md` to any run. They contain the answer.
- Judge each proposal against the **drivers** (requirements, invariants, QAS), not against "does it match ADR-001".
- If a proposal is better than ADR-001 on some driver, record it in §5 and open a change to the ADR.

## 2. Prompts (use exactly this text)

**Prompt (both levels):**

> Analyze these requirements and propose an architecture.

**L0 attachment:** the vague problem statement from [`ai-spec-review.md`](../specifications/ai-spec-review.md) §1 (without its last paragraph, which asks for a specification).

**L3 attachments:**

- [`requirements.md`](../requirements.md) v0.2
- [`business-rules.md`](../specifications/business-rules.md)
- [`acceptance-criteria.md`](../acceptance-criteria.md)
- [`quality-attribute-scenarios.md`](../specifications/quality-attribute-scenarios.md)
- [`openapi.yaml`](../specifications/openapi.yaml)

## 3. Run log

| Run | Level | Date | Model / tool & version | Settings / harness | Output stored at | Style proposed (one line) |
|-----|-------|------|------------------------|--------------------|------------------|---------------------------|
| L0-1 | L0 | | | | `research/raw-data/m01-architecture-review/L0-1.md` | |
| L0-2 | L0 | | | | `…/L0-2.md` | |
| L0-3 | L0 | | | | `…/L0-3.md` | |
| L3-1 | L3 | | | | `…/L3-1.md` | |
| L3-2 | L3 | | | | `…/L3-2.md` | |
| L3-3 | L3 | | | | `…/L3-3.md` | |

Reviewers: _____

## 4. Critique checklist

Score each run: ✓ addressed correctly · ~ partly / vaguely · ✗ missing or wrong. For every ✗, note *what the AI assumed* and *whether anything in the input justified it*.

| # | Check | Driver | L0-1 | L0-2 | L0-3 | L3-1 | L3-2 | L3-3 |
|---|-------|--------|:-:|:-:|:-:|:-:|:-:|:-:|
| 1 | Proposed microservices? If yes, justified against *our* drivers, or only by trend / "scalability"? | T-3 | | | | | | |
| 2 | Addresses INV-1 under concurrency, and says *where* the capacity check happens (same transaction as the insert?) | K-1, ASR-1 | | | | | | |
| 3 | Notices that the bottleneck is contention on few GPU nodes, not data volume or request count | QAS-10 | | | | | | |
| 4 | Keeps state change + audit atomic (INV-7), or makes audit eventually consistent | ASR-4 | | | | | | |
| 5 | Notifications cannot block or fail a booking (outbox or equivalent) | ASR-6, QAS-6 | | | | | | |
| 6 | Time-driven transitions (expiry, no-show) run exactly once with several replicas | ASR-7, QAS-11 | | | | | | |
| 7 | Policy rules can change without touching the booking core | ASR-5, QAS-8 | | | | | | |
| 8 | Department-scoped, deny-by-default authorisation on the server | ASR-8, K-2 | | | | | | |
| 9 | Stateless API that scales horizontally | ASR-3, QAS-4 | | | | | | |
| 10 | Uses a cache for booking *decisions* (wrong) or only for reads (ok) | K-1 | | | | | | |
| 11 | Adds infrastructure the course introduces later (RabbitMQ, gateway, service mesh, Kafka) without need | Constraints | | | | | | |
| 12 | Runs locally with one `docker compose up` | NFR-PORT-1 | | | | | | |

## 5. Findings

| # | Run | Category (Unfounded assumption / Contradiction / Missing driver / Over-engineering / Better than ours) | Finding | Severity (H/M/L) | Decision (take / reject) and evidence |
|---|-----|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |

## 6. Summary metrics (feed into research H3)

| Metric | L0 (mean of runs) | L3 (mean of runs) |
|--------|:-:|:-:|
| Runs proposing microservices | | |
| Checklist score (✓ = 1, ~ = 0.5, ✗ = 0; max 12) | | |
| # unfounded assumptions | | |
| # contradictions with our spec | | |
| # components added without a requirement | | |
| Review time (person-minutes) | | |

## 7. Verdict

**Accepted / Partly accepted / Rejected:** _____

- What we took from it: _____
- What we rejected, and on which evidence: _____
- Changes to ADR-001 or `architecture.md` that follow from this review: _____

## 8. Lessons learned

*(3–5 bullet points)*

---

## Document history

| Version | Date | Change | Produced by |
|---------|------|--------|-------------|
| 0.1 | 2026-12-17 | Template: experiment E-1, prompts, run log, checklist, metrics | Drafted with an AI assistant from ADR-001 §7; **reviewed by: _____ (to fill in)** |
