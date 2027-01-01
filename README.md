<p align="center">
  <img src="assets/banner.png" alt="Linkly Golden Path" width="100%">
</p>

Request a new service through GitHub and follow its progress until it is live on HTTPS in dev with a Grafana dashboard. The platform aims to complete this within 30 minutes, including review and provisioning.

## How it works

```mermaid
flowchart LR
    form["New service form,<br/>checked automatically"] --> pr["Pull request in<br/>linkly-platform"]
    pr -- "Approved" --> repo["Repository<br/>created"]
    pr -- "Approved" --> infra["AWS resources<br/>created"]
    repo --> build["Image built,<br/>scanned and signed"]
    build --> live["Argo CD deploys to dev,<br/>live on HTTPS"]
    infra --> live

    classDef path fill:#FFCE2E,stroke:#0A5C43,stroke-width:2px,color:#10261E
    classDef done fill:#0A5C43,stroke:#FFCE2E,stroke-width:2px,color:#FFFFFF
    class form,pr,repo,infra,build path
    class live done
```

1. A developer submits a service request. GitHub Actions checks the name, team membership, source and requested AWS resources.
2. The platform opens a pull request in `linkly-platform`. A platform engineer reviews the checks and infrastructure plan before merging.
3. Terraform provisions the repository and resources. The shared build workflow builds, scans, publishes and signs the image.
4. Once the infrastructure and image are ready, the platform updates `linkly-gitops`. Argo CD deploys the service, and the platform posts the HTTPS address and dashboard link on the original issue.

## What's inside

| Path | What it does |
| --- | --- |
| `.github/ISSUE_TEMPLATE/` | The new service request form. |
| `.github/workflows/` | Request validation and tests. |
| `service-issue-form/` | Request validation, repository request logic and tests. |
| `docs/` | Architecture decisions, AWS access and deployment time budget. |

## How to use it

1. Open the [New service form](https://github.com/team-delta-golden-path/linkly-golden-path/issues/new?template=new-service.yml).
2. Choose your team, a Go or Python starter or your own code, and any AWS resources you need.
3. Submit the request and follow the issue comments. Edit the issue if validation fails.
4. Test the service in dev before requesting production promotion.

## Good to know

- Production promotion is separate and requires two approvals on the platform pull request.
- Failed dev deployments can be retried through **Deploy services (dev)** in `linkly-platform` after the cause is fixed.
- Platform engineers use temporary AWS CLI credentials through `aws login`, not IAM Identity Center.

## Learn more

- [Service request guide](service-issue-form/README.md)
- [AWS access](docs/aws-access.md)
- [30-minute time budget](docs/30-minute-time-budget.md)
- [Architecture decisions](docs/adrs/README.md)
- [Platform infrastructure](https://github.com/team-delta-golden-path/linkly-platform)
- [GitOps and production releases](https://github.com/team-delta-golden-path/linkly-gitops)
