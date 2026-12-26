# ADR-0009: Use External Secrets Operator with AWS Secrets Manager

- **Status:** Accepted
- **Date:** 2026-12-04
- **Author(s):** Ibrahim Ali
- **Ticket:** TEAMDELTA-3

## Updates

**2026-12-26:**

- Database passwords do not go through the operator: each service reads its own from Secrets Manager with its own role.
- Only the `argocd` and `monitoring` namespaces can use the operator, so services cannot yet get other secrets through it.

## Context

Services on the platform will need application secrets, such as database passwords and third-party API keys. We are building the platform before Linkly's application code is available to us, so the specific secrets each service needs are not yet known.

Every service is deployed by Argo CD from Git, so secret values cannot be stored in Git. Kubernetes Secrets on their own are only base64-encoded, so we need a secure place to store secret values and a way to get them into the cluster.

AWS credentials are not part of this decision. Services access AWS resources through Pod Identity, so there are no AWS access keys to store. This addresses Linkly's head of security, who is "worried about the shared access key the Integrations squad still uses".

The key considerations influencing this decision are:

| Driver | Source | Weight |
| --- | --- | --- |
| Secret values are never stored in Git | Our recommendation | High |
| Each service can read only its own secrets | Linkly requirement | High |
| No long-lived AWS credentials | Linkly requirement / stakeholder (Amara, head of security) | High |
| Low operational load for the platform team after handover | Stakeholder (Kemi, CTO) | High |
| Spend is justified, not wasted | Stakeholder (Dan, head of finance) | High |
| Secrets survive tear-down between work sessions | Our recommendation | Medium |

## Options considered

### Option 1: External Secrets Operator with AWS Secrets Manager

Secret values are stored in AWS Secrets Manager. External Secrets Operator (ESO) runs in the cluster and syncs each secret one way, from Secrets Manager into a Kubernetes Secret in the service's namespace. Git only holds a reference to which secret to fetch, never the value.

- **Pros:**
  - Secrets Manager is fully managed by AWS, so there is no secrets server to run, back up or upgrade
  - Secret values stay out of Git
  - Access is controlled through IAM and Pod Identity, the same model as the rest of the platform, so each service can be limited to its own secrets
  - Low cost: $0.40 per secret per month
- **Cons:**
  - The synced copy in the cluster is still a Kubernetes Secret, so it relies on Kubernetes access control (RBAC) to stop other services reading it
  - ESO is one more controller running in the cluster
  - Ties secret storage to AWS
  - Fewer features than Vault, for example no dynamic secrets

### Option 2: HCP Vault Dedicated (Essentials tier)

Secret values are stored in a HashiCorp Vault cluster managed by HashiCorp, outside AWS. The Essentials tier is the cheapest production tier. The Development tier is for non-production use only, so it is not considered.

- **Pros:**
  - Managed by HashiCorp, so there is no Vault server to run ourselves
  - Rich feature set, including dynamic secrets and many secrets engines
  - Works across clouds, not only AWS
- **Cons:**
  - High cost: about $1,152 per month for a small cluster, plus $72.92 per month for every client that authenticates to Vault
  - A separate platform outside AWS, with its own access model to set up alongside IAM and Pod Identity
  - Still needs a component in the cluster to deliver secrets to pods
  - One more platform for a stretched platform team to learn and maintain

### Comparison

| Driver | Option 1: ESO + Secrets Manager | Option 2: HCP Vault Dedicated |
| --- | --- | --- |
| Secret values never stored in Git | Yes | Yes |
| Each service reads only its own secrets | Yes, through IAM and Pod Identity | Yes, through Vault policies |
| No long-lived AWS credentials | Yes, Pod Identity | Yes, but needs a separate Vault login method set up |
| Low operational load | Yes, managed by AWS, same access model as the platform | Partly, managed by HashiCorp but a separate platform to learn |
| Spend is justified | Yes, $0.40 per secret per month | No, about $1,152 per month plus $72.92 per client |
| Secrets survive tear-down | Yes, long-lived secrets | Yes, outside the cluster |
| Cost (eu-west-2) | $0.40 per secret per month + $0.05 per 10,000 API calls | ~$1,152 per month + $72.92 per client per month |

## Decision

We have decided to use External Secrets Operator with AWS Secrets Manager (Option 1). We rejected HCP Vault Dedicated (Option 2).

This approach was chosen over HCP Vault Dedicated mainly on cost and operational load. Vault's cheapest production tier costs about $1,152 per month before any client charges, while Secrets Manager costs $0.40 per secret per month. Linkly's head of finance "doesn't mind spending money, minds wasting it", and Vault's extra features do not justify that difference for our needs.

Secrets Manager is also fully managed by AWS and uses the same IAM and Pod Identity model as the rest of the platform. Vault would add a separate platform with its own access model for Linkly's platform team, who are "two engineers, both busy keeping the lights on", to learn and maintain after this quarter.

Vault's main advantages are dynamic secrets and support for multiple clouds. Linkly runs on AWS only, and we have no current need for dynamic secrets.

Alongside this, the team agreed:

- **Per-service access:** each service can read only its own secrets
- **Long-lived secrets:** secrets are not deleted at tear-down. This avoids the recovery window of up to 30 days that would block recreating secrets with the same names, and means secret values do not need to be re-entered after every rebuild
- **Tagging:** every secret is tagged with its team, service, environment and cost centre (Linkly requirement)
- **Secret layout:** TBD, as the secrets each service needs are not yet known

## Consequences

- **Benefits:** Secret values stay out of Git. Secret storage is fully managed by AWS, with nothing extra for the platform team to run. Each service can only read its own secrets, using the same IAM and Pod Identity model as the rest of the platform. Costs stay low. Secrets survive tear-down.
- **Trade-offs:** We accept that secret storage is tied to AWS, and that we do not get Vault features such as dynamic secrets. The synced copy in the cluster is a Kubernetes Secret, so we rely on Kubernetes access control to protect it.
- **Risks:** The process for first adding secret values to Secrets Manager is not yet decided. The synced Kubernetes Secret could be read by anyone with access to that namespace. Long-lived secrets could be deleted by mistake.

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| No agreed way to first add secret values to Secrets Manager | Medium | Medium | TBD: decide how secret values are added without storing them in Git or entering them by hand in the console |
| The synced Kubernetes Secret is read by someone with access to the namespace | Low | High | Restrict access to each namespace's secrets with Kubernetes RBAC. EKS encrypts all Kubernetes API data, including Secrets, at rest by default |
| Long-lived secrets are deleted during tear-down | Low | Medium | Keep secrets in their own Terraform state, separate from the stacks that are torn down |
| ESO stops running | Low | Medium | Existing Kubernetes Secrets remain in place, so running services are not affected. Only new or changed values stop syncing until ESO recovers |

## Cost implications

Prices are for eu-west-2 (London) for Secrets Manager, and pay-as-you-go list prices for HCP Vault Dedicated. Monthly figures assume 730 hours, as the platform runs 24/7 once handed over.

| Item | Rate |
| --- | --- |
| Secrets Manager, per secret | $0.40 per month |
| Secrets Manager API calls | $0.05 per 10,000 calls |
| HCP Vault Dedicated Essentials, small cluster | $1.57799 per hour |
| HCP Vault Dedicated Essentials, per client | $72.92 per month |

The number of secrets is TBD. As an illustration only, if each of Linkly's 8 services had one secret in each of `dev` and `prod`:

| Option | Calculation | Per month |
| --- | --- | --- |
| Option 1: Secrets Manager | 16 secrets × $0.40 | ~$6.40 |
| Option 1: API calls | 16 secrets × 24 hours × 30 days ≈ 11,500 calls, assuming ESO checks each secret hourly | ~$0.06 |
| Option 2: HCP Vault Dedicated | $1.57799 × 730 hours, before client charges | ~$1,152 |

Vault client charges come on top. Each service that authenticates to Vault counts as a client, so 8 services would add about $583 per month (8 × $72.92).

## References

- [AWS Secrets Manager pricing](https://aws.amazon.com/secrets-manager/pricing/)
- [HashiCorp, an IBM Company, pricing (HCP Vault Dedicated)](https://www.ibm.com/products/hashicorp/pricing)
- [HCP Vault Dedicated tiers and features](https://developer.hashicorp.com/hcp/docs/vault/get-started/deployment-considerations/tiers-and-features)
- [Default envelope encryption for all Kubernetes API data, Amazon EKS User Guide](https://docs.aws.amazon.com/eks/latest/userguide/envelope-encryption.html)
- [Delete an AWS Secrets Manager secret (recovery window)](https://docs.aws.amazon.com/secretsmanager/latest/userguide/manage_delete-secret.html)
- [External Secrets Operator, AWS Secrets Manager provider](https://external-secrets.io/latest/provider/aws-secrets-manager/)
- Linkly brief: README.md (GitOps, per-service permissions, tagging, no long-lived credentials)
- Linkly company notes: linkly/company.md (services, platform team)
- Linkly interview notes: linkly/interviews.md (Amara, Dan, Kemi)