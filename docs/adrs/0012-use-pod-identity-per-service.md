# ADR-0012: Give each service its own AWS role through EKS Pod Identity

- **Status:** Proposed
- **Date:** 2026-12-06
- **Author(s):** Momo
- **Ticket:** TEAMDELTA-17

## Context

Services on the platform will call AWS, for example the Analytics squad's `click-worker` reads from a queue. Each service needs AWS credentials to do that, and Linkly requires those permissions to be per service, scoped to that service's own resources.

Today the Integrations squad's `partner-api` uses a shared AWS access key from 2023. Linkly's head of security is "worried about the shared access key the Integrations squad still uses", and wants nobody to have admin, "not developers, not pipelines".

Two things about our platform shape the choice:

- We tear the cluster down between work sessions and rebuild it (ADR-0001). Whatever links a pod to its AWS role has to survive a rebuild without anyone editing IAM by hand.
- The front door creates new services without a ticket (ADR-0006, ADR-0010), so the AWS access for a new service has to be created by the same automation, in code, through a reviewed PR.

Each service runs in its own namespace per environment, named `<service>-<env>` (ADR-0005).

The key considerations influencing this decision are:

| Driver | Source | Weight |
| --- | --- | --- |
| Per-service AWS permissions with Pod Identity, scoped to that service's own resources | Linkly requirement | High |
| No long-lived AWS credentials | Linkly requirement / stakeholder (Amara, head of security) | High |
| Nobody has admin, not developers and not pipelines | Stakeholder (Amara, head of security) | High |
| Survives tear-down and rebuild of the cluster with no manual IAM changes | Our recommendation (ADR-0001) | High |
| Low operational load for the platform team after handover | Stakeholder (Kemi, CTO) | Medium |
| A new service's AWS access is created by the front door, in code | Our recommendation | Medium |

## Options considered

### Option 1: EKS Pod Identity, one IAM role per service per environment

Each service gets its own IAM role in each environment, for example `svc-click-worker-dev`. The role trusts the EKS service principal `pods.eks.amazonaws.com`. A Pod Identity association, created by Terraform, links that role to one Kubernetes service account in one namespace. Pods using that service account get short-lived credentials for that role, and no other pod can.

- **Pros:**
  - Named by Linkly as the mechanism to use
  - No IAM OIDC provider per cluster. The role's trust policy does not change when the cluster is rebuilt; only the association is recreated, and Terraform does that with the cluster
  - The Pod Identity Agent is built into EKS Auto Mode, so there is nothing extra to install (ADR-0001)
  - One role per service makes the blast radius one service, and each role's policy can name that service's own resources by ARN
  - Credentials are temporary and delivered by EKS; no keys to store or rotate
  - AWS recommends Pod Identity "whenever possible"
- **Cons:**
  - Only works on Amazon EKS, so it ties service access to EKS
  - More IAM roles to manage: one per service per environment

### Option 2: IAM roles for service accounts (IRSA), one role per service per environment

The same one-role-per-service model, but each role trusts the cluster's OIDC provider and names the service account in its trust policy.

- **Pros:**
  - Same per-service scope as Option 1
  - Works outside EKS too (self-managed Kubernetes, EKS Anywhere)
  - Widely documented and used for years
- **Cons:**
  - Every cluster has its own OIDC issuer URL. Each rebuild means a new IAM OIDC provider and an update to every service role's trust policy, which clashes with tearing down between sessions
  - Trust policies are limited in size, so one role can only trust a handful of service accounts
  - Linkly asked for Pod Identity by name

### Option 3: EKS Pod Identity, one IAM role per squad

Each squad gets one role, shared by all of its services, for example `team-analytics-dev`.

- **Pros:**
  - Fewer roles (six squads instead of one per service)
  - Simpler to set up for the first services
- **Cons:**
  - Fails Linkly's requirement: permissions are scoped to the squad, not the service. `reports-api` could read `click-worker`'s queue
  - A compromised service exposes every resource its squad owns
  - Harder to see from AWS's records which service did what

### Comparison

| Driver | Option 1: Pod Identity per service | Option 2: IRSA per service | Option 3: Pod Identity per squad |
| --- | --- | --- | --- |
| Per-service scope with Pod Identity | Yes | Partly, per service but not Pod Identity | No, per squad |
| No long-lived credentials | Yes | Yes | Yes |
| Nobody has admin | Yes, each role names its own resources | Yes | Partly, each role covers a whole squad |
| Survives rebuild with no manual IAM changes | Yes, only the association is recreated | No, new OIDC provider and trust policy updates each rebuild | Yes |
| Low operational load after handover | Yes | Partly, trust policies to maintain | Yes |
| Created by the front door in code | Yes | Yes | Yes |
| Cost (eu-west-2) | $0 | $0 | $0 |

## Decision

We have decided to use **EKS Pod Identity with one IAM role per service per environment** (Option 1).

This was chosen over IRSA because the role's trust does not depend on the cluster, which matters for a cluster we rebuild every session, and because Linkly asked for Pod Identity. It was chosen over a role per squad because only a role per service meets Linkly's requirement that a service can reach its own resources and nothing else.

How it works:

| Item | Convention | Example |
| --- | --- | --- |
| IAM role | `svc-<service>-<env>` | `svc-click-worker-dev` |
| Namespace | `<service>-<env>` (ADR-0005) | `click-worker-dev` |
| Kubernetes service account | `<service>`, created by the shared Helm chart | `click-worker` |
| Permissions | Only the actions the service needs, on that service's own resources by ARN | `sqs:ReceiveMessage` on `arn:aws:sqs:eu-west-2:<account>:click-worker-dev` |
| Permissions boundary | Every service role is created with the pipeline's permissions boundary attached | |

- The role, its policy and the Pod Identity association are created by the same Terraform module that creates the service's AWS resources, through the reviewed PR described in ADR-0010.
- A service with no AWS resources gets no role. Its pods get no AWS credentials.
- `partner-api` moves to its own role when it is onboarded, and the shared access key can then be removed.

## Consequences

- **Benefits:** No AWS keys anywhere in the platform. A service can only reach what its own role names. Rebuilding the cluster does not touch IAM roles, so tear-down stays safe and quick.
- **Trade-offs:** By choosing this approach, we accept that service access only works on EKS, and that the number of IAM roles grows with the number of services.
- **Risks:**

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Another workload in the same namespace uses the service account and gets the role | Low | High | One namespace per service per environment; Argo CD AppProjects and Kubernetes RBAC stop other teams deploying into it |
| A service policy is written too broadly, for example `sqs:*` on `*` | Medium | High | The Terraform module builds the policy from the resources requested, by ARN; code review rejects wildcards on `Resource` |
| The pipeline that creates service roles can create a role more powerful than itself | Medium | High | Permissions boundary on every role the pipeline creates; the gaps found in the current boundary are tracked in TEAMDELTA-62 |
| A pod does not get credentials after a rebuild because the association was not recreated | Low | Medium | Associations live in the same Terraform as the cluster, so a rebuild recreates them; add a check to the tear-down ticket (TEAMDELTA-18) that one service can still reach its own resources after a rebuild |

## Cost implications

None. IAM roles and policies are free, and we found no separate charge for EKS Pod Identity in AWS's documentation. The Pod Identity Agent is built into EKS Auto Mode, so it adds no add-on to run.

## References

- [Grant Kubernetes workloads access to AWS using Kubernetes Service Accounts (Pod Identity and IRSA compared)](https://docs.aws.amazon.com/eks/latest/userguide/service-accounts.html)
- [Learn how EKS Pod Identity grants pods access to AWS services](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html)
- [Set up the Amazon EKS Pod Identity Agent](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-agent-setup.html) ("built into EKS Auto Mode")
- Linkly interview notes: Amara, head of security; Kemi, CTO
- ADR-0001 (EKS Auto Mode, tear-down), ADR-0005 (namespaces), ADR-0006 and ADR-0010 (front door), ADR-0009 (ESO uses Pod Identity)
- TEAMDELTA-30 (build Pod Identity per service), TEAMDELTA-62 (pipeline boundary fixes)
