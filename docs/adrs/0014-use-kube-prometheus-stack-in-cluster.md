# ADR-0014: Use kube-prometheus-stack in the cluster for metrics and dashboards

- **Status:** Accepted
- **Date:** 2026-12-14
- **Author(s):** Ibrahim Ali
- **Ticket:** TEAMDELTA-35

## Updates

**2026-12-26:**

- The platform node pools do use `t3.medium`, and list it first.

## Context

We need to choose how Linkly collects metrics and shows dashboards for the platform and for the services developers ship through the golden path. The choice must be written down with its cost so that Linkly knows what it pays for dashboards each month.

Monitoring is a known gap at Linkly today. The last new service, `reports-api`, launched with no monitoring and a customer found the first bug. `mobile-gateway` has no dashboard, so problems are found by customers. Linkly's requirement is that a new service is "live on HTTPS with a dashboard" within 30 minutes. Our [30-minute time budget](../30-minute-time-budget.md) gives the dashboard step 1 minute, and the front door checks that the dashboard exists before it tells the developer (ADR-0010).

The platform runs on one EKS Auto Mode cluster in eu-west-2, shared by dev and prod and defined in `linkly-platform` (`terraform/modules/eks`). It uses Auto Mode's built-in `system` and `general-purpose` node pools, which only launch on-demand C, M and R instances of generation 5 or newer, and has Auto Mode block storage turned on. During the 4-week build the platform runs only during work sessions and is torn down after each one, within a $200 budget (ADR-0001). Container logs already go to CloudWatch Logs (ADR-0008), so this ADR covers metrics and dashboards only. After this quarter the platform is handed to Linkly's platform team of 2 engineers, and Linkly has 38 engineers who could use the dashboards.

The key considerations influencing this decision are:

| Driver | Source | Weight |
| --- | --- | --- |
| Must include Grafana | Linkly requirement | High |
| Every new service is live with a dashboard within 30 minutes, with nothing done by hand | Linkly requirement (Kemi, CTO) | High |
| Stay within $200 of AWS for the 4-week build (ADR-0001) | Linkly requirement | High |
| Low, predictable monthly cost with no waste | Stakeholder (Dan, head of finance) | High |
| Collects metrics from our platform components (Traefik, Argo CD, cert-manager, External Secrets Operator, Kyverno) | Our recommendation | High |
| Developers can check their own service's health without asking anyone | Stakeholder (Priya, backend developer) | Medium |
| Every service's dashboard looks the same, for on-call | Stakeholder (Jas, on-call engineer) | Medium |
| Low running effort, so squads can use it without us after the quarter | Stakeholder (Kemi, CTO) | Medium |
| No one gets admin they don't need | Stakeholder (Amara, head of security) | Medium |

## Options considered

### Option 1: kube-prometheus-stack in the cluster

Prometheus, Alertmanager, Grafana, node-exporter and kube-state-metrics, installed from one Helm chart.

- **Pros:**
  - Grafana is included with ready-made Kubernetes dashboards. It has no per-user cost, so all 38 engineers can use it.
  - The only AWS cost is EBS storage, which the cluster already supports through Auto Mode block storage, plus a node if the stack does not fit on the existing ones.
  - It picks up ServiceMonitors and PodMonitors natively, and Grafana loads dashboards and alerts from labelled ConfigMaps. That means the shared Helm chart can ship scraping and a standard dashboard for every service, which is what step 10 of our time budget expects.
  - The team has run this stack before.
  - It is Prometheus-compatible, so moving to AMP later is a `remote_write` change, not a rebuild.
- **Cons:**
  - We run it ourselves: chart upgrades, storage sizing and Prometheus memory tuning.
  - It runs inside the cluster it monitors.
  - There is a single Prometheus replica with short retention.
  - It uses node capacity, and may need an extra node.

### Option 2: Amazon Managed Service for Prometheus (AMP) + Amazon Managed Grafana (AMG)

The AMP managed collector scrapes the cluster, AMP stores the metrics and AMG provides Grafana.

- **Pros:**
  - AWS runs storage, scaling and Grafana.
  - It is highly available across AZs, and monitoring keeps working if the cluster is down.
  - It uses the same PromQL as Option 1, and uses no node capacity.
- **Cons:**
  - The most expensive option. Ingestion costs about as much per running hour as the rest of the platform combined, and grows with every metric series.
  - Grafana is licensed per active user, so letting developers see their own dashboards costs $5 per viewer each month.
  - Scrape targets are configured on the collector, and dashboards live in AMG rather than shipping with the shared Helm chart.

### Option 3: CloudWatch Container Insights (enhanced observability) + Grafana

The Amazon CloudWatch Observability EKS add-on, with Grafana (AMG or self-hosted) reading CloudWatch as a data source.

- **Pros:**
  - AWS runs the collection and storage.
  - It is a one-click EKS add-on and includes control plane metrics.
  - It sits next to our logs in CloudWatch.
- **Cons:**
  - Grafana is not included and has to be added separately.
  - It only covers cluster, node, pod and container metrics. Traefik, Argo CD and application metrics would need extra custom metrics at extra cost (TBD).
  - The cost grows with every pod.
  - The add-on installs its own Fluent Bit and turns on Application Signals by default. Both would have to be switched off: the first to avoid shipping logs twice alongside ADR-0008, the second to avoid paying for something we don't use.
  - The CloudWatch agent needs its own AWS role (ADR-0012), as the node role only has the minimal worker and ECR pull policies.

### Comparison

| Driver | Option 1: kube-prometheus-stack | Option 2: AMP + AMG | Option 3: Container Insights + Grafana |
| --- | --- | --- | --- |
| Must include Grafana | Yes, in the chart | Yes, AMG | Partly, added separately |
| Live with a dashboard within 30 minutes, nothing by hand | Yes, dashboard from the shared Helm chart (time budget step 10) | Partly, dashboards managed in AMG | Partly, pod metrics only |
| Within $200 for the build | Yes, adds ~$1 (up to ~$32 + fee with a 4th node) | No at 10 hours a day (~$216) | Yes, adds ~$26 to ~$43 |
| Low, predictable monthly cost | Yes, flat storage cost | No, grows with series and users | Partly, grows with pods and users |
| Collects platform component metrics | Yes, ServiceMonitors | Yes, managed collector | No, not without extra custom metrics |
| Developers see their own service health | Yes, no per-user cost | Yes, $5 per viewer | Yes, $5 per viewer if AMG |
| Every dashboard looks the same | Yes, one template in the chart | Partly | Partly |
| Low running effort after handover | Partly, we own upgrades and storage | Yes, AWS runs it | Yes, AWS runs it |
| No unnecessary admin | Yes, Viewer by default | Yes, Viewer licences | Yes, Viewer licences |
| Cost per running hour (eu-west-2) | ~$0.003 (+~$0.09 to ~$0.11 + Auto Mode fee if a 4th node is needed) | ~$0.375 | ~$0.153 |
| Cost per month, 730 hours (eu-west-2) | ~$2.51 (up to ~$84 + Auto Mode fee with a 4th node) | ~$257 to ~$437 | ~$112 to ~$310 |

## Decision

We have decided to run kube-prometheus-stack in the cluster, with Grafana included. We will install it as a core add-on from `linkly-platform` with the Helm provider, the same way as Traefik (ADR-0004, TEAMDELTA-49).

This approach was chosen over the alternatives because it is the only option that meets every High-weight driver:

- **The 30-minute path.** Linkly asked for a service to go "live on HTTPS with a dashboard". Our time budget already assumes Grafana picks up the dashboard and alerts from the shared Helm chart, and ADR-0010 checks the dashboard exists before telling the developer. Option 1 does this natively. It also gives Jas the same view of every service, and lets Priya check her service's health herself.
- **The build budget.** Option 1 adds about $0.003 per running hour, rising to about $0.09 to $0.11 plus the Auto Mode fee only if Auto Mode needs a 4th node. Option 2 adds about $0.375 per running hour, roughly doubling the platform's $0.37 per hour in ADR-0001, and takes the build to about $216 at 10 hours a day, over the $200 budget.
- **Cost once live.** Running a full month, Option 1 costs about $2.51, or up to about $84 plus the Auto Mode fee if it needs its own node. That compares with about $257 to $437 for Option 2 and $112 to $310 for Option 3, depending on how many of Linkly's 38 engineers log in. Dan "doesn't mind spending money, minds wasting it". Paying hundreds of dollars a month for what Option 1 does for a fraction of that would be waste.
- **Coverage.** Option 1 scrapes our platform components natively. ADR-0004 makes Traefik and cert-manager "ours to upgrade, scale and monitor". Option 3 cannot do this without extra custom metrics.

The trade-off is running effort, which is where the stakeholders pull in different directions. Kemi says that after this quarter "the squads need to be able to use it without you", which favours the managed Options 2 and 3. Dan's focus on cost favours Option 1. We balance them this way:

- **Squads only use Grafana.** They don't maintain anything, so they can use it without us.
- **Linkly's platform team does the upkeep.** It is a single Helm chart, upgraded through reviewed PRs.
- **There is a way out.** AMP uses the same data model, so if running Prometheus becomes too much for 2 engineers, we can move to AMP with `remote_write` without rebuilding the dashboards.

## Consequences

- **Benefits:** This decision enables us to make a dashboard part of every new service, at almost no AWS cost and with no per-user charge. That closes the gap where services like `reports-api` and `mobile-gateway` went live without monitoring.
- **Trade-offs:** By choosing this approach, we accept:
  - Linkly's platform team owns Prometheus upgrades and sizing.
  - Monitoring uses node capacity.
  - There is one Prometheus replica with 14-day retention and no long-term history.
  - Metric history is lost on every teardown during the build (ADR-0001).
- **Risks:** The primary risks associated with this decision are:
  - Monitoring goes down with the cluster.
  - Prometheus outgrows its memory, disk or the nodes.
  - Storage volumes are left billing after teardown.
  - Grafana gives more access than people need.
- **Mitigations:** These risks will be mitigated by the actions in the table below.

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| A cluster outage also takes down dashboards and alerts | Low | High | Keep CloudWatch alarms on signals from outside the cluster (NLB healthy host count) |
| The stack does not fit on the existing nodes and Auto Mode adds one | Medium | Medium (~$0.09 to ~$0.11 per hour + Auto Mode fee) | Set resource requests, check node use after install, review ADR-0001 if the node count passes 6 |
| Prometheus runs out of memory or disk as services grow | Medium | Medium | Resource limits, 14-day retention, alert on PVC usage, review the series count regularly |
| The EBS volumes behind the Prometheus and Grafana PVCs are left behind after teardown and keep billing | Medium | Low | Teardown deletes the monitoring release and its PVCs before destroying the cluster. `scripts/check-running.sh` already fails on unattached EBS volumes, so anything left behind is caught |
| Gaps in metrics when Auto Mode replaces the node running Prometheus | Medium | Low | Accept for now. Move to AMP via `remote_write` if gaps matter |
| Linkly's platform team has no time for chart upgrades | Medium | Medium | Pin the chart version, upgrade through reviewed PRs, revisit if upkeep becomes too much work |
| Grafana is exposed without proper access control, or users get admin | Low | High | Traefik HTTPRoute on the wildcard TLS certificate (ADR-0004), admin password from Secrets Manager via External Secrets Operator (ADR-0009), anonymous access off, users get Viewer by default (Amara: "Nobody should have admin") |
| Services with no web endpoint, such as queue workers, are not scraped | Medium | Medium | The shared chart offers a PodMonitor for workers, which still need to expose a metrics port (Tom's `click-worker` only reads from a queue) |

## Cost implications

The expected cost implications of this decision are about $0.003 per running hour, or about $2.51 for a full month. An extra node is needed only if the stack does not fit on the existing nodes.

Prices are AWS on-demand list prices for EU (London), taken from the AWS pricing pages with Europe (London) selected on 2026-12-14. The exception is the extra node, which is from third-party price lists and must be confirmed in the AWS Pricing Calculator. The built-in `general-purpose` node pool can only launch C, M and R instances of generation 5 or newer, so a t3.medium (as priced in ADR-0001) cannot be added. The cheapest 2 vCPU options in London are about $0.091 per hour (c6a.large) to $0.111 per hour (m5.large), plus the Auto Mode fee for that instance (TBD).

Usage assumptions (TBD, to be measured once Option 1 is running):

- A 30-second scrape interval and about 30,000 active series.
- About 60 pods and 80 containers across dev and prod.
- About 1 vCPU and 3 GB of memory for the stack.
- 2 Grafana editors (the platform team), and up to 36 viewers if all 38 of Linkly's engineers log in.
- A month is 730 hours (43,800 minutes), as in ADR-0001.

**Option 1: kube-prometheus-stack** ([EBS pricing](https://aws.amazon.com/ebs/pricing/), [EC2 on-demand pricing](https://aws.amazon.com/ec2/pricing/on-demand/), [EKS pricing](https://aws.amazon.com/eks/pricing/))

| Item | Calculation | Per running hour | Per month |
| --- | --- | --- | --- |
| EBS gp3 storage | 27 GB (Prometheus 20, Grafana 5, Alertmanager 2) x $0.0928 per GB-month | $0.003 | $2.51 |
| Extra node, only if needed | 1 x c6a.large to m5.large, ~$0.091 to ~$0.111 per hour (to confirm), plus Auto Mode fee (TBD) | ~$0.091 to ~$0.111 + fee | ~$66 to ~$81 + fee |
| Grafana users | Open-source Grafana, no licence | $0 | $0 |
| **Total** | | **$0.003, or ~$0.094 to ~$0.114 + fee with a 4th node** | **$2.51, or ~$69 to ~$84 + fee with a 4th node** |

**Option 2: AMP + AMG** ([AMP pricing](https://aws.amazon.com/prometheus/pricing/), [AMG pricing](https://aws.amazon.com/grafana/pricing/))

| Item | Calculation | Per running hour | Per month |
| --- | --- | --- | --- |
| Samples ingested | Per hour: 30,000 x 120 = 3.6M at $0.90 per 10M. Per month: 2.628B, first 2B at $0.90 per 10M = $180, remaining 0.628B at $0.35 per 10M = $21.98 | $0.324 | $201.98 |
| Collector hours | $0.04 per hour x 730 | $0.040 | $29.20 |
| Samples collected | $0.03 per 10M samples | $0.011 | $7.88 |
| Storage | ~2 bytes per sample, about 5 GB added per month x $0.03 | <$0.001 | <$1 |
| Query samples processed | $0.10 per billion, depends on dashboard use | TBD | TBD |
| AMG licences | 2 editors x $9 = $18, plus up to 36 viewers x $5 = $180. Free during the build (90-day trial, up to 5 users) | n/a | $18 to $198 |
| **Total** | | **~$0.375** | **~$257 to ~$437** |

**Option 3: Container Insights + Grafana** ([CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/))

| Item | Calculation | Per running hour | Per month |
| --- | --- | --- | --- |
| Observations | Per minute: cluster 1,720 + 3 nodes x 68 + 60 pods x 138 + 80 containers x 21 + ~30 workloads x 7 + ~20 services x 2 + ~10 namespaces x 2 = ~12,150, at $0.21 per 1M | $0.153 | $111.76 |
| Grafana | Self-hosted ($0), or AMG with 2 editors and up to 36 viewers | n/a | $0 to $198 |
| Performance log storage, custom metrics for Traefik, Argo CD and apps | Charged separately | TBD | TBD |
| **Total** | | **~$0.153 + TBD** | **~$112 to ~$310 + TBD** |

The per-unit observation figures come from AWS's worked EKS example on the CloudWatch pricing page.

**Effect on the $200 build budget**

Base figures are ADR-0001's estimate for the platform: about $69 at 6 hours a day (168 running hours) and $111 at 10 hours a day (280 running hours).

| Pattern | Platform today (ADR-0001) | + Option 1 | + Option 2 | + Option 3 |
| --- | --- | --- | --- | --- |
| Up 6 hours a day (168 h) | ~$69 | ~$70 (~$85 to ~$88 + fee with a 4th node) | ~$132 | ~$95 |
| Up 10 hours a day (280 h) | ~$111 | ~$112 (~$137 to ~$143 + fee with a 4th node) | ~$216, over budget | ~$154 |

The free tier has no material effect on these figures. Prices exclude VAT.

## References

- [Amazon Managed Service for Prometheus pricing](https://aws.amazon.com/prometheus/pricing/) (Europe (London) selected)
- [Amazon Managed Grafana pricing](https://aws.amazon.com/grafana/pricing/)
- [Amazon CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/), Container Insights with enhanced observability for EKS (Europe (London) selected)
- [Amazon EBS pricing](https://aws.amazon.com/ebs/pricing/) (Europe (London) selected)
- [Amazon EC2 on-demand pricing](https://aws.amazon.com/ec2/pricing/on-demand/) and [Amazon EKS pricing](https://aws.amazon.com/eks/pricing/) (extra node and Auto Mode fee, to confirm)
- [Enable or disable built-in NodePools, Amazon EKS User Guide](https://docs.aws.amazon.com/eks/latest/userguide/set-builtin-node-pools.html) (C, M and R families, generation 5 or newer)
- [What is Amazon Managed Service for Prometheus?](https://docs.aws.amazon.com/prometheus/latest/userguide/what-is-Amazon-Managed-Service-Prometheus.html)
- [Container Insights for Amazon EKS](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/ContainerInsights.html)
- [Amazon CloudWatch Observability EKS add-on](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/install-CloudWatch-Observability-EKS-addon.html)
- ADR-0001: Keep EKS Auto Mode, and run the platform only during work sessions
- ADR-0004: Expose services through an NLB with Traefik and cert-manager
- ADR-0008: Use Fluent Bit to ship container logs to CloudWatch Logs
- ADR-0009: Use External Secrets Operator with AWS Secrets Manager
- ADR-0010: Resume failed new-service requests from where they stopped
- ADR-0012: Give each service its own AWS role through EKS Pod Identity
- ADR-0013: Tag every AWS resource with its team, service, environment and cost centre
- 30-minute time budget: docs/30-minute-time-budget.md (step 10, dashboard)
- linkly-platform: terraform/modules/eks/main.tf (Auto Mode node pools, block storage), terraform/environments/prod/terraform.tfvars (tag values, log retention), scripts/check-running.sh (unattached EBS volume check)
- Linkly company notes: linkly/company.md (CTO's request, `reports-api` and `mobile-gateway`, platform team, 38 engineers)
- Linkly interview notes: linkly/interviews.md (Kemi, Dan, Priya, Jas, Amara, Tom)
- Ticket TEAMDELTA-35