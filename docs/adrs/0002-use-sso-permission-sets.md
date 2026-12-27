# ADR-0002: Use SSO permission sets for AWS access

- **Status:** Accepted
- **Date:** 2026-12-03
- **Author(s):** Salem
- **Ticket:** TEAMDELTA-9

## Updates

**2026-12-27 — Current IAM implementation (supersedes the operational description below)**

The original accepted SSO design is retained below as historical decision context. **IAM Identity Center, the `PlatformEngineer` and `PlatformAdmin` permission sets, and mandatory MFA are not the current implemented configuration.** The platform instead uses individual IAM users, the Terraform-managed `LinklyPlatformEngineers` IAM group and temporary AWS CLI credentials obtained using `aws login --profile <profile-name>`. MFA was left out of the IAM group migration (see merged platform PR #55). The checked Terraform does not enforce human MFA. As of this review, group membership and individual-user authentication settings cannot be verified from Terraform, which defines the group but does not provision the five users.

The group is managed by `terraform/bootstrap/modules/people-access`, with an **exclusive set of three attached policies**:

| Policy | Current purpose |
| --- | --- |
| `linkly-platform-engineers` (customer-managed) | Allows broad platform service actions (including `eks:*`, `ec2:*`, `dynamodb:*`), access to the Terraform state buckets, and explicitly denies `iam:CreateAccessKey`. |
| `LinklyTerraformIAMAccess` (customer-managed) | IAM read/list and limited creation, modification and passing of `linkly-*` roles and `linkly-*` policies, with a permissions-boundary requirement for role creation. |
| `SignInLocalDevelopmentAccess` (AWS-managed) | Supports the IAM-user `aws login` workflow. |

**EKS authorisation is distinct from AWS account permissions.** Both dev and prod `terraform.tfvars` configure five named IAM-user access entries associated with `AmazonEKSClusterAdminPolicy` at cluster scope, plus a cluster-admin entry for the GitHub Actions apply role. The pipeline plan role has `AmazonEKSAdminViewPolicy` scoped to selected namespaces. This does *not* mean the five users have AWS account-wide `AdministratorAccess`, but it does grant broad Kubernetes administration and fails to meet a strict "nobody has admin" interpretation.

**Automation does not use those user credentials.** GitHub Actions assumes AWS IAM roles using GitHub OIDC: the apply role is trusted for the `linkly-platform` `main` branch, the plan role for PRs, and the check-running role for its own read-only work. The attached permissions boundary explicitly denies IAM user/access-key/login-profile administration, creating roles without the boundary and specified changes to protected pipeline roles/policies. The provisioner still has broad platform permissions; this should not be described as complete least privilege.

**Rationale and trade-offs:** The implemented approach avoids static IAM access keys for the standard `aws login` workflow and enables centralised group policy management without operating Identity Center permission sets. In exchange, IAM users and group membership require account-side management; MFA enforcement is not evidenced in the checked code, users have broad EKS cluster-admin access, and service-action permissions remain broad. This is a **documented gap against Amara's original no-admin/no-long-lived-credentials goals**, not a claim that all security goals are met. Any later migration to IAM Identity Center or reduced Kubernetes privileges needs an explicit follow-up decision.

**Implementation references:** [group policies](https://github.com/team-delta-golden-path/linkly-platform/blob/main/terraform/bootstrap/modules/people-access/main.tf), [allowed actions](https://github.com/team-delta-golden-path/linkly-platform/blob/main/terraform/bootstrap/modules/people-access/variables.tf), [bootstrap composition](https://github.com/team-delta-golden-path/linkly-platform/blob/main/terraform/bootstrap/main.tf), [dev access](https://github.com/team-delta-golden-path/linkly-platform/blob/main/terraform/environments/dev/terraform.tfvars), [prod access](https://github.com/team-delta-golden-path/linkly-platform/blob/main/terraform/environments/prod/terraform.tfvars), [EKS access resource](https://github.com/team-delta-golden-path/linkly-platform/blob/main/terraform/modules/eks/main.tf), [GitHub OIDC roles and boundary](https://github.com/team-delta-golden-path/linkly-platform/blob/main/terraform/bootstrap/modules/github-oidc/main.tf), [bootstrap access guide](https://github.com/team-delta-golden-path/linkly-platform/blob/main/terraform/bootstrap/README.md), [IAM access migration PR #55](https://github.com/team-delta-golden-path/linkly-platform/pull/55).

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

- [IAM Identity Center permission sets](https://docs.aws.amazon.com/singlesignon/latest/userguide/permissionsetsconcept.html)
- Linkly interview notes: Amara (head of security)
- Ticket TEAMDELTA-9
