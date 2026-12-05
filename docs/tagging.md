# Tagging standard

Every AWS resource must have the four tags below, so finance can see what each squad spends.

## Tag keys and allowed values

| Key | Allowed values |
|---|---|
| `team` | `shared`, `links`, `analytics`, `accounts`, `growth`, `integrations`, `mobile` |
| `service` | The service name, e.g. `link-api`, `click-worker`. Shared infrastructure uses `shared-infra` |
| `environment` | `dev`, `prod` |
| `cost-centre` | Same value as `team` |

- `shared` is for infrastructure every squad uses at once: VPC, NAT gateway, EKS cluster, nodes and load balancer. A tag can only hold one value, so this isn't charged to a single squad.
- No cost centre codes were provided, so `cost-centre` uses the same value as `team`.
- Keys and values are lowercase. Tag keys are case-sensitive, so `Team` and `team` would count as different tags.
- To add a new value (e.g. a new squad), open a PR that updates this file.

## How tags are applied

| Tag | Where it's set | Why |
|---|---|---|
| `environment` | AWS provider `default_tags` | Every resource in a Terraform run is in the same environment, so it's set once and can't be forgotten |
| `team`, `service`, `cost-centre` | On each resource | The values change from resource to resource |

Code review must reject any resource missing `team`, `service` or `cost-centre`.

## Plan for resources created from inside the cluster

EKS creates these resources, not Terraform, so `default_tags` and resource tags don't reach them. The plan is to tag them in the Kubernetes config that creates them:

| Resource | How it will be tagged |
|---|---|
| NLB in front of Traefik | Add the `service.beta.kubernetes.io/aws-load-balancer-additional-resource-tags` annotation to Traefik's Service in its Helm values |
| Nodes (including their disks and network interfaces) | Add `tags` to our own NodeClass |

Both are used by every squad, so they get `team=shared`, `service=shared-infra`, `cost-centre=shared`, plus the environment.

This will be done in a follow-up ticket.

## Cost allocation tags to activate

Tags only appear in the bill once their keys are activated in Billing and Cost Management → Cost allocation tags. Activate these keys:

- `team`
- `service`
- `environment`
- `cost-centre`

A key appears on that page up to 24 hours after it's first applied to a resource, and activation can take up to another 24 hours.