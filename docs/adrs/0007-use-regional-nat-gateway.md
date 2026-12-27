# ADR-0007: Use a regional NAT gateway

- **Status:** Accepted
- **Date:** 2026-12-04
- **Author(s):** Ibrahim Ali
- **Ticket:** TEAMDELTA-3
- **Updated:** 2026-12-24, TEAMDELTA-132 (certificates no longer need outbound access, as public HTTPS uses ACM)

## Updates

**2026-12-27:**

- We built Option 1, one zonal NAT gateway per environment, not the regional one. AWS handles failures inside its zone at no extra cost. If the whole zone fails, private subnets lose outbound access. We accept that to save about $40 a month per environment.

## Context

We need to give workloads in the private subnets of the EKS VPC outbound access. The cluster runs across three Availability Zones in eu-west-2 and depends on outbound traffic for:

- Argo CD syncing from GitHub, our source of truth for deployments
- Pulling images from Amazon ECR and public registries (for example Traefik and cert-manager)
- External Secrets Operator syncing from AWS Secrets Manager
- Fluent Bit shipping logs to CloudWatch Logs

The Linkly brief requires "a VPC with one NAT gateway". We also need to decide whether to add VPC endpoints to reduce the traffic that goes through the NAT gateway.

The key considerations influencing this decision are:

| Driver | Source | Weight |
| --- | --- | --- |
| One NAT gateway in the VPC | Linkly requirement | High |
| Outbound access survives the loss of one Availability Zone | Our recommendation | High |
| Spend is justified, not wasted | Stakeholder (Dan, head of finance) | High |
| Low operational load for the platform team after handover | Stakeholder (Kemi, CTO) | Medium |
| Built in Terraform with our own modules | Linkly requirement | Medium |

## Options considered

### Option 1: One zonal NAT gateway

A standard NAT gateway in a public subnet in one Availability Zone. Private subnets in all three Availability Zones route through it.

- **Pros:**
  - Cheapest option (about $40 per month before data)
  - Simplest reading of the "one NAT gateway" requirement
- **Cons:**
  - Single point of failure. If its Availability Zone fails, private subnets in the two healthy Availability Zones also lose outbound access
  - Traffic from the other two Availability Zones crosses zones, adding $0.01 per GB in each direction

### Option 2: One regional NAT gateway in manual mode (2 Availability Zones)

A single NAT gateway in regional availability mode, attached to the VPC rather than one subnet. In manual mode, we choose its Availability Zones and IP addresses. We give it a presence in two of our three Availability Zones.

- **Pros:**
  - One NAT gateway resource, meeting the requirement
  - If one of its two Availability Zones fails, it keeps working in the other
  - About $40 per month cheaper than a regional NAT gateway across all three Availability Zones (about $80 per month before data)
  - Configured once in Terraform, with no ongoing maintenance while our Availability Zones and traffic stay the same
- **Cons:**
  - AWS does not document whether traffic from an Availability Zone with no NAT presence is processed cross-zone or dropped in manual mode, so this must be tested
  - Traffic from the third Availability Zone crosses zones, adding $0.01 per GB in each direction
  - We manage the NAT gateway's IP addresses and Availability Zones ourselves. This only needs action if our workloads move to different Availability Zones or outbound connections grow significantly
  - About $40 per month more than a single zonal NAT gateway

### Option 3: Add interface VPC endpoints (with either NAT option)

Interface endpoints for ECR (API and Docker), Secrets Manager and CloudWatch Logs in each of the three Availability Zones, so that traffic to these AWS services bypasses the NAT gateway. This is not an alternative to a NAT gateway: GitHub and public registries still need internet access.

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
| Survives loss of one Availability Zone | No, all egress stops if its Availability Zone fails | Yes, if third Availability Zone traffic is processed cross-zone (to be tested) | Partly, AWS service traffic only |
| Spend is justified | Yes, lowest cost | Yes, about $40 per month more than zonal buys Availability Zone resilience | No, ~$96 per month fixed cost with no measured traffic to justify it |
| Low operational load | Partly, an Availability Zone failure becomes urgent | Yes, configured once in Terraform | No, 12 more interfaces to manage |
| Terraform with our own modules | Yes | Yes, provider support for manual mode to be confirmed | Yes |
| Cost (eu-west-2, 24/7) | ~$40 per month + $0.05 per GB | ~$80 per month + $0.05 per GB | +~$96 per month + $0.01 per GB |

## Decision

We have decided to use one regional NAT gateway in manual mode, with a presence in two of our three Availability Zones (Option 2). We rejected a single zonal NAT gateway (Option 1) and interface endpoints (Option 3).

This approach was chosen over a single zonal NAT gateway because it removes the single point of failure while still meeting the requirement for one NAT gateway. With a zonal NAT gateway, losing its Availability Zone would cut outbound access for the two healthy Availability Zones too. Argo CD would stop syncing from GitHub, so no new services or changes could be deployed. Pods rescheduled from the failed Availability Zone could not pull their images from ECR, which would block recovery when we need it most. Secrets would also stop syncing.

We chose two Availability Zones over three to reduce cost, as CloudWatch Logs (ADR-0008) and EKS Auto Mode add to the platform's running costs. A regional NAT gateway in automatic mode cannot be limited to two Availability Zones while our workloads run in all three, so this requires manual mode. Manual mode is configured once in Terraform and needs no ongoing maintenance unless our workloads move to different Availability Zones or outbound connections grow significantly.

This decision depends on traffic from the third Availability Zone being processed cross-zone by the NAT gateway in one of its two Availability Zones. AWS does not document this behaviour for manual mode, so we will test it before relying on it. If the test shows that the traffic is dropped, we will revisit this decision.

The regional NAT gateway costs about $40 per month more than a single zonal NAT gateway. Linkly's head of finance "doesn't mind spending money, minds wasting it". We consider this spend justified because it buys resilience across Availability Zones for the platform every squad will deploy through.

Operational load was also a factor. Linkly's existing platform team is "two engineers, both busy keeping the lights on", and the CTO expects that after this quarter "the squads need to be able to use it without you". With a regional NAT gateway, an Availability Zone failure becomes a degraded state rather than an emergency, and there is one resource and one route table to look after.

We rejected interface endpoints because their fixed cost (about $96 per month) only pays off above roughly 2,400 GB per month of AWS service traffic, and they give no real availability benefit.

## Consequences

- **Benefits:** The requirement for one NAT gateway is met. Outbound access continues if one of the NAT gateway's Availability Zones fails. The cost is about $40 per month lower than a regional NAT gateway across three Availability Zones. The configuration is set once in Terraform.
- **Trade-offs:** We accept about $40 per month more than a single zonal NAT gateway. Traffic from the third Availability Zone crosses zones, adding $0.01 per GB in each direction. We manage the NAT gateway's IP addresses and Availability Zones ourselves rather than AWS doing it. We keep public subnets in all three Availability Zones for the internet-facing NLB, so we do not benefit from the regional NAT gateway not needing public subnets.
- **Risks:** Manual mode behaviour for the third Availability Zone is not documented. Terraform support for manual mode is not yet confirmed. Monthly data cost is unknown until we measure traffic. The NAT gateway costs money by the hour if not torn down between sessions.

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Traffic from the third Availability Zone is dropped rather than processed cross-zone | Medium | High | Test in a work session: give the NAT gateway IP addresses in two Availability Zones and check that a pod in the third can reach the internet. If it cannot, revisit this decision |
| The Terraform AWS provider does not support configuring manual mode | Low | Medium | Confirm provider support before building. Pin the AWS provider to v6.24.0 or later |
| NAT data charges are higher than expected | Medium | Medium | Monitor NAT gateway data processed. Revisit interface endpoints if AWS service traffic goes above about 2,400 GB per month (roughly $120 per month in NAT data charges) |
| Workloads move to different Availability Zones, or outbound connections grow significantly | Low | Medium | Update the NAT gateway's Availability Zones and IP addresses in Terraform. Review if node placement changes |
| NAT gateway left running between work sessions | Medium | Medium | The tear-down script deletes the NAT gateway and checks that none remain |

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

| Option | Calculation | Per hour | Per month (before data) |
| --- | --- | --- | --- |
| Option 1: Zonal NAT | 1 × ($0.050 + $0.005) | $0.055 | ~$40 |
| Option 2: Regional NAT, manual, 2 AZs (chosen) | 2 Availability Zones × ($0.050 + $0.005) | $0.110 | ~$80 |
| Option 3: Interface endpoints (added to either) | 4 endpoints × 3 Availability Zones × $0.011 | $0.132 | ~$96 |

Data charges come on top of these figures at $0.05 per GB through the NAT gateway, plus $0.01 per GB in each direction for traffic from the third Availability Zone. Traffic volume is TBD, as it has not been measured yet.

Interface endpoints save $0.04 per GB of AWS service traffic ($0.05 through the NAT gateway against $0.01 through an endpoint). They break even at about 2,400 GB per month ($96.36 / $0.04).

## References

- [Amazon VPC pricing (NAT gateway, regional NAT gateway, public IPv4)](https://aws.amazon.com/vpc/pricing/)
- [AWS PrivateLink pricing (interface endpoints)](https://aws.amazon.com/privatelink/pricing/)
- [Regional NAT gateways, Amazon VPC User Guide (automatic and manual mode)](https://docs.aws.amazon.com/vpc/latest/userguide/nat-gateways-regional.html)
- [Terraform AWS provider changelog (v6.24.0)](https://github.com/hashicorp/terraform-provider-aws/blob/main/CHANGELOG.md)
- ADR-0008: Use Fluent Bit to ship container logs to CloudWatch Logs
- Linkly brief: README.md (must haves and rules)
- Linkly company notes: linkly/company.md (platform team)
- Linkly interview notes: linkly/interviews.md (Dan, Kemi)