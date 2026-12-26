# ADR-0013: Tag every AWS resource with its team, service, environment and cost centre

- **Status:** Accepted
- **Date:** 2026-12-06
- **Author(s):** Momo
- **Ticket:** TEAMDELTA-17

## Updates

**2026-12-26:**

- Terraform is scanned with Trivy, not Checkov. No check looks for missing tags yet.

## Context

Linkly requires every AWS resource to be "tagged with its team, service, environment and cost centre, so you can show what each team spends". Linkly's head of finance says the AWS bill "went up 40% this year and nobody can tell me which team spent it", and wants to know what each squad costs.

Our tagging standard (`docs/tagging.md`) currently uses `Team`, `Component`, `Environment`, `Project` and `ManagedBy`. It has no `Service` and no cost centre, while ADR-0008 and ADR-0009 already say log groups and secrets are tagged with team, service, environment and cost centre. This ADR closes that gap and records how per-team cost is shown.

Linkly has not given us its finance cost centre codes.

The key considerations influencing this decision are:

| Driver | Source | Weight |
| --- | --- | --- |
| Every resource tagged with team, service, environment and cost centre | Linkly requirement | High |
| Show what each team spends | Linkly requirement / stakeholder (Dan, head of finance) | High |
| Works now, without waiting on information Linkly has not given us | Our recommendation | High |
| Tags are set automatically, not remembered by hand | Our recommendation | High |
| Easy to change later if finance gives us its own codes | Our recommendation | Medium |

## Options considered

### Option 1: `CostCentre` set to the owning squad's name

Add `Service` and `CostCentre` to the standard. Each squad is its own cost centre, so `CostCentre` takes the squad's name (`links`, `analytics` and so on), and `platform` for the platform team's shared infrastructure. The mapping from squad to cost centre is kept in one place, so finance codes can replace the names later in one PR.

- **Pros:**
  - Meets the requirement today with values we already know
  - One cost centre per squad matches what finance asked for: cost per squad
  - Easy to validate: the allowed values are the squad list the front door already uses
- **Cons:**
  - Duplicates `Team` until finance gives us real codes
  - If finance's cost centres do not map one-to-one to squads, the mapping has to change

### Option 2: `CostCentre` set to finance-issued codes

Add `Service` and `CostCentre`, with `CostCentre` holding Linkly's own finance codes.

- **Pros:**
  - Matches Linkly's finance ledger directly
- **Cons:**
  - We do not have the codes, so every resource would carry a placeholder until we do
  - Blocks the tagging work on someone outside the platform team

### Option 3: No separate cost centre, use `Team`

Add `Service` only, and treat `Team` as the cost centre.

- **Pros:**
  - Fewest tags
- **Cons:**
  - Does not meet Linkly's requirement as written, which lists cost centre separately
  - No place to put finance codes later without retagging everything under a new key

### Comparison

| Driver | Option 1: squad name | Option 2: finance codes | Option 3: use `Team` |
| --- | --- | --- | --- |
| Team, service, environment and cost centre on every resource | Yes | Yes, once codes exist | No cost centre tag |
| Show what each team spends | Yes | Yes | Yes |
| Works now | Yes | No, codes unknown | Yes |
| Set automatically | Yes | Yes | Yes |
| Easy to change later | Yes, one mapping | Yes | No, new key needed |
| Cost (eu-west-2) | $0 | $0 | $0 |

## Decision

We have decided to **add `Service` and `CostCentre` to the tagging standard, with `CostCentre` set to the owning squad's name** (Option 1). It meets Linkly's requirement now, and changing to finance codes later is a change to one mapping, not a retag of every resource by hand.

| Key | Allowed values | Example | Set by |
| --- | --- | --- | --- |
| `Team` | `platform`, `links`, `analytics`, `accounts`, `growth`, `integrations`, `mobile` | `analytics` | Module `tags` input |
| `Service` | The service name from the front door, or `platform` for shared infrastructure | `click-worker` | Module `tags` input |
| `Environment` | `dev`, `prod` | `dev` | Provider `default_tags` |
| `CostCentre` | Same as `Team` until Linkly gives us finance codes | `analytics` | Module `tags` input, from the squad mapping |
| `Component` | As in `docs/tagging.md` (platform infrastructure only) | `networking` (dev VPC) | Module `tags` input |
| `Project` | `linkly` | `linkly` | Provider `default_tags` |
| `ManagedBy` | `terraform` | `terraform` | Provider `default_tags` |

Worked examples for real resources, including a squad's queue and the dev VPC, are in `docs/tagging.md`.

How per-team cost is shown:

1. `Team`, `Service`, `Environment` and `CostCentre` are activated as cost allocation tags in the management account.
2. Cost Explorer grouped by `CostCentre` shows spend per squad. Grouped by `Service` it shows spend per service.
3. Resources a squad asks for (queues, buckets, databases) carry that squad's tags, so they show under that squad.
4. Shared infrastructure (VPC, NAT gateway, EKS control plane, nodes, NLB) carries `CostCentre = platform`. Pods from several squads share the same nodes, so node cost is not split by these tags. Splitting it per squad needs split cost allocation data for EKS, using matching pod labels from the shared Helm chart. That is not part of this decision and is listed below as a follow-up.

## Consequences

- **Benefits:** Every squad-owned resource shows its squad, service and environment in the bill. ADR-0008 and ADR-0009 now match the standard. Finance codes can be adopted later without a new tag key.
- **Trade-offs:** By choosing this approach, we accept that `CostCentre` repeats `Team` for now, and that shared node cost shows as `platform` until split cost allocation is set up.
- **Risks:**

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| A resource is created without the new tags | Medium | Medium | Modules make `Team`, `Service` and `CostCentre` required inputs; code review rejects resources without them; a Checkov tag check is added with the infra pipeline (TEAMDELTA-38) |
| Resources created from inside the cluster (NLB, nodes) miss the tags | Medium | Medium | Set in Traefik's Service annotation and our NodeClass, as `docs/tagging.md` already plans |
| Finance's cost centres do not map one-to-one to squads | Low | Low | Change the squad mapping in one PR; tag values update on the next apply |
| Resources already created (state buckets, OIDC role) lack `Service` and `CostCentre` | High | Low | Add them in the next bootstrap change |

## Cost implications

None. Tags and cost allocation tags are free. New tags take up to 24 hours to appear on the cost allocation tags page and up to another 24 hours to become active after activation, so they should be added and activated early.

## References

- [Using user-defined cost allocation tags](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/custom-tags.html)
- [Using Kubernetes labels for cost allocation in EKS (split cost allocation data)](https://docs.aws.amazon.com/cur/latest/userguide/split-cost-allocation-data-kubernetes-labels.html)
- `docs/tagging.md` (tagging standard), ADR-0008 (log groups), ADR-0009 (secrets)
- Linkly interview notes: Dan, head of finance
- TEAMDELTA-38 (Checkov in the infra pipeline)

## Follow-ups

- Set up split cost allocation data for EKS, with `team`, `service` and `cost-centre` pod labels in the shared Helm chart, so node cost can be split per squad
- Ask Linkly whether finance uses its own cost centre codes
