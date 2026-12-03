# ADR-0002: Use SSO permission sets for AWS access

- **Status:** Accepted
- **Date:** 2026-12-03
- **Owner:** Salem
- **Ticket:** TEAMDELTA-9

## Context

The Linkly platform team requires secure AWS access without long-lived IAM credentials, while separating day-to-day engineering activities from privileged administrative operations.

## Decision

Use AWS IAM Identity Center with MFA and two permission sets assigned to the `PlatformEngineer` group.

| Permission Set | AWS Managed Policies | Session Duration |
|---|---|---|
| `PlatformEngineer` | `PowerUserAccess`, `IAMReadOnlyAccess` | 8 hours |
| `PlatformAdmin` | `AdministratorAccess` | 1 hour |

## Rationale

- **PowerUserAccess:** Enables routine infrastructure provisioning and management while restricting most IAM administrative operations.
- **IAMReadOnlyAccess:** Provides visibility into IAM roles and policies for troubleshooting without granting general modification permissions.
- **AdministratorAccess:** Enables privileged operations, including IAM configuration and infrastructure bootstrapping.
- **Session durations:** Eight hours supports a standard working day, while one hour limits the lifetime of individual privileged credentials.
- **Group-based assignments:** Simplifies onboarding, offboarding and centralised access management.

## Trade-offs

- AWS managed policies reduce initial maintenance overhead but provide broader permissions than custom least-privilege policies.
- All five platform engineers require administrative access during the bootstrap phase. Separate permission sets reduce routine exposure to administrative privileges but do not enforce strict least privilege.
- Granular permission restrictions are deferred until infrastructure requirements and operational responsibilities are established, avoiding unnecessary development bottlenecks during the bootstrap phase.

## Related Documentation

- [AWS SSO Setup Guide](../aws-sso-setup.md)