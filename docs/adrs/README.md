# Architecture decision records (ADRs)

Every significant decision about the Linkly platform, one file per decision, with the options we considered. The standard every ADR follows is in [ADR-0000](0000-record-decisions-as-adrs.md). New ADR: copy [template.md](template.md).

| # | Decision | Status | Date |
| --- | --- | --- | --- |
| [0000](0000-record-decisions-as-adrs.md) | Record significant decisions as ADRs | Accepted | 2026-12-03 |
| [0001](0001-keep-eks-auto-mode-and-tear-down-between-sessions.md) | Keep EKS Auto Mode, and run the platform only during work sessions | Accepted | 2026-12-03 |
| [0002](0002-use-sso-permission-sets.md) | Use SSO permission sets for AWS access | Accepted | 2026-12-03 |
| [0003](0003-use-trunk-based-development-with-protected-main.md) | Use trunk-based development with a protected main branch | Accepted | 2026-12-03 |
| [0004](0004-ingress.md) | Expose services through an NLB with Traefik and cert-manager | Accepted | 2026-12-04 |
| [0005](0005-gitops.md) | Generate Argo CD Applications with ApplicationSets from one folder per service | Accepted | 2026-12-04 |
| [0006](0006-front-door.md) | Use a GitHub issue form and GitHub Actions as the front door | Accepted | 2026-12-04 |
| [0007](0007-use-one-zonal-nat-gateway.md) | Use one zonal NAT gateway | Accepted | 2026-12-04 |
| [0008](0008-use-fluent-bit-ship-cloudwatch-logs.md) | Use Fluent Bit to ship container logs to CloudWatch Logs | Accepted | 2026-12-04 |
| [0009](0009-use-eso-with-secrets-manager.md) | Use External Secrets Operator with AWS Secrets Manager | Accepted | 2026-12-04 |
| [0010](0010-resume-failed-new-service-requests.md) | Resume failed new-service requests from where they stopped | Accepted | 2026-12-05 |
| [0011](0011-cosign-keyless-verify-kyverno.md) | Sign container images with cosign keyless and verify with Kyverno | Accepted | 2026-12-04 |
| [0012](0012-use-pod-identity-per-service.md) | Give each service its own AWS role through EKS Pod Identity | Accepted | 2026-12-06 |
| [0013](0013-tag-team-service-environment-cost-centre.md) | Tag every AWS resource with its team, service, environment and cost centre | Accepted | 2026-12-06 |
| [0014](0014-use-kube-prometheus-stack-in-cluster.md) | Use kube-prometheus-stack in the cluster for metrics and dashboards | Accepted | 2026-12-14 |
| [0015](0015-use-tailscale-private-eks-api.md) | Use Tailscale subnet routers on EC2 for private EKS API access | Accepted | 2026-12-19 |
