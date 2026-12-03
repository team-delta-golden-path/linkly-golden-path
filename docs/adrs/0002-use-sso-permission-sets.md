# ADR-0002: Use SSO permission sets for AWS access

- **Status:** Proposed
- **Date:** 2026-12-03
- **Author(s):** Salem
- **Ticket:** TEAMDELTA-9

## Context

We need to give the Linkly platform team secure access to AWS.

The key considerations influencing this decision are:

| Driver | Source | Weight |
| --- | --- | --- |
| No long-lived AWS credentials | Linkly requirement | High |
| Nobody has admin, not developers, not pipelines | Stakeholder (Amara, head of security) | TBD (Salem) |
| Separate day-to-day engineering from privileged operations | Our recommendation | TBD (Salem) |
| Easy onboarding and offboarding | Our recommendation | TBD (Salem) |

Linkly's head of security:

> "Last year someone made a bucket public by accident. It took us four days to notice." (Amara, head of security)

## Options considered

TBD (Salem): list at least two options with pros and cons, for example different permission-set designs or session lengths, then fill in the comparison table.

### Comparison

| Driver | Option 1 | Option 2 |
| --- | --- | --- |
| No long-lived credentials | TBD | TBD |
| Nobody has admin | TBD | TBD |
| Separates routine and privileged work | TBD | TBD |
| Easy onboarding and offboarding | TBD | TBD |

## Decision

We have decided to use AWS IAM Identity Center with MFA and two permission sets assigned to the `PlatformEngineer` group.

| Permission set | AWS managed policies | Session duration |
| --- | --- | --- |
| `PlatformEngineer` | `PowerUserAccess`, `IAMReadOnlyAccess` | 8 hours |
| `PlatformAdmin` | `AdministratorAccess` | 1 hour |

This approach was chosen over the alternative(s) because:

- **PowerUserAccess** enables routine infrastructure provisioning and management while restricting most IAM administrative operations.
- **IAMReadOnlyAccess** provides visibility into IAM roles and policies for troubleshooting without granting general modification permissions.
- **AdministratorAccess** enables privileged operations, including IAM configuration and infrastructure bootstrapping.
- **Session durations:** eight hours supports a standard working day, while one hour limits the lifetime of individual privileged credentials.
- **Group-based assignments** simplify onboarding, offboarding and centralised access management.

TBD (Salem): contrast directly with the options above.

## Consequences

- **Benefits:** This decision enables us to work without long-lived access keys and to manage access by group.
- **Trade-offs:** By choosing this approach, we accept that AWS managed policies are broader than custom least-privilege policies. All five platform engineers require administrative access during the bootstrap phase; separate permission sets reduce routine exposure to administrative privileges but do not enforce strict least privilege. This conflicts with Linkly's head of security, who wants nobody to have admin. TBD (Salem): how we balance this, and when admin is removed.
- **Risks:** TBD.
- **Mitigations:** Granular permission restrictions are deferred until infrastructure requirements and operational responsibilities are established, avoiding unnecessary bottlenecks during the bootstrap phase.

## Cost implications

None expected. TBD (Salem): confirm against the [IAM Identity Center](https://aws.amazon.com/iam/identity-center/) pricing information.

## References

- [AWS SSO setup guide](../aws-sso-setup.md)
- [IAM Identity Center permission sets](https://docs.aws.amazon.com/singlesignon/latest/userguide/permissionsetsconcept.html)
- Linkly interview notes: Amara (head of security)
- Ticket TEAMDELTA-9
