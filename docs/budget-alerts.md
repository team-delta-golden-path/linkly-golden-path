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
| Budget name | `linkly-project-budget` |
| Budget amount | $180 |
| Budget type | Cost budget |
| Alert trigger | Actual expenditure |
| SNS topic | `linkly-budget-alerts` |
| SNS topic type | Standard |
| SNS region | `eu-west-2` |
| Slack channel | `#budget-alerts` |
| Provisioning method | AWS Management Console |

## Alert Thresholds

| Threshold | Expenditure | Expected response |
|---|---:|---|
| 50% | $90 | Review expenditure and projected costs. |
| 80% | $144 | Initiate infrastructure teardown. |
| 100% | $180 | Immediately escalate to the delivery team. |

The 80% threshold provides a $36 buffer to accommodate further expenditure and potential delays in AWS billing data.

## Implementation

1. Created a dedicated Slack channel for budget notifications.
2. Created a standard Amazon SNS topic in `eu-west-2`.
3. Configured the SNS resource policy to permit AWS Budgets to publish notifications, restricted to the originating AWS account.
4. Configured a $180 cost budget with actual expenditure alerts at 50%, 80% and 100%.
5. Authorised the Slack workspace through Amazon Q Developer in chat applications.
6. Associated the SNS topic with the Slack channel configuration.

## Security

- AWS Budgets publishing permissions are restricted to the designated SNS topic and originating AWS account.
- Notification-specific IAM permissions are used instead of administrative access.

## Validation

A test notification was successfully delivered to the designated Slack channel through Amazon Q Developer, confirming that the notification delivery mechanism is operational.