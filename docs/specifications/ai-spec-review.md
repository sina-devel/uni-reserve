# Mission 00 AI Challenge: Reviewing an AI-Generated Specification

> **Task (from the course):** Give an AI a deliberately vague problem statement (3–4 paragraphs) and ask it to produce a complete specification. Then act as the reviewer: find ambiguities, contradictions, forgotten requirements and invalid acceptance criteria. The lesson: AI fills missing information with assumptions, and unfounded assumptions are the most dangerous AI output.

**Status:** prompt prepared. The run and the review are to be done **by the team**, because the review itself is the exercise. Record results below and in `research/raw-data/m00-spec-review/`.

---

## 1. Vague problem statement (use exactly this text)

> Our university has a lot of shared equipment and rooms that people need to book. Right now every department does it differently, some with spreadsheets and some with paper lists, and there are often problems when two people think they have the same thing.
>
> We want a system where students and staff can see what is available and reserve it. Some things are more sensitive and somebody should check the request first. People should not be able to hog everything, and it would be good if we knew when people don't show up.
>
> The system should be fast and reliable because a lot of people will use it, especially at the start of the semester. It should work with the university login.
>
> Please write a complete software requirements specification for this system, including functional and non-functional requirements, user stories with acceptance criteria, and an API description.

## 2. Run log

| Field | Value |
|-------|-------|
| Date | |
| Model / tool & version | |
| Settings / harness (context given, files attached) | none except the prompt above |
| Output stored at | `research/raw-data/m00-spec-review/ai-spec-v1.md` |
| Reviewers | |

## 3. Review checklist

Compare the AI spec against our own (`requirements.md`, `business-rules.md`, `acceptance-criteria.md`). For each finding, note *what the AI assumed* and *whether anything in the prompt justified it*.

- [ ] Does it define what "available" means for multi-unit resources (capacity vs. single item)?
- [ ] Does it state the double-booking guarantee as an invariant, and does it address concurrency?
- [ ] Interval semantics: are adjacent bookings (10–12 and 12–13) a conflict?
- [ ] Does a pending request hold capacity? What happens if it is never decided?
- [ ] Who may approve, and is approval scoped by department?
- [ ] What does "hog" mean: is it quantified (quotas, max duration, booking window)?
- [ ] No-show: defined precisely (grace period), and what is the consequence?
- [ ] Are NFRs measurable ("fast" → a number, a percentile, a load)?
- [ ] Time zones, DST, slot granularity
- [ ] Privacy: who can see who booked what?
- [ ] Idempotency / retries for booking creation
- [ ] Maintenance / broken equipment
- [ ] Are acceptance criteria testable (concrete inputs and expected outputs) or vague ("system responds quickly")?
- [ ] Does the API spec agree with the user stories (missing endpoints, inconsistent fields)?
- [ ] Invented features nobody asked for (payments, mobile app, AI recommendations…)?

## 4. Findings

| # | Category (Ambiguity / Contradiction / Missing / Invalid AC / Unfounded assumption / Scope creep) | Location in AI spec | Finding | Severity (H/M/L) | Our resolution (link) |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |

## 5. Summary metrics (feed into research H3)

| Metric | Value |
|--------|-------|
| # requirements in AI spec | |
| # unfounded assumptions | |
| # contradictions with our spec | |
| # missing must-have requirements (vs. our FR-* M list) | |
| # acceptance criteria that are not testable | |
| Review time (person-minutes) | |

## 6. Lessons learned

*(3–5 bullet points)*
