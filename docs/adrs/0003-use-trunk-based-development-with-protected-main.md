# ADR-0003: Use trunk-based development with a protected main branch

- **Status:** Proposed
- **Date:** 2026-12-03
- **Author(s):** Momo
- **Ticket:** TEAMDELTA-11

## Context

We need to decide how code and configuration changes flow into Linkly's repositories, and how environments (dev, prod) are represented.

The key considerations influencing this decision are:

| Driver | Source | Weight |
| --- | --- | --- |
| Every AWS change comes through a reviewed pull request | Linkly requirement | High |
| Every change reviewed and on record: who asked, who approved, what changed | Stakeholder (Amara, head of security) | High |
| New service live in 30 minutes, nothing done by hand | Linkly requirement | High |
| Promote the same image from dev to prod | Our recommendation | Medium |
| Simple enough for squads to follow without us | Linkly requirement (Kemi, CTO) | Medium |

> "Fast is fine. Fast and unreviewed is not" (Amara, head of security)

## Options considered

### Option 1: Trunk-based development, environments as folders

One long-lived branch, `main`, in every repository. Work happens on short-lived branches merged by pull request. In `linkly-gitops`, each environment is a folder; promotion to prod is a pull request that changes the prod folder.

- **Pros:** One place to look for what is live; small, frequent changes; promotion is a reviewed, recorded change; matches how Argo CD ApplicationSets read folders.
- **Cons:** Relies on branch rules and review discipline; an unfinished feature must not be merged half-done.

### Option 2: GitFlow (develop, release and main branches)

- **Pros:** Familiar to many engineers; clear release branches.
- **Cons:** Long-lived branches drift and cause merge conflicts; more steps between a change and production, which works against the 30-minute goal; harder for squads to follow.

### Option 3: A branch per environment (dev branch, prod branch)

- **Pros:** Each environment maps to a branch.
- **Cons:** Promotion becomes a merge between branches, which carries unrelated changes along; branches drift, so dev and prod differ in ways nobody chose.

### Comparison

| Driver | Trunk-based, env folders | GitFlow | Branch per environment |
| --- | --- | --- | --- |
| Reviewed PR for every change | Yes | Yes | Yes |
| Clear record of what changed | Yes, one small PR per change | Partly, large release merges | Partly, merges carry unrelated changes |
| Supports 30 minutes to live | Yes | No, extra release steps | Partly |
| Same image promoted dev to prod | Yes, prod folder points at the same image tag | Partly | Partly, drift risk |
| Simple for squads | Yes, one branch | No | Partly |

## Decision

We have decided to use **trunk-based development**: `main` is the only long-lived branch in every repository, and environments are folders in `linkly-gitops`, not branches.

This approach was chosen over the alternatives because it gives the shortest reviewed path from change to production, which serves both the 30-minute requirement and the security lead's demand that every change is reviewed and recorded. GitFlow adds release steps that slow delivery without adding review. Branch-per-environment makes promotion a merge, so prod can pick up changes nobody approved for prod.

`main` is protected in every repository:

| Rule on `main` | Setting |
| --- | --- |
| Changes only through a pull request | Required |
| Approving reviews | 1, from someone other than the author |
| New commits after approval | Dismiss the approval; the latest push must be approved by someone else |
| Review conversations | Must be resolved before merging |
| Force-pushes and branch deletion | Blocked |
| Merge method | Squash merge only, so history stays one commit per pull request |
| Status checks | Required once CI exists for the repository (TBD per repository) |
| Bypass | Nobody, including owners. One exception is proposed in ADR-0010 and is not in force until the team, including the head of security, agrees it: a dedicated GitHub App on main in linkly-gitops only, used by the front door to write the dev entry for a new service. Prod still changes only through a reviewed pull request. TBD: break-glass procedure if `main` must be fixed urgently |
| Merged branches | Deleted automatically |

## Consequences

- **Benefits:** This decision enables a single, reviewed and recorded path to production for code, configuration and infrastructure.
- **Trade-offs:** By choosing this approach, we accept that every change, however small, waits for a second person. With a team of five at 3 to 4 hours a day, that can slow us down.
- **Risks:** The primary risks associated with this decision are reviews becoming a bottleneck, and rules not being enforced on private repositories until the organisation is on GitHub Team.

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Pull requests wait for review | Medium | Slower delivery | Small PRs; reviews picked up at the daily stand-up |
| Rules not enforced on private repos (GitHub Free) | High until upgraded | Direct pushes to `main` possible | Upgrade the organisation to GitHub Team, then apply the rules |
| Half-finished work merged to `main` | Low | Broken build or deploy | Keep branches small; required status checks once CI exists |

## Cost implications

The expected cost implications of this decision are **$4 per user per month** for GitHub Team, which is needed to enforce branch rules on private repositories. For 5 users: $20 per month. TBD: confirm the final user count, including any reviewer accounts.

## References

- [GitHub: About rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets)
- [GitHub: Available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)
- [GitHub pricing](https://github.com/pricing)
- [Argo CD: Best practices](https://argo-cd.readthedocs.io/en/stable/user-guide/best_practices/)
- [Trunk-based development](https://trunkbaseddevelopment.com/)
- Linkly interview notes: Amara (head of security), Kemi (CTO)
- Ticket TEAMDELTA-11
