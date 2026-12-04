# ADR-0001: Use a GitHub issue form and GitHub Actions as the front door

Status: Proposed  
Date: 2026-12-04  
Author(s): Humdaan Rafique  
Ticket: TEAMDELTA-2

## Context

We need to let Linkly developers request a new service themselves, instead of raising a ticket and waiting about two weeks.

The key considerations influencing this decision are:

| Driver | Source | Weight |
|---|---|---|
| Developers can request a service themselves | Linkly requirement | High |
| Nothing fancy | Stakeholder (CTO) | High |
| Linkly's team can maintain it after the engagement | Stakeholder (CTO) | High |
| Low running cost | Our recommendation | Medium |
| Clear record of who asked for what | Our recommendation | Medium |

## Options considered

### Option 1: GitHub issue form and GitHub Actions

Pros:

- No new servers to run
- Uses tools the team already works in
- The issue, pull request and run logs give a record

Cons:

- No service catalogue or portal
- GitHub issue forms are still in public preview
- We have to build retry and resume handling ourselves

### Option 2: Backstage

Pros:

- A web portal with a service catalogue
- Can be extended with plugins

Cons:

- A TypeScript application that Linkly would have to own, with a new main release every month
- Needs hosting, a PostgreSQL database and monitoring
- The audit trail needs configuring

A custom command-line tool was also rejected, because we would have to build it and keep it updated on every developer laptop.

## Comparison

| Driver | Option 1: GitHub form and Actions | Option 2: Backstage |
|---|---|---|
| Developers can request a service themselves | Yes, through a form | Yes, through a portal |
| Nothing fancy | Yes, no new application | No, a whole portal to run |
| Linkly's team can maintain it | Yes, workflows and a few scripts | Partly, needs TypeScript skills and regular upgrades |
| Low running cost | Yes, no new infrastructure | No, needs a database and compute |
| Clear record | Yes, issue, pull request and logs | Partly, needs configuring |
| Cost (eu-west-2) | $0 per month within the included Actions allowance | At least $26 per month for the database, plus compute and storage |

## Decision

We have decided to use a GitHub issue form for requests and GitHub Actions for the automation.

1. A developer submits the form, which adds the `new-service` label.
2. A workflow validates the fields.
3. The automation opens a request pull request, where the Terraform plan and the build and security checks run.
4. A second reviewer approves and merges.
5. The automation applies the Terraform and finishes setting up the service.

This approach was chosen over the alternative because it meets the CTO's request for nothing fancy, adds no new application to host or patch, and keeps everything reviewable in Git. Backstage would solve problems Linkly has not asked us to solve yet.

## Consequences

Benefits: This decision enables us to offer self-service quickly, with little to run and a record of every request.

Trade-offs: By choosing this approach, we accept that there is no service catalogue or portal, and that we write the retry and resume handling ourselves.

Risks: The primary risks associated with this decision are changes to the issue form syntax, automation that becomes hard to maintain, and a failed run leaving a service half built.

Mitigations: These risks will be mitigated by keeping the form small, testing the scripts and following ADR-0004.

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Issue form syntax changes during public preview | Low | Medium | Keep the form simple and test it after GitHub changes |
| Scripts become hard to maintain | Medium | Medium | Small scripts, tests and written documentation |
| A failed run leaves a half-built service | Medium | High | Resume design in ADR-0004 |

## Cost implications

The expected cost implications of this decision are:

- **GitHub Actions:** $0 while usage stays within the included allowance ($12, or 2,000 Linux minutes, a month on GitHub Free). After that, $0.006 per Linux minute.
- **Our estimate:** 20 requests a month at 20 minutes each is 400 minutes, which is within the allowance if other pipelines leave enough of it.
- **Backstage, for comparison:** a db.t4g.small PostgreSQL database in London is about $26 per month before storage and compute.

Prices are list prices checked on 2026-12-04 and should be confirmed before approval.

## References

- TEAMDELTA-2: Write ADRs for front door, ingress and GitOps
- TEAMDELTA-13: Build the new-service issue form
- ADR-0004: Resume failed new-service requests from where they stopped
