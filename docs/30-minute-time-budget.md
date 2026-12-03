# 30-minute time budget: request to live HTTPS with a dashboard

**Linkly requirement:** a developer asks for a new service and, within 30 minutes, it is live on HTTPS with a dashboard, with nothing done by hand.

Our plan gets there in about **17 minutes**, leaving 13 minutes of slack. The slowest step is building the first image. Every number below is an estimate to be replaced with a measured time once each step is built.

| # | Step | What happens | Estimate | Measured |
| --- | --- | --- | --- | --- |
| 1 | Request | Developer fills in the new-service issue form (name, team, environments) | 2 min | |
| 2 | Validate | GitHub Actions checks the form: allowed team, name format, name not taken. Posts the result on the issue | 1 min | |
| 3 | Create repo | New repo made from the service template, with the shared pipeline already wired in | 1 min | |
| 4 | First build | Pipeline builds the image once, scans it (critical = fail), makes the SBOM, signs it, pushes to ECR | 6 min | |
| 5 | GitOps entry | Automation commits the service's values file and folder to the GitOps repo | 1 min | |
| 6 | Deploy | Argo CD ApplicationSet sees the new folder and syncs to dev (webhook, not the 3-minute poll) | 1 min | |
| 7 | Schedule | Pods start. If no node has room, EKS Auto Mode adds one | 2 min | |
| 8 | HTTPS | Traefik route goes live under the wildcard certificate and wildcard DNS record, so no new certificate or DNS wait per service | 1 min | |
| 9 | Dashboard | Grafana picks up the service dashboard and alerts from the shared Helm chart | 1 min | |
| 10 | Confirm | Automation checks the HTTPS URL returns 200 and posts the URL and dashboard link on the issue | 1 min | |
| | **Total** | | **17 min** | |

## Choices that keep it fast

- **Wildcard certificate and DNS record** (our recommendation): one certificate for `*.<domain>` issued once by cert-manager, so a new service never waits for a certificate (often 1 to 3 minutes, and rate-limited).
- **Argo CD webhook** (our recommendation): by default Argo CD checks Git every 3 minutes. A webhook makes it near-instant.
- **One shared pipeline and Helm chart** (Linkly requirement): nothing to write per service.

## What is outside the 30 minutes

- AWS resources a service needs (a queue or bucket) come through a reviewed PR. That waits for a second person to approve, so it is not part of the timed path. The service goes live first, and the resource follows.
- Promotion to prod needs an approved PR, by design.

## Risks to the time

| Risk | Effect | Fallback |
| --- | --- | --- |
| Large or slow image build | Step 4 could take 10+ minutes | Build cache in the pipeline, small base images |
| Cluster full and a new node is needed | Step 7 up to 3 to 4 minutes | Keep one node of spare room |
| Automation fails halfway | Could miss 30 minutes | Re-run resumes from the failed step (see front door failure handling ADR) |
