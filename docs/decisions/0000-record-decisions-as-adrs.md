# ADR-0000: Record significant decisions as ADRs

- **Status:** Accepted
- **Date:** 2026-12-03
- **Owner:** Momo
- **Ticket:** TEAMDELTA-1

## Context

Linkly requirement: every significant decision about the platform is written down in the repo, with the options we considered and why we chose what we did. Linkly's CTO wants to understand the platform without pulling engineers off their work, and Linkly's squads must run it on their own after our one-quarter engagement ends.

## Options considered

| Option | Cost | Pros | Cons |
| --- | --- | --- | --- |
| ADR markdown files in the repo (`docs/decisions/`) | Free | Lives next to the code, reviewed in the same PRs, versioned, survives handover | Needs discipline to keep the index current |
| Wiki or Plane Pages | Free | Easy to edit | Drifts from the code, not reviewed, may not survive handover |
| Comments in code and PR descriptions only | Free | No extra files | Scattered, options and trade-offs get lost |

## Decision

We record every significant decision as a numbered ADR in `docs/decisions/`, using `template.md`. A decision is significant if it changes cost, security, how squads use the platform, or would take more than a day to reverse.

How we work:

1. Copy `template.md` to `NNNN-short-title.md` with the next free number.
2. Open a PR with status **Proposed**. One other team member reviews.
3. Merge with status **Accepted**, and add a line to `README.md` in this folder.
4. Never edit an accepted decision's choice. Write a new ADR and mark the old one **Replaced by ADR-NNNN**.

## Consequences

- Anyone at Linkly can read why the platform is built this way.
- Each ADR costs 30 to 60 minutes to write. We size this into tickets.
- The index must be updated in the same PR, or the reviewer rejects it.
