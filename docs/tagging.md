# Tagging standard

Every AWS resource must have the tags below, so we can see where our AWS costs come from and how each resource is managed.

## Tag keys and allowed values

| Key | Allowed values |
|---|---|
| `Team` | `platform`, `links`, `analytics`, `accounts`, `growth`, `integrations`, `mobile` |
| `Service` | The service name from the front door, or `platform` for shared infrastructure |
| `CostCentre` | Same as `Team` until Linkly gives us finance cost centre codes (ADR-0013) |
| `Component` | `networking`, `cluster`, `identity`, `terraform-state` |
| `Environment` | `dev`, `prod` |
| `Project` | `linkly` |
| `ManagedBy` | `terraform` |

- `Team = platform` is for the infrastructure the platform team runs. Resources a squad requests use that squad's name.
- `ManagedBy = terraform` shows the resource is managed through our code. A resource without it was created some other way, e.g. by hand in the console.
- Use the tag keys and values exactly as written in this file, on every resource, so tagging stays consistent.
- Every resource that supports tags is tagged, including free ones (IAM, security groups). This keeps the rule simple and makes every resource easy to identify in the console.
- To add a new value, open a PR that updates this file.

## Choosing a component

| Question | `Component` |
|---|---|
| Is it about the network? (VPC, subnets, route tables, NAT gateway, Elastic IPs, VPC endpoints) | `networking` |
| Is it part of the cluster, or does it only exist for it? (EKS cluster, nodes, NLB) | `cluster` |
| Is it about access? (GitHub OIDC provider, IAM roles, IAM policies) | `identity` |
| Is it a Terraform state bucket? | `terraform-state` |
| None of the above | Ask the team and add a new component to this file in a PR |

Supporting resources, such as security groups, use the component of the resource they protect. For example, the nodes' security group is `cluster`.

## How tags are applied

| Tag | Where it's set | Why |
|---|---|---|
| `Environment`, `Project`, `ManagedBy` | AWS provider `default_tags` in `dev` and `prod` | The same for every resource in a Terraform run, so they're set once and can't be forgotten |
| `Project`, `ManagedBy` | AWS provider `default_tags` in `bootstrap` | Bootstrap creates resources for both environments, so it has no single `Environment` |
| `Team`, `Service`, `CostCentre`, `Component` | On each resource, or once on a module's `tags` input | The values change from resource to resource |

Exceptions for resources created in bootstrap:
- Resources that exist once per environment (state buckets, per-environment IAM roles) are created with `for_each`, and each sets `Environment` to `dev` or `prod` itself.
- Resources shared by both environments (the GitHub OIDC provider) don't get an `Environment` tag, because they don't belong to either one.

Code review must reject any taggable resource missing `Team`, `Service` or `CostCentre`, and any platform resource missing `Component`.

## Plan for resources created from inside the cluster

EKS creates these resources from config we define, so `default_tags` and resource tags don't reach them. The plan is to tag them in that config:

| Resource | How it will be tagged |
|---|---|
| NLB in front of Traefik | Add the `service.beta.kubernetes.io/aws-load-balancer-additional-resource-tags` annotation to Traefik's Service in its Helm values |
| Nodes (including their disks and network interfaces) | Add `tags` to our own NodeClass |

Both get `Team=platform`, `Service=platform`, `CostCentre=platform`, `Component=cluster`, `Project=linkly`, `ManagedBy=terraform`, plus the `Environment`. `default_tags` doesn't reach them, so all seven tags have to be written in their config.

This will be done in a follow-up ticket.

## Cost allocation tags to activate

Tags only appear in the bill once their keys are activated in Billing and Cost Management → Cost allocation tags. Activate these keys:

- `Team`
- `Service`
- `CostCentre`
- `Component`
- `Environment`
- `Project`

`ManagedBy` is for identifying how a resource is managed, not for splitting costs, so it doesn't need activating.

A key appears on that page up to 24 hours after it's first applied to a resource, and activation can take up to another 24 hours.