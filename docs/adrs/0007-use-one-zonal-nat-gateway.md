# ADR-0007: Use one zonal NAT gateway

- **Status:** Accepted
- **Date:** 2026-12-04
- **Author(s):** Ibrahim Ali
- **Ticket:** TEAMDELTA-3
- **Updated:** 2026-12-24, TEAMDELTA-132 (certificates no longer need outbound access, as public HTTPS uses ACM)
- **Updated:** 2026-12-27 (matches the NAT gateway built in the VPC module)

## Context

We need to give workloads in the private subnets of each EKS VPC outbound access. There are two environments, each with its own VPC in eu-west-2. Prod runs its nodes across three Availability Zones, and dev runs its nodes in one. Both depend on outbound traffic for:

- Argo CD syncing from GitHub, our source of truth for deployments
- Pulling images from Amazon ECR and public registries (for example Traefik and cert-manager)
- External Secrets Operator syncing from AWS Secrets Manager
- Fluent Bit shipping logs to CloudWatch Logs
- Kyverno checking image signatures (ADR-0011)
- The Tailscale router, which gives us private access to the EKS API (ADR-0015)
- Pod Identity credentials (ADR-0012), and services calling DynamoDB and SQS

The Linkly brief requires "a VPC with one NAT gateway". We also need to decide whether to add VPC endpoints to reduce the traffic that goes through the NAT gateway.

The key considerations influencing this decision are:

| Driver | Source | Weight |
| --- | --- | --- |
| One NAT gateway in the VPC | Linkly requirement | High |
| Spend is justified, not wasted | Stakeholder (Dan, head of finance) | High |
| Outbound access survives the loss of one Availability Zone | Our recommendation | Medium |
| Low operational load for the platform team after handover | Stakeholder (Kemi, CTO) | Medium |
| Built in Terraform with our own modules | Linkly requirement | Medium |

## Options considered

### Option 1: One zonal NAT gateway

A standard NAT gateway in a public subnet in the first Availability Zone (eu-west-2a). All private subnets in the VPC route through it.

- **Pros:**
  - Cheapest option (about $40 per month for each environment, before data)
  - Simplest reading of the "one NAT gateway" requirement
  - Uses only behaviour that AWS documents
  - Nothing to manage day to day
- **Cons:**
  - Single point of failure. If its Availability Zone fails, private subnets in the two healthy Availability Zones also lose outbound access
  - No automatic failover
  - In prod, traffic from the other two Availability Zones crosses zones, adding $0.01 per GB in each direction

### Option 2: One regional NAT gateway in manual mode (2 Availability Zones)

A single NAT gateway in regional availability mode, attached to the VPC rather than one subnet. In manual mode, we choose its Availability Zones and IP addresses. We would give it a presence in two of prod's three Availability Zones.

- **Pros:**
  - One NAT gateway resource, meeting the requirement
  - If one of its two Availability Zones fails, it keeps working in the other
  - About $40 per month cheaper than a regional NAT gateway across all three Availability Zones (about $80 per month before data)
- **Cons:**
  - About $40 per month more than a single zonal NAT gateway
  - AWS does not document whether traffic from an Availability Zone with no NAT presence is processed cross-zone or dropped in manual mode. This would have to be tested first
  - No benefit in dev, which runs its nodes in one Availability Zone
  - Traffic from the third Availability Zone crosses zones, adding $0.01 per GB in each direction
  - We would manage the NAT gateway's IP addresses and Availability Zones ourselves

### Option 3: Add interface VPC endpoints (with either NAT option)

Interface endpoints for ECR (API and Docker), Secrets Manager and CloudWatch Logs in each of prod's three Availability Zones, so that traffic to these AWS services bypasses the NAT gateway. This is not an alternative to a NAT gateway: GitHub and public registries still need internet access.

- **Pros:**
  - Lower per-GB cost for AWS service traffic ($0.01 against $0.05 through the NAT gateway)
  - Traffic to these AWS services stays on the AWS network
- **Cons:**
  - Fixed cost of about $96 per month for 12 endpoint network interfaces, whether or not traffic flows
  - Only saves money above roughly 2,400 GB per month of AWS service traffic
  - Gives no real availability benefit, because internet traffic still depends on the NAT gateway

### Comparison

| Driver | Option 1: Zonal NAT | Option 2: Regional NAT, manual, 2 AZs | Option 3: Add interface endpoints |
| --- | --- | --- | --- |
| One NAT gateway in the VPC | Yes | Yes | No effect, added to either NAT option |
| Spend is justified | Yes, lowest cost | Partly, about $40 per month more than zonal for protection against a rare event | No, ~$96 per month fixed cost with no measured traffic to justify it |
| Survives loss of one Availability Zone | No, all egress stops if its Availability Zone fails | Partly, depends on untested behaviour for the third Availability Zone | Partly, AWS service traffic only |
| Low operational load | Partly, nothing to manage day to day, but an Availability Zone failure becomes urgent | Partly, we manage its IP addresses and Availability Zones | No, 12 more interfaces to manage |
| Terraform with our own modules | Yes, already built | Yes, the AWS provider supports manual mode, but our module would need changing | Yes |
| Cost per environment (eu-west-2, 24/7) | ~$40 per month + $0.05 per GB | ~$80 per month + $0.05 per GB | +~$96 per month + $0.01 per GB |

## Decision

We have decided to use one zonal NAT gateway in each environment, in the first Availability Zone (Option 1). We rejected a regional NAT gateway in manual mode (Option 2) and interface endpoints (Option 3).

This approach was chosen over a regional NAT gateway because the extra spend is hard to justify at this stage. Linkly's head of finance "doesn't mind spending money, minds wasting it". A regional NAT gateway would cost about $40 more per month in prod to protect against losing one Availability Zone, and would give dev nothing. That protection is also unproven, because it relies on manual mode behaviour that AWS does not document.

The main trade-off is that a zonal NAT gateway is a single point of failure. Losing its Availability Zone cuts outbound access for the two healthy Availability Zones too. In prod, we expect that to mean:

- Argo CD stops syncing from GitHub, so no new services or changes can be deployed
- Rescheduled service pods are likely to fail to start, because they cannot pull from ECR and Kyverno cannot check their signatures
- Secrets stop syncing, logs stop reaching CloudWatch, and calls to DynamoDB and SQS fail
- We lose kubectl and pipeline access to the private EKS API, because the Tailscale router connects out through the NAT gateway

User requests to pods in the healthy Availability Zones still get through, because they come in through the NLB and Traefik, not the NAT gateway. For that reason, and because losing an Availability Zone is rare, we gave this driver a Medium weight and accept the risk for now.

Operational load was also a factor. Linkly's existing platform team is "two engineers, both busy keeping the lights on", and the CTO expects that after this quarter "the squads need to be able to use it without you". A zonal NAT gateway has no IP addresses or Availability Zones to keep in step with our workloads. The cost is that an Availability Zone failure needs urgent manual recovery.

The choice is easy to reverse, because the NAT gateway is one resource and one route in the VPC module, and the subnets do not change. We will revisit it before Linkly runs customer traffic on prod 24/7, when an outage would cost more.

We rejected interface endpoints because their fixed cost (about $96 per month) only pays off above roughly 2,400 GB per month of AWS service traffic, and they give no real availability benefit. Each VPC has an S3 gateway endpoint instead, which has no charge. ECR keeps image layers in S3, so those layers already bypass the NAT gateway.

## Consequences

- **Benefits:** The requirement for one NAT gateway is met at the lowest cost. Dev and prod use the same module and the same design. There is one resource and one route table to look after in each environment.
- **Trade-offs:** We accept that prod loses all outbound access if eu-west-2a fails, with no automatic failover. In prod, traffic from two of the three Availability Zones crosses zones, adding $0.01 per GB in each direction.
- **Risks:** The primary risk is losing the NAT gateway's Availability Zone, which also makes recovery harder because the EKS API becomes unreachable. Monthly data cost is unknown until we measure traffic. The NAT gateway costs money by the hour if not torn down between sessions.

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| The NAT gateway's Availability Zone fails and prod loses all outbound access | Low | High | Accepted for now. Recover by moving the NAT gateway to a healthy Availability Zone in the VPC module. Revisit before prod carries customer traffic 24/7 |
| Recovery is blocked because the pipeline cannot plan without the EKS API. The Tailscale router is also in eu-west-2a, and the "Recover Tailscale router" workflow rebuilds it in the same Availability Zone | Low | High | TBD. Needs a runbook and a targeted apply that leaves the Helm releases out, as the router workflow does |
| NAT data charges are higher than expected | Medium | Medium | Monitor NAT gateway data processed. Revisit interface endpoints if AWS service traffic goes above about 2,400 GB per month (roughly $120 per month in NAT data charges) |
| NAT gateway left running between work sessions | Medium | Medium | The destroy workflows delete the NAT gateway, and "Check nothing is running" checks that none remain |

## Cost implications

Prices are for eu-west-2 (London), on-demand, billed per hour. Monthly figures assume 730 hours, because once handed over the platform runs 24/7 for Linkly's developers. During the simulation we tear down between work sessions, so the hourly figure applies.

| Item | Rate |
| --- | --- |
| NAT gateway, per active Availability Zone | $0.050 per hour |
| NAT gateway data processing | $0.050 per GB |
| Public IPv4 address | $0.005 per hour |
| Interface endpoint, per Availability Zone | $0.011 per hour |
| Interface endpoint data processing | $0.01 per GB (first 1 PB per month) |
| Cross-AZ data transfer | $0.01 per GB in each direction |
| S3 gateway endpoint | No charge |

These figures are for one environment:

| Option | Calculation | Per hour | Per month (before data) |
| --- | --- | --- | --- |
| Option 1: Zonal NAT (chosen) | 1 × ($0.050 + $0.005) | $0.055 | ~$40 |
| Option 2: Regional NAT, manual, 2 AZs | 2 Availability Zones × ($0.050 + $0.005) | $0.110 | ~$80 |
| Option 3: Interface endpoints (added to either) | 4 endpoints × 3 Availability Zones × $0.011 | $0.132 | ~$96 |

One zonal NAT gateway in both dev and prod costs $0.110 per hour, or about $80 per month. Compared with a regional NAT gateway in prod, it saves about $40 per month, or about $480 per year, running 24/7. Over the 4-week build at 6 hours a day (168 hours, the pattern used in ADR-0001), it saves about $9.

Data charges come on top of these figures at $0.05 per GB through the NAT gateway, plus $0.01 per GB in each direction for prod traffic from the other two Availability Zones. Traffic volume is TBD, as it has not been measured yet.

Interface endpoints save $0.04 per GB of AWS service traffic ($0.05 through the NAT gateway against $0.01 through an endpoint). They break even at about 2,400 GB per month ($96.36 / $0.04).

## References

- [Amazon VPC pricing (NAT gateway, regional NAT gateway, public IPv4)](https://aws.amazon.com/vpc/pricing/)
- [AWS PrivateLink pricing (interface endpoints)](https://aws.amazon.com/privatelink/pricing/)
- [NAT gateway basics, Amazon VPC User Guide (Availability Zone redundancy)](https://docs.aws.amazon.com/vpc/latest/userguide/nat-gateway-basics.html)
- [Regional NAT gateways, Amazon VPC User Guide (automatic and manual mode)](https://docs.aws.amazon.com/vpc/latest/userguide/nat-gateways-regional.html)
- [Amazon ECR interface VPC endpoints (image layers are stored in S3)](https://docs.aws.amazon.com/AmazonECR/latest/userguide/vpc-endpoints.html)
- [Terraform AWS provider changelog (v6.24.0)](https://github.com/hashicorp/terraform-provider-aws/blob/main/CHANGELOG.md)
- ADR-0001 (cost model), ADR-0011 (Kyverno), ADR-0012 (Pod Identity), ADR-0015 (Tailscale router)
- ADR-0008: Use Fluent Bit to ship container logs to CloudWatch Logs
- linkly-platform PRs: #15 (VPC module with zonal NAT gateway), #143 (router recovery workflow and runbook)
- Linkly brief: README.md (must haves and rules)
- Linkly company notes: linkly/company.md (platform team)
- Linkly interview notes: linkly/interviews.md (Dan, Kemi)