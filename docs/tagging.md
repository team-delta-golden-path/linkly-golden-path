# Tagging standard

Every AWS resource must have the five tags below, so we can see where our AWS costs come from and how each resource is managed.

## Tag keys and allowed values

| Key | Allowed values |
|---|---|
| `team` | `platform` |
| `component` | `networking`, `cluster`, `identity`, `terraform-state` |
| `environment` | `dev`, `prod`, `bootstrap` (resources created once by the bootstrap run, used by both environments) |
| `project` | `linkly` |
| `managed-by` | `terraform` |

- `team = platform` is for the infrastructure the platform team runs. Squad names will be added when squads request their own AWS resources.
- `managed-by = terraform` shows the resource is managed through our code. A resource without it was created some other way, e.g. by hand in the console.
- Keys and values are lowercase. Tag keys are case-sensitive, so `Team` and `team` would count as different tags.
- Every resource that supports tags is tagged, including free ones (IAM, security groups). This keeps the rule simple and makes every resource easy to identify in the console.
- To add a new value, open a PR that updates this file.

## Choosing a component

| Question | `component` |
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
| `environment`, `project`, `managed-by` | AWS provider `default_tags` | The same for every resource in a Terraform run, so they're set once and can't be forgotten |
| `team`, `component` | On each resource, or once on a module's `tags` input | The values change from resource to resource |

Exception: the Terraform state buckets are created in the bootstrap run but each belongs to one environment, so each bucket sets `environment` itself, which overrides the bootstrap default.

Code review must reject any taggable resource missing `team` or `component`.

## Plan for resources created from inside the cluster

EKS creates these resources from config we define, so `default_tags` and resource tags don't reach them. The plan is to tag them in that config:

| Resource | How it will be tagged |
|---|---|
| NLB in front of Traefik | Add the `service.beta.kubernetes.io/aws-load-balancer-additional-resource-tags` annotation to Traefik's Service in its Helm values |
| Nodes (including their disks and network interfaces) | Add `tags` to our own NodeClass |

Both get `team=platform`, `component=cluster`, `project=linkly`, `managed-by=terraform`, plus the environment. `default_tags` doesn't reach them, so all five tags have to be written in their config.

This will be done in a follow-up ticket.

## Cost allocation tags to activate

Tags only appear in the bill once their keys are activated in Billing and Cost Management → Cost allocation tags. Activate these keys:

- `team`
- `component`
- `environment`
- `project`

`managed-by` is for identifying how a resource is managed, not for splitting costs, so it doesn't need activating.

A key appears on that page up to 24 hours after it's first applied to a resource, and activation can take up to another 24 hours.