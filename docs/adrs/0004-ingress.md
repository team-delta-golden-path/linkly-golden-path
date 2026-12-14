# ADR-0004: Expose services through an NLB with Traefik and cert-manager

Status: Accepted  
Date: 2026-12-04  
Author(s): Humdaan Rafique  
Ticket: TEAMDELTA-2  
Updated: 2026-12-14, TEAMDELTA-49 (the NLB is now created by Terraform)

## Context

We need to give services running on EKS Auto Mode one public entry point with HTTPS.

The key considerations influencing this decision are:

| Driver | Source | Weight |
|---|---|---|
| Use Traefik | Linkly requirement | High |
| Use cert-manager | Linkly requirement | High |
| Little for Linkly's team to run | Stakeholder (CTO) | Medium |
| Ability to attach AWS WAF | Our recommendation | Low |
| Low running cost | Our recommendation | Medium |

## Options considered

### Option 1: NLB with Traefik and cert-manager

Pros:

- Meets both requirements
- All routing rules live in Traefik
- A wildcard certificate covers new services straight away

Cons:

- Traefik and cert-manager are ours to upgrade, scale and monitor
- AWS WAF cannot be attached to an NLB

### Option 2: ALB with Gateway API (no Traefik)

Pros:

- EKS Auto Mode supports the Gateway API with no separate controller to install
- Certificates are handled by AWS Certificate Manager (ACM)
- AWS WAF can be attached

Cons:

- Does not use Traefik
- cert-manager would not be handling public HTTPS

## Comparison

| Driver | Option 1: NLB with Traefik | Option 2: ALB with Gateway API |
|---|---|---|
| Use Traefik | Yes, it does the routing | No, the ALB does the routing |
| Use cert-manager | Yes, it issues the certificates | No, ACM issues them |
| Little to run | Partly, AWS runs the NLB and we run the rest | Yes, AWS manages the ALB |
| AWS WAF | No, not supported on an NLB | Yes, can be attached |
| Low running cost | Partly, similar base price plus Traefik compute | Partly, similar base price |
| Cost (eu-west-2) | About $35 per month, plus compute for Traefik and cert-manager | About $36 per month |

## Decision

We have decided to use an NLB spanning all three availability zones, with Traefik and cert-manager.

The NLB passes TCP 80 and 443 to Traefik, which ends TLS and routes to services.

- Terraform creates the NLB (`modules/nlb` in linkly-platform), not EKS Auto Mode. It is internet-facing, in the public subnets, and uses the VPC module's NLB security group, which allows only TCP 80 and 443 in and only Traefik's ports out.
- Two TCP listeners: 80 forwards to a target group on 8000 (Traefik's `web` entrypoint) and 443 to one on 8443 (`websecure`). Target groups use IP targets and are tagged `eks:eks-cluster-name` so Auto Mode can register them.
- Traefik's Service is ClusterIP, so Auto Mode does not create a second NLB. Two TargetGroupBindings (`eks.amazonaws.com/v1`), installed with the Traefik Helm release, register Traefik's pod IPs in the target groups.
- We moved from Auto Mode to Terraform because Auto Mode's supported NLB annotations do not include attaching our own security group, and Terraform puts the NLB in the plan with its tags like every other resource.
- Cross-zone load balancing is switched on.
- Traefik runs at least three replicas, spread across zones, with a PodDisruptionBudget.
- cert-manager uses Let's Encrypt with the DNS-01 challenge through Route 53, using an IAM role limited to the one hosted zone. We test against the staging endpoint first.
- Certificates are declared as `Certificate` resources and stored as Kubernetes Secrets that every Traefik replica reads.
- HTTP redirects to HTTPS.

This approach was chosen over the alternative because it meets the requirement to use Traefik and cert-manager. The ALB option would be less to run, but it replaces Traefik.

## Consequences

Benefits: This decision enables us to manage all routing in one place and cover new services with a wildcard certificate.

Trade-offs: By choosing this approach, we accept more to run ourselves, no AWS WAF at the load balancer and no ACM certificates for public traffic.

Risks: The primary risks associated with this decision are expired certificates, a leaked wildcard private key, Traefik becoming unavailable, and the NLB's target groups not being filled with Traefik's pods.

Mitigations: These risks will be mitigated by expiry alerts, tight access to the certificate Secret and multiple Traefik replicas.

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Certificate fails to renew | Low | High | Alert well before expiry |
| Wildcard private key is exposed | Low | High | Restrict access to the Secret |
| Traefik outage takes all services offline | Low | High | Three replicas across zones and a PodDisruptionBudget |
| Real client IP is lost | Medium | Medium | Configure and test client IP preservation |
| Target groups stay empty because the cluster tag is missing | Low | High | Tag set from the EKS module's output, target health checked after apply |
| Auto Mode deletes a target group when its TargetGroupBinding is removed | Low | Medium | Next apply recreates it, and the bindings take the new ARN from Terraform |
| Traefik release and cluster share a Terraform state, so teardown order matters | Medium | Medium | Destroy the release before the cluster; follow-up ticket to move add-ons to their own state |

## Cost implications

The expected cost implications of this decision are shown below, using 730 hours a month, one capacity unit on average and three public IPv4 addresses (one per zone).

| Item | NLB option | ALB option |
|---|---|---|
| Load balancer hours at $0.0265 | $19.35 | $19.35 |
| One capacity unit (NLCU $0.006, LCU $0.0084 per hour) | $4.38 | $6.13 |
| Three public IPv4 addresses at $0.005 per hour each | $10.95 | $10.95 |
| **Total per month** | **$34.68** | **$36.43** |

Traffic above one capacity unit, data transfer, EKS compute and Auto Mode fees are extra. Let's Encrypt certificates and public ACM certificates used on an ALB carry no certificate fee. Prices are list prices checked on 2026-12-04 and should be confirmed before approval.

## References

- TEAMDELTA-2: Write ADRs for front door, ingress and GitOps
- ADR-0005: Generate Argo CD Applications with ApplicationSets
- TEAMDELTA-49: Install Traefik behind the Network Load Balancer
- linkly-platform PRs #30, #41 and #42
- [EKS Auto Mode: configure Network Load Balancers](https://docs.aws.amazon.com/eks/latest/userguide/auto-configure-nlb.html)