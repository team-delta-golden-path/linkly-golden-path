# ADR-0011: Sign container images with cosign keyless and verify with Kyverno

- **Status:** Accepted
- **Date:** 2026-12-04
- **Author(s):** Ibrahim Ali
- **Ticket:** TEAMDELTA-14

## Context

We need to make sure only container images built by our pipeline can run in the cluster, so that a tampered or unknown image cannot reach production.

Today, any image in ECR, or any image referenced in a manifest, can run in the cluster. Someone with stolen AWS credentials that can push to ECR could push a tampered image under a normal-looking tag, and nothing would stop it being deployed. Being ready to explain how we would add image signing is a Linkly requirement for supply chain security. The ticket scoped the research to cosign for signing and Kyverno for verification.

**Current pipeline.** Pipelines are GitHub Actions reusable workflows released with version tags. Each service repository calls the reusable build workflow (the shared build workflow in ADR-0010). On a pull request, it builds the image and runs checks, but nothing is pushed. After a second reviewer approves and merges, the push to `main` starts it again, and it builds from the merged commit and pushes the image to ECR. A new service's first image is built the same way: once the front door request is approved, the front door commits the service setup to `main` in the new service repository, and that push starts the reusable build workflow (ADR-0010). The front door then writes the dev entry in linkly-gitops, and prod changes only through a reviewed pull request that uses the same image digest, after which Argo CD syncs prod. How later releases reach dev is still an open question in ADR-0010.

**Kyverno** is a policy engine for Kubernetes. It runs as an admission webhook: when a pod is created, the API server sends it to Kyverno, which allows or rejects it based on policies. For image verification, Kyverno checks that each image in the pod has a valid signature from a trusted signer before the pod is admitted. Pods already running are not affected, but any new or rescheduled pod is checked.

**Cosign** signs container images. Its keyless mode removes the long-lived private key: the GitHub Actions job gets an OIDC token from GitHub proving which workflow it is running, exchanges it with Sigstore's Fulcio for a short-lived certificate tied to that identity, signs the image by digest, and records the signature in Sigstore's public Rekor transparency log. When the signing job is a reusable workflow, the identity is the reusable workflow's file path at the release tag it was called at, not the branch of the repo that called it.

The key considerations influencing this decision are:

| Driver | Source | Weight |
| --- | --- | --- |
| Images are signed so only images built by our pipeline can run | Linkly requirement (supply chain security) | High |
| An image pushed to ECR with stolen credentials is blocked | Our recommendation | High |
| Low operational load for the platform team after handover | Stakeholder (Kemi, CTO) | High |
| Platform components (Traefik, Fluent Bit, External Secrets Operator, EKS system pods) keep running | Our recommendation | Medium |
| Supported, maintainable tooling | Our recommendation | Medium |
| Spend is justified, not wasted | Stakeholder (Dan, head of finance) | Medium |

## Options considered

### Option 1: cosign keyless signing + Kyverno verification

- **Pros:**
  - No signing key to store, rotate or revoke
  - The signature is tied to our reusable build workflow, so it proves the image came from our pipeline
  - Stolen AWS credentials cannot produce a valid signature, because they cannot get a GitHub OIDC token for our workflow
  - No signing fees
- **Cons:**
  - Depends on Sigstore's public services (Fulcio and Rekor) when signing and verifying
  - Our org, repo and workflow names appear in the public Rekor log
  - The signing identity shows which reusable workflow and release tag signed the image, not which branch called it, so the workflow itself must only sign on a push to `main`
  - Trust moves to the build workflow and its release tags: anyone who can change the workflow or create a release tag can affect what gets signed

### Option 2: cosign signing with a key in AWS KMS + Kyverno verification

- **Pros:**
  - The private key never leaves KMS
  - Signing does not depend on Fulcio, and verification can work without the public transparency log
  - Nothing has to be published to a public log
- **Cons:**
  - Anyone with `kms:Sign` permission on the key can sign any image, so trust depends on IAM being right
  - The team owns the key lifecycle: rotation, revocation, and updating the public key in the policy
  - Monthly key fee and per-request signing fees

### Comparison

| Driver | Option 1: keyless | Option 2: KMS key |
| --- | --- | --- |
| Images are signed so only images built by our pipeline can run | Yes, signature is tied to our reusable build workflow | Partly, any holder of `kms:Sign` can sign |
| Image pushed with stolen credentials is blocked | Yes, no OIDC token for our workflow | Partly, not if the credentials also allow `kms:Sign` |
| Low operational load | Yes, no key to manage | Partly, key rotation and public key distribution |
| Platform components keep running | Yes, with namespace scoping | Yes, with namespace scoping |
| Supported, maintainable tooling | Yes | Yes |
| Spend is justified | Yes, no signing fees | Yes, small key and request fees |
| Cost (eu-west-2) | $0 for signing | $1 per month per key + $0.15 per 10,000 Sign requests (eu-west-2 rate TBD) |

## Decision

We have decided to sign images with cosign keyless signing in the reusable build workflow after merge, and verify them in the cluster with a Kyverno `ImageValidatingPolicy` (Option 1). We rejected signing with a KMS key (Option 2).

This approach was chosen over a KMS key because it ties trust to the pipeline's identity rather than to whoever holds a key. That directly meets the main driver: a signature means "built by our reusable build workflow", not "signed by someone with key access". It also removes key management, which matters for Linkly's platform team, who are "two engineers, both busy keeping the lights on".

Within this approach:

**Sign only after merge to `main`, by digest, straight after the image is pushed to ECR.** After a push to `main`, the reusable build workflow builds the image from that commit, logs in to ECR by assuming the service's build role through GitHub's OIDC token, pushes the image, then signs the digest returned by the push. This covers both later releases and a new service's first image, where the push is the front door's setup commit. Pull request code has not been reviewed, so it must never get a valid signature. This matches Amara's position: "Fast is fine. Fast and unreviewed is not". Because the signing identity shows the reusable workflow and its release tag rather than the calling branch, the reusable workflow itself only signs when it was triggered by a push to `main`. Signing the digest rather than a tag means the signature covers exactly one image that cannot change. It also fits Linkly's requirement that each image is built once and promoted from `dev` to `prod`: each image is signed once and verifies in both environments.

**Scope the policy to Linkly namespaces only.** In Linkly namespaces, images must come from our ECR and be signed by our build workflow. Platform components are not built by our pipeline, so checking every image would block them and cause an outage. Checking only ECR images is not enough on its own, because an image from another registry deployed into a Linkly namespace would not be checked. This needs two rules: one restricting Linkly namespaces to our ECR, and one verifying signatures on those images.

**Use `ImageValidatingPolicy`.** It is built specifically for verifying image signatures and has been stable (v1) since Kyverno v1.17. `ClusterPolicy` is deprecated and is no longer executed from Kyverno v1.20, so it is not an option for a platform the team will maintain. The policy matches pods in Linkly namespaces using images from our ECR, uses Kyverno's AWS credential provider to read signatures from ECR, and rejects any image without a keyless signature whose identity is our reusable build workflow at a release tag and whose issuer is GitHub Actions.

**Audit first, then enforce, and fail closed.** Audit mode reports failures without blocking, so mistakes such as a wrong workflow identity or missing ECR access show up as reports rather than broken deployments. Once the audit reports are clean, we switch to enforce. The webhook fails closed, so if Kyverno is unavailable, new pods in Linkly namespaces are blocked rather than admitted unchecked. Failing open would remove the guarantee whenever Kyverno is down. Fail closed applies from the start, including during the audit period.

### Prerequisites before implementation

- Kyverno v1.20, or a release still receiving patches. From v1.18, Kyverno patches only the current and previous release
- The reusable build workflow only runs the signing step when it was triggered by a push to `main`
- The identity of the reusable build workflow: its file path at a release tag (`@refs/tags/v...`). The policy matches it with `subjectRegExp`, anchored to that exact workflow path so no other workflow can match
- Every service repository, including the workflow in the service template, calls the reusable build workflow at a release tag, never `@main`
- Release tags on the repo holding the reusable workflows are protected, so only the platform team can create them
- Each service has its own build role, created by the standard Terraform module (ADR-0010). Its trust policy allows only the `main` branch of that service repository through GitHub OIDC, and it can push only to that service's ECR repository
- Team access to a new service repository is granted only once its branch rules are on (ADR-0010)
- An IAM role for Kyverno's service account with at least `ecr:GetAuthorizationToken` and `ecr:BatchGetImage`, using EKS Pod Identity like the rest of the platform. Kyverno's documentation only describes IRSA, so a short spike confirms Pod Identity works before implementation. If it does not, Kyverno alone uses IRSA
- Outbound internet access from Kyverno to Sigstore (Rekor) through the regional NAT gateway
- cosign v3.1.3 or later, installed with `cosign-installer` v4. v3.1.0 was never published, and v3.1.3 fixes a verification bypass
- Branch protection on `main` and CODEOWNERS on `.github/workflows/`
- Third-party actions pinned to commit SHAs (Linkly requirement)
- Linkly namespaces labelled so the policy applies to them, including the namespace the front door creates for each new service

## Consequences

- **Benefits:** Only images built and signed by our pipeline run in Linkly namespaces. Stolen ECR push credentials alone cannot get an image running. There are no signing keys to manage. Each image is signed once and verifies in both dev and prod.
- **Trade-offs:** We accept a dependency on Sigstore's public services, a public record of our org, repo and workflow names in Rekor, and Kyverno becoming a critical component that the platform team must run and upgrade. Trust moves to the reusable build workflow and its release tags, so both must be protected. Kyverno checks which workflow signed the image, not which branch called it, so the "push to `main` only" rule lives in the workflow. Third-party images in platform namespaces are not covered. Verifying their upstream signatures is a possible future improvement.
- **Risks:** The primary risks are Kyverno or Sigstore being unavailable and blocking pods, configuration mistakes that block every image, and the signing workflow being misused.
- **Mitigations:** Audit mode before enforcing, multiple Kyverno replicas, alerting on Kyverno health, a runbook, and protection on the build workflow and its release tags.

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Sigstore is down when the pipeline runs, so signing fails | Low | Medium | Fails safe: nothing unsigned can run. Re-run the pipeline when Sigstore recovers |
| Kyverno is unavailable, so new and rescheduled pods in Linkly namespaces cannot start (EKS Auto Mode replaces nodes, which reschedules pods) | Low | High | Multiple Kyverno replicas across nodes, health alert, runbook. Scope limited to Linkly namespaces so platform components are unaffected |
| Kyverno cannot reach Sigstore when verifying, so pods are blocked | Low | High | Confirm outbound access through the NAT gateway during implementation. Covered by the health alert and runbook |
| Workflow identity in the policy does not match (renamed workflow file, unexpected tag format, a service repository calling the workflow at `@main`), so every image is blocked | Medium | High | Anchored `subjectRegExp` on the exact workflow path, the service template calls the workflow at a release tag, and Audit mode catches it before enforcing. Never use a wildcard identity across the org |
| A pull request run gets an image signed | Low | High | The reusable workflow only signs on a push to `main`, and pull request runs do not push to ECR |
| Code pushed to a new service repository before its branch rules are on gets signed | Low | High | Team access is granted in the same Terraform apply that switches on branch rules (ADR-0010) |
| A malicious change to the build workflow is released under a new tag and signs bad images | Low | High | Branch protection on `main`, CODEOWNERS on `.github/workflows/`, protected release tags, actions pinned to commit SHAs |
| An image built during the pull request run is reused and signed after merge | Low | High | The build workflow builds from the merged commit before pushing and signing |
| Init containers or sidecars in Linkly pods come from public registries and are blocked | Medium | Medium | Review the shared Helm chart. Audit mode reports them before enforcing |
| Kyverno does not find signatures stored in cosign v3's newer format | Low | High | Confirm in Audit mode during implementation |

## Cost implications

The expected cost implications of this decision are close to zero in direct fees, so it adds no meaningful spend against the team's $200 AWS budget. The real cost is cluster capacity and team time.

| Item | Cost | Basis |
| --- | --- | --- |
| cosign and Sigstore (Fulcio, Rekor) | $0 | Open-source tool and free public service, no account or billing |
| Kyverno licence | $0 | Open source |
| Kyverno compute | TBD | Default Helm requests with three admission controller replicas come to roughly 600m CPU and 576Mi memory across our 3 nodes. If the nodes have headroom, there is no extra cost. If not, EKS Auto Mode adds capacity, and that is where spend would come from |
| ECR storage for signatures | Negligible | A few KB per image |
| NAT gateway data processing | Negligible | Each verification sends kilobytes to Sigstore and ECR. eu-west-2 rate as in ADR-0007 |
| GitHub Actions minutes | Negligible | Signing adds a few seconds per build |

For comparison, Option 2 would add $1 per month per KMS key plus $0.15 per 10,000 Sign requests, and asymmetric key requests are excluded from the KMS free tier. The eu-west-2 rate is TBD.

## References

- [Kyverno ImageValidatingPolicy](https://kyverno.io/docs/policy-types/image-validating-policy/)
- [Kyverno policy types and status](https://kyverno.io/docs/policy-types/overview/)
- [Kyverno 1.17 release: CEL policy types, including ImageValidatingPolicy, reach v1](https://www.cncf.io/blog/2026/02/18/announcing-kyverno-1-17/)
- [Kyverno 1.18 release: patch support for the current and previous release only](https://kyverno.io/blog/2026/04/24/announcing-kyverno-release-1.18/)
- [Upgrading Kyverno: v1.20 no longer executes ClusterPolicy](https://kyverno.io/docs/installation/upgrading/)
- [Kyverno Helm chart default values](https://github.com/kyverno/kyverno/blob/main/charts/kyverno/values.yaml)
- [sigstore/cosign releases](https://github.com/sigstore/cosign/releases)
- [sigstore/cosign-installer](https://github.com/sigstore/cosign-installer)
- [AWS KMS pricing](https://aws.amazon.com/kms/pricing/)
- [Securing keyless cosign in GitHub Actions (third-party)](https://oneuptime.com/blog/post/2026-08-11-secure-keyless-cosign-github-actions-pull-requests/view)
- Related ADRs: ADR-0007 (NAT gateway), ADR-0010 (resume failed new-service requests)
- Linkly-golden-path architecture diagram
- Linkly company notes: linkly/company.md (platform team)
- Linkly interview notes: linkly/interviews.md (Amara, Kemi, Dan)