# 30-minute time budget: request to live HTTPS with a dashboard

The target is a new service live in dev on HTTPS with a dashboard within 30 minutes of the request. Human review is required; provisioning and deployment after merge are automated. Production promotion is outside this target.

The figures below are original planning estimates, not measured results or a guarantee. Approval, Terraform applies and repository initialisation need separate timing before the total can be validated.

| Step | What happens | Estimate | Measured |
| --- | --- | --- | --- |
| Request | Developer submits the issue form | 2 min | |
| Validate | Check team membership, name, source and resources | 1 min | |
| Checks and approval | Terraform checks, TFLint, Trivy IaC scan, plans and human review | TBD | |
| Provision | Apply AWS resources and create and initialise the service repository | TBD | |
| First build | Build, scan for high and critical vulnerabilities, generate SBOM, publish and sign | 6 min | |
| GitOps entry | Verify image and write dev values once prerequisites are ready | 1 min | |
| Deploy | Argo CD discovers the service folder and syncs the chart | 1 min | |
| Schedule | Start pods; EKS Auto Mode can provision capacity | 2 min | |
| HTTPS | Use the existing wildcard DNS and certificate | 1 min | |
| Dashboard | Grafana discovers the service dashboard | 1 min | |
| Confirm | Check Argo CD health, running digest and HTTPS health endpoint; report links on the issue | 1 min | |
| **Total** | **Partial estimate, excluding unestimated steps** | **15 min + TBD** | |

## Choices that keep it fast

- Existing wildcard DNS and ACM certificates avoid per-service certificate issuance.
- Shared build workflow and Helm chart avoid writing deployment configuration for every service.
- Image-ready events and successful infrastructure applies trigger deployment. Persistent request state allows the platform to reconcile readiness without keeping a workflow open while waiting for approval.

The Argo CD discovery estimate is not a verified webhook latency measurement. Grafana is available through its public HTTPS route with GitHub organisation authentication.

## Risks and recovery

| Risk | Effect | Response |
| --- | --- | --- |
| Slow approval or queued jobs | Target may be missed | Request a review and inspect workflow progress |
| Slow AWS provisioning or image build | Target may be missed | Measure apply and build stages separately |
| Insufficient cluster capacity | Pods wait for capacity | Inspect scheduling and node provisioning |
| Failed deployment | Service remains unavailable | Fix the cause and run **Deploy services (dev)** on main |
| Terraform failure | Resources may be partially provisioned | Resolve the failure and rerun the applicable apply workflow |

Record actual elapsed times from issue submission through successful verification, including waiting and provisioning. Do not count overlapping stages twice.

See [ADR-0010](adrs/0010-resume-failed-new-service-requests.md) for current orchestration and recovery behaviour.
