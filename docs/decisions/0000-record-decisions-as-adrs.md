# ADR-0000: Record significant decisions as ADRs

- **Status:** Accepted
- **Date:** 2026-12-03
- **Author(s):** Momo
- **Ticket:** TEAMDELTA-1

## Context

We need to record why the Linkly platform is built the way it is, in a form Linkly can keep using after our engagement ends.

The key considerations influencing this decision are:

- **Linkly requirement:** every significant decision is written down in the repository, with the options considered.
- **Linkly requirement:** Linkly has funded the platform team for one quarter. After that, the squads must run the platform without us.
- Linkly's security lead wants every change reviewed and on record: who asked, who approved, what changed.

## Options considered

### Option 1: ADR Markdown files in the repository (`docs/decisions/`)

- **Pros:** Lives next to the code; reviewed in the same pull requests; versioned with Git history; stays with Linkly at handover.
- **Cons:** Needs discipline to keep the index current.

### Option 2: Wiki or project-board pages

- **Pros:** Easy to edit; no pull request needed.
- **Cons:** Drifts away from the code; changes are not reviewed; may not survive handover.

### Option 3: Code comments and pull request descriptions only

- **Pros:** No extra files to maintain.
- **Cons:** Reasoning is scattered; the options considered and the trade-offs are lost.

## Decision

We have decided to record every significant decision as a numbered ADR in `docs/decisions/`, using [template.md](template.md).

This approach was chosen over the alternatives because it is the only option where decisions are reviewed, kept on record and handed over with the code. That matches Kemi's condition for the quarter:

> "After that, the squads need to be able to use it without you" (Kemi, CTO)

A decision is significant if it changes cost, security or how squads use the platform, or would take more than a day to reverse.

How we work:

1. Copy `template.md` to `NNNN-short-title.md` with the next free number.
2. Open a pull request with status **Proposed**. One other team member reviews it.
3. Merge with status **Accepted**, and add a row to [README.md](README.md) in the same pull request.
4. Never change the choice in an accepted ADR. Write a new ADR and mark the old one **Replaced by ADR-NNNN**.

Writing rules: British English; concise and technical; explain why, not how; official documentation over third-party sources; never invent figures, quotations or decisions; write **TBD** where something is not yet known.

## Consequences

- **Benefits:** This decision enables anyone at Linkly to see why the platform is built this way, without asking the engineers who built it.
- **Trade-offs:** By choosing this approach, we accept that each ADR takes 30 to 60 minutes to write, which we size into tickets.
- **Risks:** The primary risk is ADRs being written after the fact, or the index falling out of date.
- **Mitigations:** Reviewers reject a pull request that makes a significant decision without an ADR, or adds an ADR without updating the index.

## Cost implications

None. ADRs are stored in the existing GitHub repository.

## References

- Linkly interview notes: Kemi (CTO), Amara (head of security)
- [ADR template](template.md)
- Ticket TEAMDELTA-1
