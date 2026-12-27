# ADR-0008: Use Fluent Bit to ship container logs to CloudWatch Logs

- **Status:** Accepted
- **Date:** 2026-12-04
- **Author(s):** Ibrahim Ali
- **Ticket:** TEAMDELTA-3
- **Updated:** 2026-12-27 (logs are kept for 7 days in dev and 14 days in prod)

## Context

We need to collect the container logs of every service running on the EKS cluster and send them to Amazon CloudWatch Logs. The cluster has 3 nodes, so a log agent runs on each of them alongside the services.

Today, Linkly's on-call engineer reports that "every service logs and reports health differently, or not at all", and that "at 3am I can't tell which service is broken, who owns it, or how it was deployed". Every service on the platform should send its logs the same way, to a place where they can be found by service and owner.

We need to choose the log agent that runs on each node and ships these logs to CloudWatch Logs, and decide how the logs are organised once they arrive.

The key considerations influencing this decision are:

| Driver | Source | Weight |
| --- | --- | --- |
| Logs can be found by service, environment and owning team | Stakeholder (Jas, on-call engineer) | High |
| A supported way to send logs to CloudWatch Logs | Our recommendation | High |
| Light on node resources, as the cluster has 3 nodes | Our recommendation | High |
| Low operational load for the platform team after handover | Stakeholder (Kemi, CTO) | Medium |
| Logging spend is visible per team and not wasted | Stakeholder (Dan, head of finance) / Linkly requirement (tagging) | Medium |

## Options considered

### Option 1: Fluent Bit

A lightweight log processor and forwarder, written in C, running on every node and sending container logs to CloudWatch Logs.

- **Pros:**
  - AWS's recommended forwarder for sending logs to CloudWatch Logs
  - Very small footprint. The Fluent Bit project lists its memory use at around 1MB, against more than 60MB for Fluentd
  - Has a built-in CloudWatch Logs output, so there are fewer parts to install and maintain
  - Fluentd can be added behind it later as an aggregator if we ever need complex routing
- **Cons:**
  - Fewer plugins than Fluentd (more than 100 built in, against more than 1,000 for Fluentd)
  - Weaker at aggregating and routing logs between many destinations

### Option 2: Fluentd

A log collector, processor and aggregator, written mainly in Ruby, running on every node and sending container logs to CloudWatch Logs.

- **Pros:**
  - Large plugin ecosystem (more than 1,000 external plugins)
  - Strong routing and aggregation features
- **Cons:**
  - AWS deprecated support for Fluentd as a log forwarder to CloudWatch Logs on 10 February 2025 and recommends Fluent Bit instead
  - Heavier on each node (more than 60MB of memory), which is a bigger share of capacity on a 3 node cluster
  - More for a stretched platform team to run and keep updated

### Comparison

| Driver | Option 1: Fluent Bit | Option 2: Fluentd |
| --- | --- | --- |
| Logs found by service, environment and team | Yes, one tagged log group per service per environment | Yes, same log group layout |
| Supported way to send logs to CloudWatch Logs | Yes, recommended by AWS | No, deprecated by AWS for CloudWatch Logs |
| Light on node resources | Yes, around 1MB of memory | No, more than 60MB of memory |
| Low operational load | Yes, single lightweight agent | Partly, heavier agent with more plugins to maintain |
| Logging spend visible per team and not wasted | Yes, through tags and retention on the log groups | Yes, same |
| Cost (eu-west-2) | Same CloudWatch Logs costs for both | Same CloudWatch Logs costs for both |

## Decision

We have decided to use Fluent Bit (Option 1), running on every node, to send container logs to CloudWatch Logs. We rejected Fluentd (Option 2).

This approach was chosen over Fluentd for three main reasons. First, AWS has deprecated support for Fluentd as a log forwarder to CloudWatch Logs and recommends Fluent Bit, so choosing Fluentd would mean building on an unsupported path to our chosen destination. Second, Fluent Bit is far lighter on each node. With only 3 nodes, an agent using more than 60MB of memory on each one takes a bigger share of the capacity our services need. Third, Fluent Bit is a single lightweight agent with a built-in CloudWatch Logs output, which leaves less to run for Linkly's platform team, who are "two engineers, both busy keeping the lights on", and who will own the platform after this quarter.

Fluentd's main advantage is its plugin ecosystem and routing features. We do not need complex routing now, as all logs go to one destination. If we need it later, Fluentd can be added behind Fluent Bit as an aggregator without replacing it.

Logs will be organised as one log group per service per environment, for example `link-api` in `dev` and `link-api` in `prod` each have their own log group. Every log group is tagged with its team, service, environment and cost centre. Each service's log groups are created, with their tags, by the front door when a new service is requested. If a log group is ever missing, Fluent Bit creates it, so no logs are lost.

This directly addresses the on-call engineer's problem: when something breaks at 3am, the logs for that service and environment are in one place, and the team tag shows who owns it. The same tags let Linkly show logging spend per team, answering the head of finance's concern that "nobody can tell me which team spent it".

## Consequences

- **Benefits:** Every service sends logs the same way, using a log agent AWS supports for CloudWatch Logs. Logs can be found by service and environment, and each log group shows its owning team. Log groups are created automatically when a new service is requested, and no logs are lost if one is missing. Logging spend can be shown per team. The agent uses very little of each node's capacity, and there is less for the platform team to run and maintain.
- **Trade-offs:** We accept fewer plugins and weaker routing than Fluentd. Fluent Bit's role needs permission to create log groups, which is broader than only writing logs. Logs older than the retention period are deleted and cannot be recovered.
- **Risks:** Log volume, and so cost, is unknown until services are running. A log group created by Fluent Bit rather than the front door would have no tags. We may later need routing that Fluent Bit cannot do on its own.

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Log volume, and so cost, is higher than expected | Medium | Medium | Monitor ingested bytes per log group. Review noisy services, and revisit the Infrequent Access log class for services with high volume and little querying |
| A log group is created by Fluent Bit instead of the front door, so it has no tags | Low | Medium | Fluent Bit still sets the same retention (7 days in dev, 14 days in prod), so no logs are lost and storage stays bounded. Check for untagged log groups and bring them under the front door's management |
| We later need complex log routing | Low | Low | Add Fluentd behind Fluent Bit as an aggregator |

## Cost implications

Both options send logs to CloudWatch Logs, so the CloudWatch costs are the same whichever agent we choose. The difference between them is node capacity, not a separate AWS charge. Splitting logs into one log group per service per environment does not add cost, as CloudWatch charges for the data ingested and stored, not for the number of log groups.

Prices are for eu-west-2 (London), CloudWatch Logs Standard class, custom logs:

| Item | Rate |
| --- | --- |
| Log ingestion | $0.5985 per GB |
| Log storage | $0.0315 per GB-month (compressed) |
| Logs Insights queries | $0.0059 per GB scanned |
| Live Tail | $0.01 per minute |
| NAT gateway data processing (ADR-0007) | $0.05 per GB |
| Free tier | First 5 GB per month (ingestion, storage and query scanning combined) |

Logs leave the cluster through the NAT gateway (ADR-0007), so each GB costs about $0.65 to ingest ($0.5985 + $0.05), plus storage.

Monthly cost ≈ (GB ingested × $0.6485) + (GB stored, compressed × $0.0315) + (GB scanned × $0.0059), less the free tier.

Log volume is TBD, as it has not been measured yet. Ingestion, not storage, will be the main cost.

### Retention

CloudWatch keeps logs forever by default, so storage grows every month unless a retention period is set. The amount stored at any time is roughly the daily log volume (compressed) multiplied by the number of days kept, so a longer retention period costs more in storage but keeps more history for investigating problems.

| Retention | Storage cost | History available |
| --- | --- | --- |
| 7 days (chosen for dev) | Lowest | Enough for testing, but too short for prod issues noticed late |
| 14 days (chosen for prod) | About 2 times 7 days, then flat | Covers issues noticed up to two weeks later |
| 30 days | About 4 times 7 days, then flat | Covers issues noticed weeks later, at about twice the storage cost of 14 days |
| 90 days | About 3 times 30 days, then flat | Longer history than troubleshooting needs |
| Never expire (default) | Grows every month without limit | All history, at increasing cost |

We will keep each service's logs for 7 days in dev and 14 days in prod (our recommendation). Dev logs are only needed while a change is being tested. Prod keeps two weeks, the same as Prometheus keeps metrics (ADR-0014), so logs and metrics cover the same period when someone investigates a problem. Both keep the storage cost flat rather than growing each month.

## References

- [Send logs to CloudWatch Logs, Amazon CloudWatch User Guide (Fluentd deprecation)](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/Container-Insights-EKS-logs.html)
- [Fluentd and Fluent Bit, Fluent Bit documentation](https://docs.fluentbit.io/manual/about/fluentd-and-fluent-bit)
- [Amazon CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/)
- ADR-0007 (NAT gateway), ADR-0014 (Prometheus)
- Linkly brief: README.md (tagging)
- Linkly company notes: linkly/company.md (platform team)
- Linkly interview notes: linkly/interviews.md (Jas, Kemi, Dan)