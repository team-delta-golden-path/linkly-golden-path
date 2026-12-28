# AWS access

Platform engineers use individual IAM users in the Terraform-managed `LinklyPlatformEngineers` group. IAM Identity Center is not used.

## Sign in

Use a recent AWS CLI v2 and an existing IAM user with the required group membership.

```bash
aws login --profile <profile-name>
export AWS_PROFILE=<profile-name>
aws sts get-caller-identity
```

The login provides temporary credentials. The group explicitly denies creating IAM access keys. GitHub Actions uses separate IAM roles through GitHub OIDC rather than human credentials.

## Permissions

The group grants broad platform service permissions and restricted IAM role and policy management. Configured engineer access entries grant cluster-admin access in dev and prod EKS; this is distinct from AWS account-wide administrator access.

Some bootstrap changes require permissions beyond the engineering group. Human MFA enforcement is not defined in the checked Terraform, and individual user membership is managed outside that code.

See [ADR-0002](adrs/0002-use-sso-permission-sets.md) for the current implementation and its trade-offs, and the [bootstrap guide](https://github.com/team-delta-golden-path/linkly-platform/blob/main/terraform/bootstrap/README.md) for Terraform access and initialisation.
