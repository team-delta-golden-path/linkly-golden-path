# ADR-0001: Keep EKS Auto Mode, and run the platform only during work sessions

- **Status:** Proposed
- **Date:** 2026-12-03
- **Owner:** Momo
- **Ticket:** TEAMDELTA-4

## Context

- **Linkly requirement:** the build has a $200 AWS budget for the 4-week build, in eu-west-2, and everything is torn down between work sessions.
- **Linkly requirement:** finance must see what each team spends.
- We proposed EKS Auto Mode in our architecture. Linkly asked us to justify it with numbers or drop it.

All prices are AWS on-demand list prices for EU (London), pulled from the AWS Price List API on 3 Dec 2026 ([EKS](https://aws.amazon.com/eks/pricing/), [EC2](https://aws.amazon.com/ec2/pricing/on-demand/), [VPC/NAT](https://aws.amazon.com/vpc/pricing/), [ELB](https://aws.amazon.com/elasticloadbalancing/pricing/), [CloudWatch](https://aws.amazon.com/cloudwatch/pricing/), [EBS](https://aws.amazon.com/ebs/pricing/), [Route 53](https://aws.amazon.com/route53/pricing/), [ECR](https://aws.amazon.com/ecr/pricing/), [Secrets Manager](https://aws.amazon.com/secrets-manager/pricing/)).

## Cost of the platform while it is running

Assumes 3 t3.medium nodes (one per availability zone), one NAT gateway, one NLB.

| Item | Unit price | Per hour running |
| --- | --- | --- |
| EKS control plane | $0.10 per cluster-hour | $0.100 |
| 3 x t3.medium nodes | $0.0472 per hour each | $0.142 |
| EKS Auto Mode fee, 3 x t3.medium | $0.00566 per hour each | $0.017 |
| NAT gateway (one) | $0.05 per hour | $0.050 |
| Network Load Balancer | $0.02646 per hour + ~1 LCU at $0.006 | $0.032 |
| Public IPv4 (NAT 1 + NLB 3) | $0.005 per address-hour | $0.020 |
| EBS gp3, ~80 GB (node disks + volumes) | $0.0928 per GB-month | $0.010 |
| **Total while running** | | **~$0.37 per hour** |

Small items billed whether or not the cluster runs (monthly estimate):

| Item | Assumption | Per month |
| --- | --- | --- |
| CloudWatch Logs ingest | ~5 GB at $0.5985/GB (storage $0.0315/GB-month) | ~$3.00 |
| Secrets Manager | ~5 secrets at $0.40 | ~$2.00 |
| NAT data processing | ~20 GB at $0.05/GB | ~$1.00 |
| Route 53 hosted zone | 1 zone at $0.50 | $0.50 |
| ECR storage | ~2 GB at $0.10/GB-month | $0.20 |
| S3 Terraform state | under 1 GB | ~$0.05 |
| **Fixed total** | | **~$7** |

Domain registration is extra and one-off (price depends on the domain ending).

## What that means for the $200

| Pattern | Running hours (4 weeks) | Estimated cost |
| --- | --- | --- |
| Always on, never torn down | 672 | ~$256 (over budget) |
| Up 6 hours a day, torn down overnight | 168 | ~$69 |
| Up 10 hours a day | 280 | ~$111 |

The budget runs out at about **520 running hours**, roughly 18 hours a day. Left on for a full calendar month (730 hours) the platform would cost about **$278 a month**. Teardown overnight is what keeps us safe, and the margin pays for mistakes and the showcase.

## Options considered for nodes

| Option | Extra cost | Pros | Cons |
| --- | --- | --- | --- |
| **EKS Auto Mode** | ~12% on top of each node. 3 x t3.medium = $0.017/hour, about **$3 for the whole build** at 6 h/day | AWS runs node scaling, patching, load balancer controller, EBS driver, Pod Identity agent. Fewer add-ons for us to install, upgrade and explain. Faster rebuilds after teardown | Small fee per node. Less control over node setup |
| Managed node groups | No fee | Full control, cheapest per hour | We install and upgrade the load balancer controller, EBS CSI driver and an autoscaler ourselves. More Terraform, more to break during every rebuild |
| Fargate | Per pod pricing, usually more than nodes for always-on pods | No nodes at all | Some add-ons and DaemonSets (such as Fluent Bit) do not run on Fargate |

## Decision

**Keep EKS Auto Mode** (our recommendation). It adds about $3 over the build and about $12 a month if left on all the time. In return we skip installing and maintaining several cluster add-ons, and every rebuild after teardown is simpler. Linkly's squads also have less to run after we leave.

**Run the platform only during work sessions**, torn down overnight with the teardown script.

## Consequences

- We stay well inside $200 if we tear down every night. Forgetting to tear down overnight costs about $7 (18 hours).
- Budget alerts at 50%, 80% and 100% catch mistakes, but only teardown stops spend.
- Node size stays small (t3.medium). If pods do not fit, the bill goes up roughly in line with node size.
- Revisit if Auto Mode blocks something we need, or if node count grows past 6.
- Numbers to confirm once built: actual log volume, NAT data, EBS size, and the hourly charge for a regional NAT gateway if we use one instead of a single zonal one.
