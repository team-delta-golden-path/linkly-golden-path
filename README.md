# linkly-golden-path
Self-service platform for Linkly: new service from request to live HTTPS in 30 minutes, every change through a reviewed PR.

## Request a new service

Developers request a new service with a GitHub issue form, without raising a ticket. See [service-issue-form](service-issue-form/README.md) for how it works and an example request.

## AWS Access

Platform engineers are IAM users in the `LinklyPlatformEngineers` group, and are cluster admins in dev and prod. Sign in with `aws login`, which gives temporary credentials. The group cannot create access keys.

```bash
aws login --profile <profile-name>
export AWS_PROFILE=<profile-name>
```

IAM Identity Center (SSO) is not used. [ADR-0002](docs/adrs/0002-use-sso-permission-sets.md) records the original plan.

## How we decide and what we promise

- [Decisions (ADRs)](docs/adrs/README.md): every significant decision, with the options we considered
- [30-minute time budget](docs/30-minute-time-budget.md): how a new service gets from request to live HTTPS in under 30 minutes
