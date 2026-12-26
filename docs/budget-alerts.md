# AWS Budget Alerting

## Overview

AWS budget alerting provides the delivery team with visibility of cloud expenditure, enabling early intervention and infrastructure teardown before exceeding the allocated AWS budget of $180. Of the original $200 project budget, $20 was allocated towards GitHub Team licensing.

## Architecture

```text
AWS Budgets
     │
     ▼
Amazon SNS (eu-west-2)
     │
     ▼
Amazon Q Developer in chat applications
     │
     ▼
Slack #budget-alerts
```

## Configuration

| Component | Configuration |
|---|---|
| Budget name | `linkly-monthly` |
| Budget amount | $180 |
| Budget type | Cost budget, resets monthly |
| Alert triggers | Actual spend at 50%, 80% and 100%, and forecast spend at 100% |
| SNS topic | `linkly-budget-alerts` |
| SNS topic type | Standard |
| SNS region | `eu-west-2` |
| Slack channel | `#budget-alerts` |
| Provisioning method | Terraform (`terraform/bootstrap/modules/budget-alerts` in linkly-platform) |

## Alert Thresholds

| Threshold | Expenditure | Expected response |
|---|---:|---|
| 50% | $90 | Review expenditure and projected costs. |
| 80% | $144 | Initiate infrastructure teardown. |
| 100% | $180 | Immediately escalate to the delivery team. |
| 100% forecast | $180 forecast | Check what is running and plan a teardown. |

The 80% threshold provides a $36 buffer to accommodate further expenditure and potential delays in AWS billing data.

## Implementation

Terraform in the bootstrap folder creates the SNS topic and its policy, the budget with its four alerts, and the Slack channel configuration. Change them there, not in the AWS Console. The Slack workspace is authorised once, by hand, in Amazon Q Developer in chat applications.

## Security

- AWS Budgets publishing permissions are restricted to the designated SNS topic and originating AWS account.
- Notification-specific IAM permissions are used instead of administrative access.

## Validation

A test notification was successfully delivered to the designated Slack channel through Amazon Q Developer, confirming that the notification delivery mechanism is operational.