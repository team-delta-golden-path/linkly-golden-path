# 30-minute time budget: request to live HTTPS with a dashboard

**Linkly requirement:** a developer asks for a new service and, within 30 minutes, it is live on HTTPS with a dashboard, with nothing done by hand.

Our plan estimates about **17 minutes** of automated work, leaving 13 minutes of slack for the request checks, approval and Terraform applies, which are not yet estimated (see ADR-0010). The timed demonstration starts from the service template. The slowest step is building the first image. Every number below is an estimate to be replaced with a measured time once each step is built.

| # | Step | What happens | Estimate | Measured |
| --- | --- | --- | --- | --- |
| 1 | Request | Developer fills in the new-service issue form (name, team, and optionally AWS resources and a source repo and commit) | 2 min | |
| 2 | Validate | GitHub Actions checks the form: allowed team, name format, name not taken. Posts the result on the issue | 1 min | |
| 3 | Checks and approval | The request opens a pull request that runs the Terraform checks, Trivy and plan. A second person approves and merges it | TBD | |
| 4 | Create repo | Terraform creates the AWS resources and a new repo from the service template, with the shared pipeline already wired in | 1 min | |
| 5 | First build | Shared pipeline builds the image, scans it (critical = fail), makes the SBOM, pushes to ECR and signs it | 6 min | |
| 6 | GitOps entry | Automation pushes the service's dev entry to linkly-gitops | 1 min | |
| 7 | Deploy | Argo CD ApplicationSet sees the new file and syncs to dev (webhook, not the 3-minute poll) | 1 min | |
| 8 | Schedule | Pods start. If no node has room, EKS Auto Mode adds one | 2 min | |
| 9 | HTTPS | Traefik route goes live under the wildcard certificate and wildcard DNS record, so no new certificate or DNS wait per service | 1 min | |
| 10 | Dashboard | Grafana picks up the service dashboard and alerts from the shared Helm chart | 1 min | |
| 11 | Confirm | Automation checks the HTTPS URL returns 200 and posts the URL on the issue, with the dashboard path and how to open it (Grafana is internal) | 1 min | |
| | **Total** | | **17 min, plus step 3** | |

## Choices that keep it fast

- **Wildcard certificate and DNS record** (our recommendation): one ACM certificate per environment, issued once, so a new service never waits for a certificate.
- **Argo CD webhook** (our recommendation): by default Argo CD checks Git every 3 minutes. A webhook makes it near-instant.
- **One shared pipeline and Helm chart** (Linkly requirement): nothing to write per service.

AWS resources a service asks for (a queue, bucket or database) are in the same pull request as the service, so they are part of the timed path.

## What is outside the 30 minutes

- Promotion to prod is a separate PR with 2 approvals, by design.

## Risks to the time

| Risk | Effect | Fallback |
| --- | --- | --- |
| Large or slow image build | Step 5 could take 10+ minutes | Build cache in the pipeline, small base images |
| Cluster full and a new node is needed | Step 8 up to 3 to 4 minutes | Keep one node of spare room |
| Automation fails halfway | Could miss 30 minutes | A failed deploy is retried on the next run, or run **Deploy services (dev)** by hand |
| Approval is slow | Could miss 30 minutes | The pull request stays open until someone approves it. Ask the team for a review |
