# 30-minute time budget: request to live HTTPS with a dashboard

**Linkly requirement:** a developer asks for a new service and, within 30 minutes, it is live on HTTPS with a dashboard, with nothing done by hand.

Our plan estimates about **17 minutes** of automated work, leaving 13 minutes of slack for the request checks, approval and Terraform applies, which are not yet estimated (see ADR-0010). The timed demonstration starts from the service template. The slowest step is building the first image. Every number below is an estimate to be replaced with a measured time once each step is built.

| # | Step | What happens | Estimate | Measured |
| --- | --- | --- | --- | --- |
| 1 | Request | Developer fills in the new-service issue form (name, team, and optionally AWS resources and a source repo and commit) | 2 min | |
| 2 | Validate | GitHub Actions checks the form: allowed team, name format, name not taken. Posts the result on the issue | 1 min | |
| 3 | Checks and approval | Request pull request runs the Terraform checks, Checkov and plan, then waits for a second person to approve | TBD | |
| 4 | Create repo | Terraform creates the AWS resources and a new repo from the service template, with the shared pipeline already wired in | 1 min | |
| 5 | First build | Shared pipeline builds the image, scans it (critical = fail), makes the SBOM, pushes to ECR and signs it | 6 min | |
| 6 | GitOps entry | Automation pushes the service's dev entry to linkly-gitops | 1 min | |
| 7 | Deploy | Argo CD ApplicationSet sees the new file and syncs to dev (webhook, not the 3-minute poll) | 1 min | |
| 8 | Schedule | Pods start. If no node has room, EKS Auto Mode adds one | 2 min | |
| 9 | HTTPS | Traefik route goes live under the wildcard certificate and wildcard DNS record, so no new certificate or DNS wait per service | 1 min | |
| 10 | Dashboard | Grafana picks up the service dashboard and alerts from the shared Helm chart | 1 min | |
| 11 | Confirm | Automation checks the HTTPS URL returns 200 and posts the URL and dashboard link on the issue | 1 min | |
| | **Total** | | **17 min, plus step 3** | |

## Choices that keep it fast

- **Wildcard certificate and DNS record** (our recommendation): one certificate for `*.<domain>` issued once by cert-manager, so a new service never waits for a certificate (often 1 to 3 minutes, and rate-limited).
- **Argo CD webhook** (our recommendation): by default Argo CD checks Git every 3 minutes. A webhook makes it near-instant.
- **One shared pipeline and Helm chart** (Linkly requirement): nothing to write per service.

## What is outside the 30 minutes

- AWS resources a service needs (a queue or bucket) come through a reviewed PR. That waits for a second person to approve, so it is not part of the timed path. The service goes live first, and the resource follows.
- Promotion to prod needs an approved PR, by design. Someone other than the requester approves it.

## Risks to the time

| Risk | Effect | Fallback |
| --- | --- | --- |
| Large or slow image build | Step 5 could take 10+ minutes | Build cache in the pipeline, small base images |
| Cluster full and a new node is needed | Step 8 up to 3 to 4 minutes | Keep one node of spare room |
| Automation fails halfway | Could miss 30 minutes | Re-run resumes from the failed step (see ADR-0010) |
| Approval is slow | Could miss 30 minutes | The run waits up to 30 minutes and then ends. /retry resumes it after approval |
