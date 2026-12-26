# ADR-0001: Keep EKS Auto Mode, and run the platform only during work sessions

- **Status:** Accepted
- **Date:** 2026-12-03
- **Author(s):** Momo
- **Ticket:** TEAMDELTA-4

## Updates

**2026-12-26:**

- The node types assumed here have changed: dev uses its own spot pool with on-demand fallback in one zone, and prod its own on-demand pool.
- The costs here cover one environment. There are now two clusters, dev and prod.

## Context

We need to decide how the cluster's nodes are run, and show that the platform fits Linkly's budget with the big cost items broken out.

The key considerations influencing this decision are:

| Driver | Source | Weight |
| --- | --- | --- |
| Stay within $200 of AWS for the 4-week build | Linkly requirement | High |
| Tear down between work sessions, with a script that proves nothing is still billing | Linkly requirement | High |
| Rebuild reliably after every teardown, including the timed showcase | Our recommendation | High |
| Squads run the platform without us after one quarter | Linkly requirement (Kemi, CTO) | Medium |
| EKS across 3 availability zones, a VPC with one NAT gateway | Linkly requirement | Fixed, applies to every option |
| eu-west-2 (London) as the region | Our recommendation | Fixed, applies to every option |

Our submitted architecture proposed EKS Auto Mode. It must be justified with figures or dropped.

Linkly's head of finance has already seen spend grow with nobody able to explain it:

> "Our AWS bill went up 40% this year and nobody can tell me which team spent it." (Dan, head of finance)

## Options considered

### Option 1: EKS Auto Mode

- **Pros:** AWS manages node scaling, patching and core add-ons (load balancing, EBS storage driver, Pod Identity agent), so there are fewer components for us to install, upgrade and explain. Faster, simpler rebuilds after every teardown. Less for Linkly's squads to run after handover.
- **Cons:** A management fee on top of each node's EC2 price. Less control over node configuration.

### Option 2: EKS managed node groups

- **Pros:** No management fee; full control over nodes.
- **Cons:** We install, configure and upgrade the AWS Load Balancer Controller, EBS CSI driver and a node autoscaler ourselves. More Terraform, and more to go wrong on every rebuild.

### Option 3: EKS on Fargate

- **Pros:** No nodes to manage at all.
- **Cons:** DaemonSets, such as the Fluent Bit log shipper in our architecture, do not run on Fargate. Pricing per pod is TBD for our workload and has not been compared.

### Comparison

| Driver | EKS Auto Mode | Managed node groups | Fargate |
| --- | --- | --- | --- |
| Extra cost, 3 x t3.medium | $0.017 per hour (~$3 for the build) | None | TBD, not priced |
| Within $200 with teardown | Yes | Yes | TBD |
| Add-ons we install and upgrade | Fewest: AWS runs scaling, load balancing, storage driver, Pod Identity agent | Load balancer controller, EBS CSI driver, autoscaler | Fewer, but no DaemonSets |
| Reliable rebuild after teardown | Yes, fewest moving parts | Partly, more Terraform to break | No, logging DaemonSet cannot run |
| Easy for squads to run after handover | Yes | Partly | Partly |

## Decision

We have decided to keep **EKS Auto Mode** and to run the platform only during work sessions, torn down with the teardown script at the end of each one.

This approach was chosen over the alternatives because the decision is mainly technical and the cost difference is small. Auto Mode adds about $3 over the whole build (see Cost implications), and removes several add-ons we would otherwise have to install and rebuild after every teardown. That lowers the risk of a broken rebuild on the timed showcase and leaves Linkly's squads less to maintain after the quarter. Managed node groups save that $3 but add work on every rebuild. Fargate cannot run the DaemonSet our logging depends on.

Teardown is required by Linkly, and the figures below show it is also what keeps us inside $200.

## Consequences

- **Benefits:** This decision enables us to rebuild the cluster quickly after every teardown, stay inside the $200 budget and hand over a platform with fewer moving parts.
- **Trade-offs:** By choosing this approach, we accept a small fee per node and less control over node setup. Teardown also means the platform is not available outside work sessions.
- **Risks:** The primary risks associated with this decision are forgetting to tear down (about $7 for an overnight session of 18 hours), and nodes being too small for our pods, which raises cost roughly in line with node size.
- **Mitigations:** These risks will be mitigated as shown below.

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Platform left running overnight | Medium | ~$7 per missed night | Teardown script at the end of every session; AWS Budgets alerts at 50%, 80% and 100% (alerts warn, only teardown stops spend) |
| Pods do not fit on t3.medium nodes | Medium | Cost rises roughly in line with node size | Resource requests and quotas per namespace; review this ADR if node count passes 6 |
| Auto Mode blocks something we need | Low | Rework of node setup | Review this ADR and consider managed node groups |

## Cost implications

The expected cost implications of this decision are about **$0.37 per running hour**, plus about **$7 a month** of fixed items.

AWS on-demand list prices, EU (London), taken from the AWS Price List API on 2026-12-03. Assumes 3 t3.medium nodes (one per availability zone), one NAT gateway and one Network Load Balancer.

| Item | Unit price | Per running hour |
| --- | --- | --- |
| EKS control plane | $0.10 per cluster-hour | $0.100 |
| 3 x t3.medium nodes | $0.0472 per hour each | $0.142 |
| EKS Auto Mode fee, 3 x t3.medium | $0.00566 per hour each | $0.017 |
| NAT gateway (one) | $0.05 per hour | $0.050 |
| Network Load Balancer | $0.02646 per hour + ~1 LCU at $0.006 | $0.032 |
| Public IPv4 (NAT 1 + NLB 3) | $0.005 per address-hour | $0.020 |
| EBS gp3, ~80 GB | $0.0928 per GB-month | $0.010 |
| **Total while running** | | **~$0.37** |

Billed whether or not the cluster runs (monthly estimate):

| Item | Assumption | Per month |
| --- | --- | --- |
| CloudWatch Logs ingestion | ~5 GB at $0.5985/GB | ~$3.00 |
| Secrets Manager | ~5 secrets at $0.40 | ~$2.00 |
| NAT data processing | ~20 GB at $0.05/GB | ~$1.00 |
| Route 53 hosted zone | 1 zone at $0.50 | $0.50 |
| ECR storage | ~2 GB at $0.10/GB-month | $0.20 |
| S3 Terraform state | under 1 GB | ~$0.05 |
| **Fixed total** | | **~$7** |

What that means for the $200 over 4 weeks (672 hours):

| Pattern | Running hours | Estimated cost |
| --- | --- | --- |
| Always on, never torn down | 672 | ~$256 (over budget) |
| Up 10 hours a day | 280 | ~$111 |
| Up 6 hours a day | 168 | ~$69 |

The budget runs out at about **520 running hours**. Left on for a full month (730 hours), the platform would cost about **$278 a month**.

Auto Mode versus managed node groups: the only difference in this table is the Auto Mode fee, $0.017 per hour. At 6 hours a day that is about **$3 for the whole build**, or about **$12 a month** if left on permanently.

Still TBD, to confirm once built: actual log volume, NAT data, EBS size, domain registration (one-off, depends on the domain ending) and the hourly price of a regional NAT gateway if we use one instead of a zonal one.

## References

- [Amazon EKS pricing](https://aws.amazon.com/eks/pricing/) (control plane and Auto Mode fee)
- [Amazon EC2 on-demand pricing](https://aws.amazon.com/ec2/pricing/on-demand/)
- [Amazon VPC pricing](https://aws.amazon.com/vpc/pricing/) (NAT gateway, public IPv4)
- [Elastic Load Balancing pricing](https://aws.amazon.com/elasticloadbalancing/pricing/)
- [Amazon CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/)
- [Amazon EBS pricing](https://aws.amazon.com/ebs/pricing/)
- [Amazon Route 53 pricing](https://aws.amazon.com/route53/pricing/)
- [Amazon ECR pricing](https://aws.amazon.com/ecr/pricing/)
- [AWS Secrets Manager pricing](https://aws.amazon.com/secrets-manager/pricing/)
- [EKS Auto Mode documentation](https://docs.aws.amazon.com/eks/latest/userguide/automode.html)
- [Fargate considerations: DaemonSets not supported](https://docs.aws.amazon.com/eks/latest/userguide/fargate.html)
- Linkly interview notes: Dan (head of finance), Kemi (CTO)
- Ticket TEAMDELTA-4
