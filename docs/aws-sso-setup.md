# AWS SSO Setup Guide

## Overview

Linkly uses AWS IAM Identity Center (SSO) to provide secure, centralised AWS access for the platform team. All platform engineers must authenticate using multi-factor authentication (MFA) and temporary credentials rather than long-lived IAM access keys.

## Permission Sets

| Permission Set | AWS Managed Policies | Session Duration |
|---|---|---|
| `PlatformEngineer` | `PowerUserAccess`, `IAMReadOnlyAccess` | 8 hours |
| `PlatformAdmin` | `AdministratorAccess` | 1 hour |

Engineers should use `PlatformEngineer` for day-to-day activities and switch to `PlatformAdmin` only when elevated permissions are required.

For the decision making behind these permissions, see [SSO Permission Sets](decisions/0002-sso-permission-sets.md).

## Prerequisites

- AWS CLI v2 installed.
- An active IAM Identity Center account.
- Membership of the `PlatformEngineer` group.
- A registered MFA device.

Verify that the AWS CLI is installed:

```bash
aws --version
```

## AWS Console Access

1. Navigate to the [Linkly AWS access portal](https://ssoins-753506fe64e938de.portal.eu-west-2.app.aws).
2. Sign in using your individual credentials.
3. Complete MFA authentication.
4. Select the Linkly AWS account.
5. Select the required permission set.

## AWS CLI Configuration

### 1. Configure the Engineering Profile

```bash
aws configure sso
```

Enter the following values when prompted:

| Prompt | Value |
|---|---|
| SSO session name | `linkly` |
| SSO start URL | `https://ssoins-753506fe64e938de.portal.eu-west-2.app.aws` |
| SSO region | `eu-west-2` |
| SSO registration scopes | `sso:account:access` |

Complete authentication through the browser and select the Linkly AWS account.

| Prompt | Value |
|---|---|
| Role | `PlatformEngineer` |
| Default client region | `eu-west-2` |
| Default output format | `json` |
| Profile name | `linkly-platform-engineer` |

### 2. Configure the Administrative Profile

```bash
aws configure sso
```

Reuse the existing `linkly` SSO session and select the Linkly AWS account.

| Prompt | Value |
|---|---|
| Role | `PlatformAdmin` |
| Default client region | `eu-west-2` |
| Default output format | `json` |
| Profile name | `linkly-platform-admin` |

### 3. Verify the Profiles

```bash
aws configure list-profiles
```

Both profiles should be listed:

```text
linkly-platform-engineer
linkly-platform-admin
```

The profile configuration is stored automatically in `~/.aws/config`. No manual access key configuration is required.

## Authenticating to AWS

Authenticate through SSO:

```bash
aws sso login --profile linkly-platform-engineer
```

Set the engineering profile as your active profile:

```bash
export AWS_PROFILE=linkly-platform-engineer
```

Verify your identity:

```bash
aws sts get-caller-identity
```

The returned ARN should contain `AWSReservedSSO_PlatformEngineer`.

## Switching Between Permission Sets

Both profiles share the same SSO session, allowing engineers to switch between permission sets without manually generating credentials.

### Engineering Access

```bash
export AWS_PROFILE=linkly-platform-engineer
```

### Administrative Access

```bash
export AWS_PROFILE=linkly-platform-admin
```

### Verify the Active Role

```bash
aws sts get-caller-identity
```

Return to the engineering profile once privileged operations are complete:

```bash
export AWS_PROFILE=linkly-platform-engineer
```

Alternatively, specify a profile for an individual command:

```bash
aws iam list-roles --profile linkly-platform-admin
```

## Terraform Authentication

Terraform can use the active AWS profile to obtain temporary credentials.

```bash
export AWS_PROFILE=linkly-platform-engineer
terraform plan
```

For authorised operations requiring elevated permissions:

```bash
export AWS_PROFILE=linkly-platform-admin
```

Routine infrastructure deployments should be performed through approved CI/CD workflows.

## Session Renewal and Logout

Temporary role credentials are refreshed automatically while the underlying SSO session remains valid.

If the SSO session expires, reauthenticate:

```bash
aws sso login --profile linkly-platform-engineer
```

To clear locally cached SSO sessions:

```bash
aws sso logout
```

## Troubleshooting

### Existing AWS Credentials

Previously exported AWS credentials may take precedence over the configured SSO profile. Remove them using:

```bash
unset AWS_ACCESS_KEY_ID
unset AWS_SECRET_ACCESS_KEY
unset AWS_SESSION_TOKEN
```

Set the required profile and verify your identity:

```bash
export AWS_PROFILE=linkly-platform-engineer
aws sts get-caller-identity
```

### Access Denied

Verify that the correct permission set is active:

```bash
aws sts get-caller-identity
```

Switch to the administrative profile only if the authorised operation requires elevated permissions.

## Security Requirements

- MFA is mandatory for all platform engineers.
- Human access must use individual IAM Identity Center accounts.
- Long-lived IAM user access keys are prohibited.
- Credentials must not be shared or committed to source control.
- Administrative permissions must only be used when required.

## References

- [AWS IAM Identity Center Documentation](https://docs.aws.amazon.com/singlesignon/latest/userguide/what-is.html)
- [AWS CLI SSO Configuration](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html)