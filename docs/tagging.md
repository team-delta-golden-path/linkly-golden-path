# Tagging standard

Every AWS resource must have the tags below, so we can see where our AWS costs come from and how each resource is managed.

## Tag keys and allowed values

| Key | Allowed values | Example |
|---|---|---|
| `Team` | `platform`, `links`, `analytics`, `accounts`, `growth`, `integrations`, `mobile` | `analytics` |
| `Service` | The service name from the front door, or `platform` for shared infrastructure | `click-worker` |
| `CostCentre` | Same as `Team` until Linkly gives us finance cost centre codes (ADR-0013) | `analytics` |
| `Component` | `networking`, `cluster`, `identity`, `terraform-state` (platform infrastructure only) | `networking` |
| `Environment` | `dev`, `prod` | `dev` |
| `Project` | `linkly` | `linkly` |
| `ManagedBy` | `terraform` | `terraform` |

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

## Examples

Full tag sets for real resources. Copy the row closest to what you are building.

### Platform infrastructure

| Resource | `Team` | `Service` | `CostCentre` | `Component` | `Environment` | `Project` | `ManagedBy` |
|---|---|---|---|---|---|---|---|
| Dev VPC | `platform` | `platform` | `platform` | `networking` | `dev` | `linkly` | `terraform` |
| Prod NAT gateway | `platform` | `platform` | `platform` | `networking` | `prod` | `linkly` | `terraform` |
| Dev EKS cluster | `platform` | `platform` | `platform` | `cluster` | `dev` | `linkly` | `terraform` |
| Security group for the dev nodes | `platform` | `platform` | `platform` | `cluster` | `dev` | `linkly` | `terraform` |
| State bucket `linkly-dev-tfstate` | `platform` | `platform` | `platform` | `terraform-state` | `dev` | `linkly` | `terraform` |
| GitHub OIDC provider (shared by both environments) | `platform` | `platform` | `platform` | `identity` | none | `linkly` | `terraform` |

### Resources a squad asks for

Squad resources do not get `Component`. `Team` and `CostCentre` are the squad that owns the service, and `Service` is the service name from the front door request.

| Resource | `Team` | `Service` | `CostCentre` | `Environment` | `Project` | `ManagedBy` |
|---|---|---|---|---|---|---|
| SQS queue for `click-worker` in dev | `analytics` | `click-worker` | `analytics` | `dev` | `linkly` | `terraform` |
| IAM role `svc-click-worker-dev` (ADR-0012) | `analytics` | `click-worker` | `analytics` | `dev` | `linkly` | `terraform` |
| PostgreSQL database for `link-api` in prod | `links` | `link-api` | `links` | `prod` | `linkly` | `terraform` |
| S3 bucket for `campaigns` in dev | `growth` | `campaigns` | `growth` | `dev` | `linkly` | `terraform` |
| Log group for `partner-api` in prod (ADR-0008) | `integrations` | `partner-api` | `integrations` | `prod` | `linkly` | `terraform` |

### In Terraform

`Environment`, `Project` and `ManagedBy` come from the provider's `default_tags`, so a module call only passes the rest:

```hcl
# Platform infrastructure: environments/dev/main.tf
module "vpc" {
  source = "../../modules/vpc"
  # ...
  tags = {
    Team       = "platform"
    Service    = "platform"
    CostCentre = "platform"
    Component  = "networking"
  }
}

# A squad resource created through the front door
module "click_worker_queue" {
  source = "../../modules/sqs-queue"
  # ...
  tags = {
    Team       = "analytics"
    Service    = "click-worker"
    CostCentre = "analytics"
  }
}
```

### Common mistakes

| Wrong | Right | Why |
|---|---|---|
| `Team = Analytics` | `Team = analytics` | Values are lowercase, exactly as in the table above. Cost Explorer treats `Analytics` and `analytics` as different values |
| `team = analytics` | `Team = analytics` | Keys are case-sensitive too |
| `Service = click-worker-dev` | `Service = click-worker`, `Environment = dev` | The environment has its own tag |
| `CostCentre = CC-1001` | `CostCentre = analytics` | Squad names until Linkly gives us finance codes |
| `Component = cluster` on a squad's queue | No `Component` | `Component` is for platform infrastructure only |
| `Service` missing on a squad's bucket | `Service = campaigns` | Without it we cannot show cost per service |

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