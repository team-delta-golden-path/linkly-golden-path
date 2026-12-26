# ADR-0015: Use Tailscale subnet routers on EC2 for private EKS API access

- **Status:** Accepted
- **Date:** 2026-12-19
- **Updated:** 2026-12-23 (routers join with an OAuth client instead of auth keys, TEAMDELTA-113)
- **Updated:** 2026-12-26 (a workflow now rebuilds a lost router, TEAMDELTA-114)
- **Author(s):** Ibrahim Ali
- **Ticket:** TEAMDELTA-98

## Context

We need a private way to reach the EKS API in dev and prod, so that neither cluster's API is reachable from the internet. Both clusters were originally created with a public endpoint (`endpoint_public_access = true`, open to `0.0.0.0/0`) so that GitHub-hosted runners could reach them for Helm installs (TEAMDELTA-88). Every request still needed AWS sign-in and an EKS access entry, but the API was reachable from anywhere.

Two groups need access. Platform engineers need to run kubectl from their laptops. The pipeline needs the API on every plan, apply and destroy, because Terraform installs the platform add-ons with the Helm provider.

The key considerations influencing this decision are that both APIs are private from the first deploy, that environments are torn down between working sessions and rebuilt from scratch by the pipeline (ADR-0001), and that cost stays as low as possible.

| Driver | Source | Weight |
| --- | --- | --- |
| The cluster API is not reachable from the internet, so a leaked credential alone is not enough | Stakeholder (Linkly CTO, TEAMDELTA-94) | High |
| Engineers can run kubectl from a laptop | Stakeholder (Linkly platform engineers, TEAMDELTA-98) | High |
| The pipeline can reach the API for Helm plan, apply and destroy | Our recommendation | High |
| Works on the first deploy and every rebuild with no manual steps | Our recommendation | High |
| No long-lived secrets in the repo or Terraform state | Our recommendation | Medium |
| Low monthly cost | Our recommendation | Medium |
| Access still works when the cluster is unhealthy | Our recommendation | Low |

## Options considered

### Option 1: Tailscale subnet router on EC2, one per environment

A t4g.micro instance in a private subnet of each VPC joins the team's tailnet and advertises that VPC's range (`10.1.0.0/16` for dev, `10.0.0.0/16` for prod). Laptops and pipeline runners on the tailnet reach the private API through it.

- **Pros:** Created through the AWS API, so it exists before the cluster and Helm need it. Outbound connections only, with no inbound ports and no public IP. Works for laptops and for CI (`tailscale/github-action`, using workload identity federation, so there is no stored key). Independent of cluster health. Lowest cost of the working options.
- **Cons:** One more instance per environment to run. A single router per environment, in one AZ. Tailscale auth keys expire after 90 days at most, so each router joins with an OAuth client secret instead, which does not expire and has to be kept safe. Adds a third-party dependency (Tailscale). The free Personal plan is for non-commercial use only. t4g.nano (0.5 GB) is too small: dnf runs out of memory installing Tailscale, so t4g.micro is the smallest size that works.

### Option 2: Tailscale inside the cluster (Tailscale Kubernetes operator)

Run the router as pods in each cluster, installed by Helm.

- **Pros:** Keeps everything in Kubernetes. No separate instance. No extra AWS cost, because it runs on existing nodes.
- **Cons:** Bootstrap problem. With the API private from day one, Helm needs the API to install Tailscale, but the API is only reachable through Tailscale, so the first deploy and every rebuild after a teardown would fail at the Helm step. It could be bootstrapped by opening the public endpoint for the first install and closing it again with a second apply, but the team agreed this is too much effort, and the API would be public during every rebuild, which is what we are trying to remove (discussion, 16 December 2026). Access is also lost whenever the cluster itself is broken.

### Option 3: Bastion host with SSM port forwarding

- **Pros:** No third-party service. A t4g.nano is enough, because nothing needs installing.
- **Cons:** Each engineer runs a port-forwarding session, and kubectl needs a TLS server name override because the API is reached through localhost. Awkward for CI, as every job has to open and hold a session. Our pipeline permissions boundary does not allow the `ssmmessages` actions that Session Manager needs, so the boundary would have to change. The alternative, SSH, needs a public IP and an open port.

### Option 4: AWS Client VPN

- **Pros:** Managed by AWS. Works well for laptops.
- **Cons:** By far the highest cost, as the two VPCs are not connected, so each needs its own endpoint. Needs certificates or SAML to be set up and managed. Clunky for CI.

### Comparison

| Driver | Option 1: Tailscale on EC2 | Option 2: Tailscale in cluster | Option 3: Bastion | Option 4: Client VPN |
| --- | --- | --- | --- | --- |
| API not reachable from the internet | Yes | Partly, the public endpoint is needed to bootstrap | Yes | Yes |
| Engineers can run kubectl | Yes | Yes, once installed | Partly, needs a session and a TLS override | Yes |
| Pipeline can reach the API | Yes | No on a fresh build | Partly, awkward per job | Partly, clunky in CI |
| Works on every rebuild, no manual steps | Yes | No, bootstrap fails | Yes | Yes |
| No long-lived secrets in repo or state | Yes, client secret read at boot, CI uses OIDC | Partly, needs an OAuth secret in the cluster | Yes | Partly, certificates to manage |
| Low monthly cost | Yes | Yes | Yes | No |
| Works when the cluster is unhealthy | Yes | No | Yes | Yes |
| Cost, both environments (eu-west-2) | About $16.00 a month | No extra AWS cost | About $8.34 a month, plus $7.30 with public IPs | About $190 a month, plus data transfer |

## Decision

We have decided to run a Tailscale subnet router on EC2 in each environment, built with the `terraform/modules/tailscale-subnet-router` module (dev PR #59, prod PR #81).

- Each router is a t4g.micro running Amazon Linux 2023 (arm64), in a private subnet with no public IP, IMDSv2 only and an encrypted disk. Its security group lives in the VPC module (TEAMDELTA-101). It is outbound only, and the cluster security group allows 443 from the router only.
- Each environment has its own Tailscale OAuth client, limited to the Auth Keys (write) scope and that environment's router tag (`tag:linkly-dev-router`, `tag:linkly-prod-router`). The client secrets are stored by hand in Secrets Manager (`linkly/dev/tailscale-oauth-client-secret`, `linkly/prod/tailscale-oauth-client-secret`). The router reads its secret at boot and uses it to get a new ephemeral, pre-approved auth key, so the secret never appears in the repo or in Terraform state.
- The routers originally joined with 90-day auth keys. The OAuth clients replaced them (TEAMDELTA-113, PR #121), so nobody has to rotate keys after the handover.
- Each router's route is approved automatically (`autoApprovers`), so a rebuild needs no manual steps.
- The tailnet access rules allow only tailnet members and `tag:ci`, and only on ports 443 (EKS API) and 53 (DNS), to both VPC ranges.
- The tailnet's DNS sends lookups for `eu-west-2.eks.amazonaws.com` to `1.1.1.1` (split DNS, restricted to that domain), because some home routers drop DNS answers that point to private addresses.
- Both clusters have `endpoint_public_access = false`. In each environment, `terraform_data.wait_for_tailscale` waits until the API answers through the router before any Helm release is installed, so the first deploy works with no public endpoint.
- The pipeline joins with workload identity federation. There are two trust credentials matching our AWS roles: PR plans (`pull_request` subject) and apply and destroy (`main` only).

This approach was chosen over the alternatives because it is the only option that meets all four high-weight drivers. Running Tailscale inside the cluster fails the most important practical driver: with a private API, nothing can reach the cluster to install it, so every fresh build would fail. The bastion and Client VPN both work, but are awkward for the pipeline, and Client VPN costs more than ten times as much. Option 1 is also the only option that keeps a way in when the cluster itself is broken.

## Consequences

- **Benefits:** This decision enables us to keep both cluster APIs off the internet from the first deploy, without locking out the team or the pipeline. It works on every rebuild with no manual steps, needs no scheduled key rotation, and needs no long-lived Tailscale credential in CI.
- **Trade-offs:** By choosing this approach, we accept two more instances to run, a dependency on Tailscale, a client secret per environment that does not expire, and that each environment's API access depends on a single router in one AZ.
- **Risks:** The primary risks are losing a router while its API is private, an OAuth client secret leaking, and home routers that refuse to resolve the private cluster address.
- **Mitigations:** See the table below.

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| A router instance is lost while its API is private. The pipeline cannot plan, because the Helm provider cannot reach the API to refresh releases. | Low | High | EC2 automatic recovery restarts the instance after a host failure. If the instance is gone or broken, the "Recover Tailscale router" workflow rebuilds it without touching the Helm releases. The steps are in `docs/runbooks/recover-tailscale-router.md` in linkly-platform (TEAMDELTA-114). Tested in dev on 2026-12-26 by terminating the router. The run took about 1 minute 41 seconds. |
| An OAuth client secret leaks. It does not expire, so someone could add their own device as a router until the client is revoked. | Low | Medium | Each client can only create auth keys for its own router tag, and the access rules give that tag no access to either VPC. EKS still requires AWS sign-in and an access entry. If a secret leaks, revoke the client, remove any unknown devices and store a new secret (steps in the module README). |
| A home router's DNS rebinding protection drops answers that point to private addresses, so kubectl reports "no such host" | Medium | Low | Tailnet split DNS sends `eu-west-2.eks.amazonaws.com` lookups to `1.1.1.1`, so every engineer gets the private address whatever their home router does. |
| The Tailscale coordination service is unavailable | Low | Medium | Existing connections keep working. `wait_for_tailscale` retries for about 10 minutes before failing. |
| The Personal plan's non-commercial terms don't fit a real Linkly deployment | High | Low | Move to the Standard plan at $8 per user per month if this goes beyond the simulation. |
| Tailnet members can reach anything in either VPC that listens on 443 | Low | Low | Access rules limit traffic to ports 443 and 53. EKS still requires AWS sign-in and an access entry. |

## Cost implications

The expected cost implications of this decision are about $16.00 a month for both environments, assuming both run 24/7 (730 hours a month). While we are still building, environments are torn down between sessions, so the real cost is lower.

| Item | Calculation | Monthly |
| --- | --- | --- |
| t4g.micro × 2 (eu-west-2, on-demand) | $0.0094 × 730 hours × 2 | $13.72 |
| gp3 root volumes × 2 | 8 GiB (AL2023 default) × $0.0928 per GB-month × 2 | $1.48 |
| Secrets Manager secrets × 2 | $0.40 × 2 | $0.80 |
| Tailscale | Personal plan (up to 6 users) | $0.00 |
| **Total** | | **$16.00** |

Compared with the alternatives:

- **Tailscale for a real Linkly team:** the Standard plan would add $8 × 5 engineers = $40 a month.
- **Bastion:** two t4g.nano instances at $0.0047 × 730 hours × 2 = $6.86, plus two 8 GiB root volumes at $1.48, so $8.34 a month. Public IPv4 addresses for SSH would add $0.005 × 730 hours × 2 = $7.30 a month.
- **Client VPN:** two subnet associations (one endpoint per VPC) at $0.10 × 730 hours × 2 = $146, plus connections at $0.05 × 880 hours (5 engineers × 8 hours × 22 days) = $44, so about $190 a month, plus standard data transfer charges.
- **Tailscale in the cluster:** no extra AWS cost, because it runs on existing nodes.

## References

- Amazon EC2 On-Demand pricing: https://aws.amazon.com/ec2/pricing/on-demand/
- Amazon EBS pricing: https://aws.amazon.com/ebs/pricing/
- AWS Secrets Manager pricing: https://aws.amazon.com/secrets-manager/pricing/
- Amazon VPC pricing (public IPv4): https://aws.amazon.com/vpc/pricing/
- AWS VPN pricing (Client VPN): https://aws.amazon.com/vpn/pricing/
- EKS cluster API server endpoint: https://docs.aws.amazon.com/eks/latest/userguide/cluster-endpoint.html
- Tailscale pricing: https://tailscale.com/pricing
- Tailscale GitHub Action: https://tailscale.com/docs/integrations/github/github-action
- Tailscale workload identity federation: https://tailscale.com/docs/features/workload-identity-federation
- Tailscale OAuth clients: https://tailscale.com/kb/1215/oauth-clients
- Tickets: TEAMDELTA-98, TEAMDELTA-94, TEAMDELTA-90, TEAMDELTA-88, TEAMDELTA-101, TEAMDELTA-113 (OAuth client), TEAMDELTA-114 (router recovery workflow and runbook)
- Related ADRs: ADR-0001 (teardown between sessions)
- PRs: linkly-platform #59 (router module), #60 (workflows join the tailnet), #63 (separate plan credential), #64 (dev API private, wait for Tailscale), #66 (t4g.micro), #77 (router security group moved to the VPC module), #81 (prod router), #121 (OAuth client), #143 (router recovery workflow and runbook)
