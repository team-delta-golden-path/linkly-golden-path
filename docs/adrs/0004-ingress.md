# ADR-0002: Expose services through an NLB with Traefik and cert-manager

Status: Proposed  
Date: 2026-12-04  
Author(s): Humdaan Rafique  
Ticket: TEAMDELTA-2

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

- EKS Auto Mode creates the NLB from Traefik's Service, using `loadBalancerClass: eks.amazonaws.com/nlb`. It is internet-facing and sends traffic to pod IPs.
- Cross-zone load balancing is switched on.
- Traefik runs at least three replicas, spread across zones, with a PodDisruptionBudget.
- cert-manager uses Let's Encrypt with the DNS-01 challenge through Route 53, using an IAM role limited to the one hosted zone. We test against the staging endpoint first.
- Certificates are declared as `Certificate` resources and stored as Kubernetes Secrets that every Traefik replica reads.
- HTTP redirects to HTTPS.

This approach was chosen over the alternative because it meets the requirement to use Traefik and cert-manager. The ALB option would be less to run, but it replaces Traefik.

## Consequences

Benefits: This decision enables us to manage all routing in one place and cover new services with a wildcard certificate.

Trade-offs: By choosing this approach, we accept more to run ourselves, no AWS WAF at the load balancer and no ACM certificates for public traffic.

Risks: The primary risks associated with this decision are expired certificates, a leaked wildcard private key and Traefik becoming unavailable.

Mitigations: These risks will be mitigated by expiry alerts, tight access to the certificate Secret and multiple Traefik replicas.

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Certificate fails to renew | Low | High | Alert well before expiry |
| Wildcard private key is exposed | Low | High | Restrict access to the Secret |
| Traefik outage takes all services offline | Low | High | Three replicas across zones and a PodDisruptionBudget |
| Real client IP is lost | Medium | Medium | Configure and test client IP preservation |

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
- ADR-0003: Generate Argo CD Applications with ApplicationSets
