# ADR-0004: Expose services through an NLB with Traefik and cert-manager

Status: Accepted  
Date: 2026-12-04  
Author(s): Humdaan Rafique  
Ticket: TEAMDELTA-2  
Updated: 2026-12-14, TEAMDELTA-49 (the NLB is now created by Terraform)  
Updated: 2026-12-24, TEAMDELTA-132 (public HTTPS now uses ACM instead of Let's Encrypt)

## Updates

**2026-12-26:**

- Dev has one public zone. Prod has three.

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

Option 1 first used Let's Encrypt for the public certificate. It was updated on 2026-12-24, after we moved to AWS Certificate Manager (ACM).

### Option 1: NLB with Traefik, ACM and cert-manager

Pros:

- Uses Traefik, as Linkly requires
- ACM issues and renews the public certificate
- cert-manager stays in use for the internal certificate between the NLB and Traefik
- All routing rules live in Traefik
- A wildcard certificate covers new services straight away

Cons:

- Traefik and cert-manager are ours to upgrade, scale and monitor
- AWS WAF cannot be attached to an NLB

### Option 2: ALB with Gateway API (no Traefik)

Pros:

- EKS Auto Mode supports the Gateway API with no separate controller to install
- ACM issues and renews the public certificate, the same as Option 1
- AWS WAF can be attached

Cons:

- Does not use Traefik
- Does not use cert-manager

## Comparison

| Driver | Option 1: NLB with Traefik | Option 2: ALB with Gateway API |
|---|---|---|
| Use Traefik | Yes, it does the routing | No, the ALB does the routing |
| Use cert-manager | Partly, for the internal certificate only. ACM issues the public one | No, ACM issues the public certificate |
| Little to run | Partly, AWS runs the NLB and ACM, and we run the rest | Yes, AWS manages the ALB and ACM |
| AWS WAF | No, not supported on an NLB | Yes, can be attached |
| Low running cost | Partly, similar base price plus Traefik compute | Partly, similar base price |
| Cost (eu-west-2) | About $35 per month, plus compute for Traefik and cert-manager | About $36 per month |

## Decision

We have decided to use an NLB spanning all three availability zones, with Traefik for routing, ACM for public HTTPS and cert-manager for the internal certificate only.

The NLB ends public HTTPS with an ACM certificate, then opens a new TLS connection to Traefik, which routes to services. Port 80 is passed straight to Traefik over TCP.

- Terraform creates the NLB (`modules/nlb` in linkly-platform), not EKS Auto Mode. It is internet-facing, in the public subnets, and uses the VPC module's NLB security group, which allows only TCP 80 and 443 in and only Traefik's ports out.
- Two listeners: TCP 80 forwards to a target group on 8000 (Traefik's `web` entrypoint) and TLS 443 to one on 8443 (`websecure`). Target groups use IP targets and are tagged `eks:eks-cluster-name` so Auto Mode can register them.
- Traefik's Service is ClusterIP, so Auto Mode does not create a second NLB. Two TargetGroupBindings (`eks.amazonaws.com/v1`), installed with the Traefik Helm release, register Traefik's pod IPs in the target groups.
- We moved from Auto Mode to Terraform because Auto Mode's supported NLB annotations do not include attaching our own security group, and Terraform puts the NLB in the plan with its tags like every other resource.
- Cross-zone load balancing is switched on.
- In prod, Traefik runs three replicas, spread across zones where possible, with a PodDisruptionBudget. Dev runs one replica.
- HTTP redirects to HTTPS.

This approach was chosen over the alternative because it meets the requirement to use Traefik and keeps cert-manager in use, although no longer for public HTTPS. The ALB option would be less to run, but it replaces Traefik.

### Certificates

| Certificate | Covers | Issued by | Renewed by |
|---|---|---|---|
| Public | Browser to NLB | ACM | ACM |
| Internal | NLB to Traefik | cert-manager, self-signed | cert-manager |

- Public HTTPS first used a Let's Encrypt wildcard certificate, issued by cert-manager and stored in the cluster. We tear the platform down between sessions (ADR-0001), so every rebuild asked Let's Encrypt for a new certificate and risked reaching its rate limits.
- The ACM certificates are created in the linkly-platform bootstrap, outside the cluster, so they survive a teardown. cert-manager also no longer needs an IAM role that can change Route 53.
- ACM renews the public certificates itself. cert-manager plays no part in that.
- cert-manager only issues the internal certificate that encrypts traffic between the NLB and Traefik. It lasts 90 days and cert-manager renews it 30 days before it expires.

### Addresses

| Environment | Format | Example | ACM certificate |
|---|---|---|---|
| Prod | `<service>.delta.tm-ibrahimali.com` | `pixel-wall.delta.tm-ibrahimali.com` | `*.delta.tm-ibrahimali.com` |
| Dev | `<service>.dev.delta.tm-ibrahimali.com` | `pixel-wall.dev.delta.tm-ibrahimali.com` | `*.dev.delta.tm-ibrahimali.com` |

A wildcard only covers one level of the name, so `*.delta.tm-ibrahimali.com` does not cover dev addresses. We gave dev its own certificate.

## Consequences

Benefits: This decision enables us to manage all routing in one place and cover new services with a wildcard certificate that survives a cluster rebuild.

Trade-offs: By choosing this approach, we accept more to run ourselves, no AWS WAF at the load balancer and two sets of certificates instead of one. The NLB does not validate Traefik's certificate, so the internal connection is encrypted but relies on the VPC for trust.

Risks: The primary risks associated with this decision are expired certificates, Traefik becoming unavailable, and the NLB's target groups not being filled with Traefik's pods.

Mitigations: These risks will be mitigated by keeping the ACM validation records in Terraform and running multiple Traefik replicas.

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| ACM certificate fails to renew because its validation record is missing or no NLB is using it | Low | High | Validation records are managed in the bootstrap Terraform. Check the renewal status if the platform has been torn down for a long time |
| Traefik outage takes all services offline | Low | High | In prod, three replicas across zones and a PodDisruptionBudget |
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

Traffic above one capacity unit, data transfer, EKS compute and Auto Mode fees are extra. Public ACM certificates used on a load balancer carry no certificate fee. A capacity unit covers fewer new connections with TLS on the NLB (50 a second, compared with 800 for TCP), so heavy traffic would cost more than before. Prices are list prices checked on 2026-12-04 and should be confirmed before approval.

## References

- TEAMDELTA-2: Write ADRs for front door, ingress and GitOps
- ADR-0005: Generate Argo CD Applications with ApplicationSets
- TEAMDELTA-49: Install Traefik behind the Network Load Balancer
- TEAMDELTA-132: Write down why public HTTPS uses ACM
- ADR-0001: Keep EKS Auto Mode, and run the platform only during work sessions
- linkly-platform PRs #30, #41 and #42 (NLB), #106 (move to ACM), #112 and #114 (prod addresses)
- [EKS Auto Mode: configure Network Load Balancers](https://docs.aws.amazon.com/eks/latest/userguide/auto-configure-nlb.html)
- [ACM: renewal for domains validated by DNS](https://docs.aws.amazon.com/acm/latest/userguide/dns-renewal-validation.html)
- [Elastic Load Balancing pricing](https://aws.amazon.com/elasticloadbalancing/pricing/)
- [Target groups for Network Load Balancers](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/load-balancer-target-groups.html)
