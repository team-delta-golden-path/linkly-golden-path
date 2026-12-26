# ADR-0000: Record significant decisions as ADRs

- **Status:** Accepted
- **Date:** 2026-12-03
- **Author(s):** Momo
- **Ticket:** TEAMDELTA-1

## Updates

**2026-12-26:**

- Added dated update notes to rule 5. ADRs 0004, 0005, 0007 and 0015 had already been edited in place.

## Context

We need to record why the Linkly platform is built the way it is, in a form Linkly can keep using after our engagement ends.

The key considerations influencing this decision are:

| Driver | Source | Weight |
| --- | --- | --- |
| Every significant decision written down in the repository, with the options considered | Linkly requirement | High |
| Squads run the platform without us after one quarter | Linkly requirement (Kemi, CTO) | High |
| Every change reviewed and on record: who asked, who approved, what changed | Stakeholder (Amara, head of security) | Medium |
| Cheap and quick to write, so it does not slow delivery | Our recommendation | Low |

## Options considered

### Option 1: ADR Markdown files in the repository (`docs/adrs/`)

- **Pros:** Lives next to the code; reviewed in the same pull requests; versioned with Git history; stays with Linkly at handover.
- **Cons:** Needs discipline to keep the index current.

### Option 2: Wiki or project-board pages

- **Pros:** Easy to edit; no pull request needed.
- **Cons:** Drifts away from the code; changes are not reviewed; may not survive handover.

### Option 3: Code comments and pull request descriptions only

- **Pros:** No extra files to maintain.
- **Cons:** Reasoning is scattered; the options considered and the trade-offs are lost.

### Comparison

| Driver | ADR files in repo | Wiki or board pages | Code comments and PRs only |
| --- | --- | --- | --- |
| In the repository, with options | Yes | No, outside the repo | Partly, options get lost |
| Survives handover | Yes, moves with the code | Partly, depends on the tool | Partly, hard to find |
| Reviewed and on record | Yes, through pull requests | No review step | Yes, but scattered |
| Cheap and quick | Yes | Yes | Yes |

## Decision

We have decided to record every significant decision as its own Markdown file in `docs/adrs/`, one decision per file, using [template.md](template.md).

This approach was chosen over the alternatives because it is the only option where decisions are reviewed, kept on record and handed over with the code. That matches Kemi's condition for the quarter:

> "After that, the squads need to be able to use it without you" (Kemi, CTO)

The format is not ours: the file layout comes from Michael Nygard's original ADRs, adr-tools and MADR, and the lifecycle from AWS Prescriptive Guidance (links below).

### When to write an ADR

Write one when a decision:

- changes what Linkly pays for AWS
- changes security, or who can access what
- changes how squads request, build or run services
- would take more than a day to undo

If in doubt, write one. A short ADR is better than a missing one.

### The rules

| Rule | Standard |
| --- | --- |
| Location | `docs/adrs/` in the platform repository |
| One decision per file | Never combine decisions. `README.md` in the folder is only the index |
| File name | `NNNN-verb-first-title.md`: four-digit number, lowercase, hyphens. Example: `0003-use-one-nat-gateway.md` |
| Numbering | Next free number, never reused, even if the ADR is rejected |
| Title | `# ADR-NNNN: <verb-first title>`, matching the file name |
| Sections | As in [template.md](template.md). Do not remove a section; write **None** or **TBD** instead |
| Status | **Proposed**, **Accepted**, **Rejected** or **Superseded by ADR-NNNN** |
| Index | Every ADR has a row in [README.md](README.md), added in the same pull request |

### Lifecycle

1. Copy `template.md` to `NNNN-verb-first-title.md` with the next free number. Set status **Proposed**.
2. Open a pull request. Link the Plane ticket. At least one other team member reviews.
3. If the review asks for changes, the ADR stays **Proposed** until they are made.
4. On merge, set status **Accepted** (or **Rejected**, keeping the file so the reasoning is not lost), and add the row to the index.
5. The decision in an accepted or rejected ADR is not rewritten. Typos and links can be fixed, and a dated note under **Updates** can record where the build differs. To change a decision, write a new ADR and mark the old one **Superseded by ADR-NNNN**.

Writing rules: British English; concise and technical; explain why, not how; official documentation over third-party sources; never invent figures, quotations or decisions; write **TBD** where something is not yet known.

## Consequences

- **Benefits:** This decision enables anyone at Linkly to see why the platform is built this way, without asking the engineers who built it.
- **Trade-offs:** By choosing this approach, we accept that each ADR takes 30 to 60 minutes to write, which we size into tickets.
- **Risks:** The primary risk is ADRs being written after the fact, or the index falling out of date.
- **Mitigations:** Reviewers reject a pull request that makes a significant decision without an ADR, or adds an ADR without updating the index.

## Cost implications

None. ADRs are stored in the existing GitHub repository.

## References

- [AWS Prescriptive Guidance: ADR process](https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html)
- [Michael Nygard: Documenting architecture decisions](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions)
- [Martin Fowler: Architecture Decision Record](https://martinfowler.com/bliki/ArchitectureDecisionRecord.html)
- [adr-tools](https://github.com/npryce/adr-tools)
- [MADR: Markdown Architectural Decision Records](https://adr.github.io/madr/)
- Linkly interview notes: Kemi (CTO), Amara (head of security)
- [ADR template](template.md)
- Ticket TEAMDELTA-1
