# ADR-0010: Resume failed new-service requests from where they stopped

- **Status:** Accepted
- **Date:** 2026-12-05
- **Author(s):** Humdaan Rafique
- **Ticket:** TEAMDELTA-5

## Updates

**2026-12-26:**

- Terraform is scanned with Trivy, not Checkov. No check looks for missing tags yet.
- A developer's own code is first built after the request is merged, not before approval.

**2026-12-27 — Current stateful orchestration and recovery implementation**

The original design, alternatives and 37-step sequence below remain in this ADR as historical context. **Progress storage, retries, approval handling and prod promotion have changed**; the following describes the current code and should be used for operational decisions.

### Request intake and approval

A `new-service` issue in `linkly-golden-path` invokes `.github/workflows/new-service-validate.yml`. The pipeline validates the issue, source and resource catalogue, including requester team membership. `create_service_request.py` reserves the service name in `linkly-platform` with branch **`service-request/<service>`** and config **`terraform/services/dev/<service>.json`**, reusing a matching reservation and an existing open PR instead of creating duplicates. Without a source repository, it pins the service template and a Go/Python starter. Developer code is **not built before approval**. Current PR checks are Terraform fmt, validation, TFLint, **Trivy IaC scanning** and Terraform plans; there is no Checkov scan. Human review and merge follow GitHub rulesets rather than a 30-minute approval-polling job.

After merge, the repository pipeline creates service GitHub repositories with Terraform and copies the requested source revision together with template workflow files using `initialise-repository.sh`. Terraform grants the service team push access; the repository module does not create a per-service ruleset or request marker. The organisation-wide main-branch ruleset is separate.

### Durable progress and safe transitions

A persistent, **bootstrap-owned DynamoDB `linkly-orchestration` table** tracks per-request progress; its string partition key is `request_id`, with pay-per-request billing, encryption at rest, point-in-time recovery and deletion protection. This table is **not** an optional per-service DynamoDB database. Its lifecycle is separate from disposable dev/prod Terraform stacks.

`scripts/orchestration.py` uses **`<issue-number>-<environment>`** as the request ID and records a SHA-256 hash of the service configuration. It stores infrastructure, repository, image, deployment and verification statuses; infrastructure generation, deployment attempts, and a **900-second deployment claim expiry**. Conditional DynamoDB writes and revision checks reject invalid or stale transitions. Dev apply initialises records and marks infra ready; the repositories apply verifies and records the initial repository commit; image checks verify the image before marking it ready. A deploy may be claimed only when infrastructure, repository and image are ready. Dev teardown invalidates the prior infrastructure generation; rebuild must reconcile readiness again.

The persistent `platform_dispatcher` Lambda is **an EventBridge/ECR-to-GitHub event bridge**, not a resume worker. After a successful ECR push it uses GitHub App credentials from AWS Secrets Manager to dispatch **`repository_dispatch: image-ready`** to `linkly-platform`.

### Retries, delivery and prod

`Deploy services (dev)` is triggered after a successful dev or repositories apply, on the image-ready repository dispatch, or **manually** with `workflow_dispatch`. `deploy-ready-services.sh` invokes `orchestration.py retry` for each service: with infrastructure ready, a deployment left **failed**, **claimed** or **running** is returned to pending. A new attempt is then conditionally claimed and checked against its generation. The script continues to other services after a failure and reports failure at the end. It verifies image signatures and SBOMs, updates `linkly-gitops/dev/<service>/values.yaml`, and checks Argo CD sync, the expected running digest and HTTPS `/healthz`. `report-services.sh` updates a single progress comment on the original issue.

**There is no implemented `/retry` issue-comment handler** in the checked GitHub workflows. To resume a failed dev deployment, fix the root cause and manually run **Deploy services (dev)** on `main`; it will also reconcile after a successful apply or image event. For Terraform failures, rerun the applicable apply workflow. Interrupted infrastructure changes can still require manual Terraform import or lock recovery; a changed service configuration can fail the DynamoDB revision check and is **not automatically migrated**.

Prod is **not** a second front-door run with a `Dev tested` field. A reviewed platform PR updates `terraform/services/prod/<service>.json` with the digest already tested in dev. `Promote services (prod)` verifies **two approvals** and a matching dev digest, applies only permitted prod service resources, and writes the image to `linkly-gitops/prod/<service>/values.yaml`. The workflow can start after a dev apply or be run manually for recovery; it skips promotion if unrelated infrastructure changes are pending.

**Scope of assurance:** The system is designed for idempotent reconciliation but does not provide an atomic rollback across GitHub, Terraform, ECR, DynamoDB and Kubernetes. The source review does not establish that every failure edge case has been exercised in an end-to-end fault-injection test. The earlier descriptions below of issue-only state, `/retry`, `request/<issue>`, pre-approval builds, timed approval polling, a two-run front door and per-repository rulesets **are not current runbook instructions**.

**Implementation references:** [front-door workflow](../../.github/workflows/new-service-validate.yml), [request reservation](../../service-issue-form/scripts/create_service_request.py), [persistent table](https://github.com/team-delta-golden-path/linkly-platform/blob/main/terraform/bootstrap/modules/dynamodb/main.tf), [state machine](https://github.com/team-delta-golden-path/linkly-platform/blob/main/scripts/orchestration.py), [repository apply](https://github.com/team-delta-golden-path/linkly-platform/blob/main/.github/workflows/terraform-apply-repositories.yml), [repository module](https://github.com/team-delta-golden-path/linkly-platform/blob/main/terraform/modules/github-repo/main.tf), [dispatcher](https://github.com/team-delta-golden-path/linkly-platform/blob/main/terraform/bootstrap/modules/platform-dispatcher/lambda/handler.py), [dev deployment](https://github.com/team-delta-golden-path/linkly-platform/blob/main/.github/workflows/deploy-services.yml), [retry loop](https://github.com/team-delta-golden-path/linkly-platform/blob/main/scripts/deploy-ready-services.sh), [prod promotion](https://github.com/team-delta-golden-path/linkly-platform/blob/main/.github/workflows/promote-service-prod.yml).
## Context

We need to make sure a failed new-service request can carry on from where it stopped, so that a developer never ends up with a half-built or duplicate service.

> As a Linkly developer using the front door, I want a failed request to pick up where it stopped, so that I never end up with a half-built service or a duplicate.

The front door is a GitHub issue form with GitHub Actions (see 0006-front-door.md). It makes changes in GitHub, AWS and linkly-gitops, the separate repository that holds the Argo CD configuration. A run can therefore fail after some of those changes already exist.

A developer may give a source repository and commit on the form, or leave both empty:

- **Template path:** the service starts from the Linkly service template. This is the path run in the timed demonstration.
- **Repository path:** the developer's code is built and scanned before approval, then added to the new service repository.

On both paths the image that is deployed is built after approval, from the new service repository, and signed as described in ADR-0011. The service goes to dev first. Prod follows through a reviewed pull request after testing, and is outside the 30 minutes.

The organisation has been on GitHub Team since 3 December 2026.

The key considerations influencing this decision are:

| Driver | Source | Weight |
| --- | --- | --- |
| A failed request resumes without leaving a half-built or duplicate service | Linkly requirement (TEAMDELTA-5) | High |
| Every change is reviewed and on record | Stakeholder (Amara, head of security) | High |
| A new service is live within 30 minutes with nothing done by hand | Linkly requirement | High |
| Promotion to prod needs an approved pull request | Team agreement (30-minute time budget) | High |
| A service can be requested with or without existing code | Team agreement | High |
| Nothing fancy, and Linkly's team can maintain it | Stakeholder (Kemi, CTO) | High |
| Only a member of the owning team can request a service for it | Our recommendation | High |
| Only images built and signed after approval are deployed | Our recommendation (ADR-0011) | High |
| Few actions for the developer | Our recommendation | Medium |
| Low running cost | Our recommendation | Medium |

## Options considered

There are six questions: where request progress is stored (options 1 to 4), how entries reach linkly-gitops (options 5 to 7), how the pipeline handles waiting (options 8 to 10), how the service repository is created (options 11 and 12), which image is deployed (options 13 and 14) and whether a source repository is required (options 15 and 16).

### Option 1: Store progress on the GitHub issue, using labels and one status comment

- **Pros:** The developer sees progress where they made the request; nothing new to host; not affected by tearing down the AWS platform.
- **Cons:** People with enough access can edit it; offers no locking of its own.

### Option 2: Store progress in a state file in Git

- **Pros:** Full history of every change.
- **Cons:** Extra commits with possible write conflicts; a protected main branch means a separate branch or a bypass.

### Option 3: Store progress in a DynamoDB table

- **Pros:** Conditional writes can lock a request reliably.
- **Cons:** More Terraform and permissions to maintain; must be kept out of the teardown between work sessions; developers cannot see it without something extra.

### Option 4: Store progress in GitHub Actions artifacts or cache

- **Pros:** Built into GitHub Actions.
- **Cons:** Entries expire; hard for people to read.

### Option 5: The pipeline pushes both dev and prod entries straight to main

- **Pros:** No further pull requests after the request is approved.
- **Cons:** Prod gets no review; the person who requested a service could send it to prod.

### Option 6: The pipeline pushes the dev entry, and prod changes through a reviewed pull request

- **Pros:** Dev needs no second approval; a second person approves what reaches prod.
- **Cons:** Needs an exception to ADR-0003 for dev; one more pull request to open, approve and recover.

### Option 7: Reviewed pull requests for both dev and prod

- **Pros:** No change to the branch rules; every entry is reviewed.
- **Cons:** A second approval before dev puts the 30 minutes at risk.

### Option 8: One run stays open through approval and dev testing

- **Pros:** The whole request appears in one run.
- **Cons:** A job on a GitHub-hosted runner is stopped after 6 hours and a whole run after 35 days; dev testing has no fixed length; the built-in approval pause needs GitHub Enterprise for private repositories.

### Option 9: Each run waits up to 30 minutes for its approval, and a person starts the prod run after testing

- **Pros:** A prompt approval needs no restart; nothing waits during testing.
- **Cons:** Waiting uses Actions minutes; a late approval needs the run to be started again.

### Option 10: Runs end at every wait and start again when a pull request is merged

- **Pros:** Nothing runs while waiting.
- **Cons:** More triggers, including one passed from linkly-gitops.

### Option 11: The pipeline creates the service repository by calling the GitHub API

- **Pros:** One call to make and check; no Terraform state for repositories.
- **Cons:** The repository and its settings are not defined as code or shown in the plan.

### Option 12: Terraform creates the service repository

- **Pros:** The repository, team access and branch rules are code and appear in the plan the reviewer approves.
- **Cons:** Needs state that survives teardown; branch rules need a second apply; a half-finished apply may need an import.

### Option 13: Publish the image built before approval

- **Pros:** The deployed image is exactly the one scanned before approval.
- **Cons:** Needs a holding area; unreviewed builds could receive a signature; conflicts with ADR-0011.

### Option 14: Build again after approval, then scan and sign

- **Pros:** Follows ADR-0011; only approved code is signed; no holding area; the same on both paths.
- **Cons:** The repository path builds twice; the deployed image is not the one scanned before approval, so it is scanned again.

### Option 15: Require a source repository

- **Pros:** One path to build, test and recover.
- **Cons:** A developer without code cannot start a service.

### Option 16: Make the source repository optional and start from the template when empty

- **Pros:** A developer can get a working service before writing code; the timed demonstration does not depend on someone else's code.
- **Cons:** Two paths to test; the template must contain an application that runs.

### Comparison

Progress storage:

| Driver | Option 1: Issue | Option 2: Git file | Option 3: DynamoDB | Option 4: Artifacts or cache |
| --- | --- | --- | --- | --- |
| Safe resume | Yes, with checks on real systems | Yes, with checks on real systems | Yes, with checks on real systems | Partly, state can expire |
| Reviewed and on record | Yes, history sits with the request | Yes, in Git history | Partly, needs extra logging | No, expires |
| Simple to maintain | Yes | Partly, conflict handling | No, another AWS resource | Partly, hard to inspect |
| Cost (eu-west-2) | $0 extra per month | $0 extra per month | TBD | $0 within the included allowance |

Entries in linkly-gitops:

| Driver | Option 5: Push both | Option 6: Push dev, review prod | Option 7: Review both |
| --- | --- | --- | --- |
| Reviewed and on record | No | Partly, prod reviewed, dev recorded only | Yes |
| Within 30 minutes | Yes | Yes | Partly, a second approval |
| Prod needs an approved pull request | No | Yes | Yes |
| Cost (eu-west-2) | $0 extra per month | $0 extra per month | $0 extra per month |

Handling waits:

| Driver | Option 8: One open run | Option 9: Short waits and a manual prod run | Option 10: Restart on merges |
| --- | --- | --- | --- |
| Safe resume | No, the run can reach a time limit | Yes | Yes |
| Simple to maintain | Partly, long waiting logic | Yes, one workflow | Partly, more triggers |
| Few actions | Yes | Yes, one manual run for prod | Partly |
| Cost (eu-west-2) | TBD | Paid minutes beyond the allowance | $0 while waiting |

Creating the service repository:

| Driver | Option 11: GitHub API | Option 12: Terraform |
| --- | --- | --- |
| Safe resume | Yes, with a marker check | Yes, with a marker check and an import if state is missing |
| Reviewed and on record | Partly, settings are not in the plan | Yes, shown in the plan |
| Simple to maintain | Yes | Partly, state and two applies |
| Cost (eu-west-2) | $0 extra per month | TBD, state storage |

Image and source:

| Driver | Option 13: Publish held image | Option 14: Rebuild | Option 15: Repository required | Option 16: Repository optional |
| --- | --- | --- | --- | --- |
| Signed only after approval | No, built before it | Yes | Not affected | Not affected |
| With or without code | Not affected | Not affected | No | Yes |
| Simple to maintain | No, holding area | Yes, one build workflow | Yes | Partly, two paths |
| Cost (eu-west-2) | TBD, held image storage | TBD, extra build minutes | $0 extra per month | $0 extra per month |

## Decision

We have decided to:

1. **Show request progress on the GitHub issue, and decide what is already done by checking the real systems** (option 1).
2. **Push the dev entry straight to main in linkly-gitops, and change prod only through a reviewed pull request** (option 6).
3. **Wait up to 30 minutes for each approval, and have a person start a second run with Dev tested selected for prod** (option 9).
4. **Create the service repository, its team access and its branch rules with Terraform** (option 12).
5. **Build the deployed image after approval and sign it, following ADR-0011** (option 14).
6. **Make the source repository optional, starting from the service template when it is empty** (option 16).

Option 1 adds nothing to run and does not rely on a stored note being correct. Option 6 was chosen over option 5 because prod keeps a second person's approval, which costs nothing against the 30 minutes, and over option 7 because dev then needs only one approval. Option 9 needs no restart after a prompt approval and holds nothing open during testing. Option 12 puts the repository and its settings in the reviewed plan. Option 14 was chosen over publishing the earlier image so that nothing built from unapproved code is ever signed. Option 16 lets a developer start without code and gives the demonstration a predictable path.

Pushing the dev entry needs an exception to ADR-0003, which allows no bypass. It must be agreed by the team, including the head of security, before it is built. Option 14 relies on the signing workflow in ADR-0011, which must be confirmed with its author.

### One workflow, two runs

| Run | Started by | What it does | Steps | Ends when |
| --- | --- | --- | --- | --- |
| 1. Request to dev | A new request on the form | Checks, waits for approval, creates the service, waits for the signed image and deploys to dev | 1 to 27 | Dev is verified and the developer is told |
| 2. Dev to prod | A person runs the workflow with the issue number and selects Dev tested | Opens the prod pull request, waits for approval, merges and verifies prod | 28 to 37 | Prod is verified and the issue is closed |

Every service goes to dev and then to prod, so the first run leaves the issue open for the second.

### Waiting for approval

Each run checks its pull request about every 30 seconds for up to 30 minutes. Once the latest commit is approved, the pipeline merges it and carries on. If 30 minutes pass, the run ends and the pull request stays open. This is not a failure. After approval, the first run is resumed with /retry, and the second by running the workflow again with Dev tested selected. Neither opens a second pull request.

### Building and signing the image

| Stage | What happens |
| --- | --- |
| Before approval, repository path only | The developer's code is built and scanned with Trivy in a job with no secrets. The image is not pushed or signed |
| After approval, both paths | The code and settings are committed to main in the new service repository. That push starts the shared build workflow, which builds, scans, creates the software bill of materials (SBOM), pushes to ECR and signs the digest |
| The front door | Waits for that build and checks the signed digest before writing anything to linkly-gitops |

A critical finding from Trivy blocks deployment at either stage. We recommend accepting only repositories inside Linkly's GitHub organisation.

### The service template

The template must contain a small application that runs and answers a health check, a Dockerfile, a workflow that calls the shared build workflow, and the settings for HTTPS, health checks and the dashboard. These are being built. On the template path the developer later replaces the application through normal pull requests.

### Writing to linkly-gitops

The pipeline builds entries from the approved service configuration file and the signed image, not from the issue.

| Value in the entry | Where it comes from |
| --- | --- |
| Service name | Form, through the approved configuration file |
| Team | Form, through the approved configuration file |
| Environment | dev or prod |
| Image digest | The signed image in ECR. The prod entry uses the same digest as dev |

Following 0005-gitops.md, there is one entry per service and environment. The exact paths and field names are TBD, and 0005-gitops.md currently shows an image tag.

The dev entry is pushed straight to main. The bypass is limited as follows:

- A separate GitHub App, used only for this write, is on the bypass list for main in linkly-gitops and in no other repository
- Its key is available only to workflows running from main, using an environment secret with a branch restriction
- The write runs in its own job, and developer code never runs where the key is available
- It writes only the dev entry of the requested service
- Each commit message records the issue number
- Force pushes stay blocked
- Any change to a prod entry that did not come through an approved pull request raises an alert

These safeguards lower the risk but do not remove it, because a bypass covers the whole branch.

The prod entry changes only through a pull request opened by the main front door GitHub App, which has no bypass. Because the App is the author, the branch rules alone would let the requester approve it. A required check therefore fails unless someone other than the requester has approved it and its digest matches the one running in dev.

### Creating the service repository with Terraform

The plan on the request pull request shows the repository, its team access and its branch rules. They are applied in two stages, because branch rules would otherwise block the first commit.

- Service repositories are kept in Terraform state that the teardown between work sessions never destroys
- Repositories are set to be archived rather than deleted on destroy, and accidental destroys are blocked
- Once branch rules are on, a resume never runs the first stage in a way that switches them off
- The GitHub App key used by Terraform is available only to workflows running from main

### Standard resources

Every service gets a standard set of resources from a shared Terraform module, filled in from the form, including its ECR repository and the role its build uses. The pipeline does not work out resources from application code. Additional resources are requested through a separate reviewed pull request. The full list is TBD.

### Request identity

| Item | Marker |
| --- | --- |
| Request branch | request/{issue-number} |
| Service configuration file | Records the issue number and which path was chosen |
| Service repository | linkly-request:#{issue-number} in the description, set by Terraform when it creates the repository |
| AWS resources | A tag holding the issue number |
| First setup commit | The issue number, and the source commit on the repository path |
| Dev entry commit and prod pull request | The issue number |

### Authorisation and name reservation

The pipeline checks that the requester belongs to the GitHub team named on the form, and checks again on every later run. A service name is reserved by the open request pull request that holds its configuration file, and stays taken once that pull request is merged. Closing it without merging releases the name. Only one run at a time is allowed for each service name.

### Steps and completion checks

The Demo column marks the minimum for the demonstration on 22 December, which runs the template path to dev. Steps marked Later are follow-up work.

First run, request to dev:

| # | Step | Demo | Already done when | On re-run or resume |
| --- | --- | --- | --- | --- |
| 1 | Validate the form inputs | Yes | Always runs again | Source repository and commit are both given or both empty. A given commit must exist |
| 2 | Check the requester belongs to the team | Yes | Always runs again | Not a member is a permanent failure |
| 3 | Check the service name is free | Yes | No other request holds the name | A name held by this request is allowed |
| 4 | Create the request branch | Yes | The branch exists, or its pull request is merged | Reuse it |
| 5 | Commit the service configuration file | Yes | The file matches the validated inputs | Commit only if missing or different |
| 6 | Open the request pull request, reserving the name | Yes | A pull request with these inputs is open or merged | Never open a second one. Closed without merging means rejected |
| 7 | Terraform format and validation checks | Yes | Pass on the latest commit | Results for an older commit do not count |
| 8 | Checkov scan | Yes | Passes on the latest commit | A policy failure is permanent |
| 9 | Terraform plan for the AWS resources and service repository | Yes | A plan exists for the latest commit | Plan again if the commit changes |
| 10 | Repository path only: fetch the developer's code | Later | Step 11 has passed, or fetch again | Use the exact commit. Skipped on the template path |
| 11 | Repository path only: build and scan with no secrets | Later | A passing result is recorded for this commit | Run again. Nothing is pushed. Skipped on the template path |
| 12 | Publish check results on the pull request | Yes | One results comment matches the latest commit | Update it instead of adding more |
| 13 | Wait for approval, up to 30 minutes | Yes | The latest commit is approved, or the pull request is merged | Wait again. Never skip this step |
| 14 | Merge the approved pull request | Yes | The pull request is merged | Merge only if approved and checks pass |
| 15 | Terraform apply for the AWS resources | Yes | A fresh plan shows no changes | A resource missing from state needs an import |
| 16 | Verify the AWS resources | Yes | The required resources exist as configured | Do not rely only on the apply finishing |
| 17 | First Terraform apply for the repository: create it from the template and give team access | Yes | The repository is in state, carries this request's marker and has a commit on main | Import a marked repository missing from state. Never touch an unmarked one |
| 18 | Commit the service settings, plus the developer's code on the repository path, to main | Yes | Main holds the setup commit for this request | Commit only what is missing |
| 19 | Second Terraform apply: switch on ownership and branch rules | Yes | A fresh plan of the repository shows no changes | Apply again |
| 20 | Wait for the shared build to build, scan, create the SBOM, push and sign | Yes | The build for the setup commit has succeeded | Wait if running. Run it again if it failed for a temporary reason |
| 21 | Verify the signed image | Yes | The digest is in ECR with a passed scan, an SBOM and a signature | Never deploy without all three |
| 22 | Push the dev entry to main in linkly-gitops | Yes | The dev entry holds this digest | Push only if missing or different. Never force push or overwrite a newer image |
| 23 | Wait for the dev deployment | Yes | The Argo CD Application is Synced to the expected revision and Healthy | Wait and check only |
| 24 | Verify the application, HTTPS and dashboard in dev | Yes | The application is ready, the address returns 200 and the dashboard exists | Check again |
| 25 | Tell the developer the address and dashboard | Yes | The notice exists | Update the one status comment |
| 26 | Mark the request as deployed to dev | Yes | The issue has the label | Add it once |
| 27 | End the run, leaving the issue open for prod | Yes | The issue is open and marked as deployed to dev | A later run changes nothing |

Second run, dev to prod:

| # | Step | Demo | Already done when | On re-run or resume |
| --- | --- | --- | --- | --- |
| 28 | Check the inputs and who started the run | Later | Always runs again | The requester or a platform engineer, and Dev tested selected |
| 29 | Check steps 1 to 27 and skip what is done | Later | Every check passes | If anything is missing or differs, stop |
| 30 | Confirm dev is healthy and note its image digest | Later | Always runs again | An unhealthy dev stops the run |
| 31 | Record who selected Dev tested | Later | The record for this digest exists | Add it once |
| 32 | Open the prod pull request in linkly-gitops | Later | A pull request for this digest is open or merged | Never open a second one |
| 33 | Wait for approval from someone other than the requester, up to 30 minutes | Later | Approved on the latest commit, with the required check passing | If dev has changed, stop |
| 34 | Merge the prod pull request | Later | The pull request is merged | Merge only if approved and checks pass |
| 35 | Wait for the prod deployment | Later | The Argo CD Application is Synced to the expected revision and Healthy | Wait and check only |
| 36 | Verify the application, HTTPS and dashboard in prod | Later | The application is ready, the address returns 200 and the dashboard exists | Check again |
| 37 | Notify the developer, mark completed and close the issue | Later | The issue is labelled completed and closed | A later run changes nothing |

Later releases of an existing service are outside this decision.

### Re-run, retries and resume

Every run starts at step 1 and skips each step whose check passes. Nothing is created twice because names come from the request, each create is preceded by a check, and a concurrency group allows one run at a time for each service name. It does not cancel the run in progress and is set to queue waiting runs.

| Type of failure | Examples | Retries |
| --- | --- | --- |
| Temporary | Timeout, server error, rate limit | 3, after about 10, 30 and 90 seconds, checking again before each |
| Permanent | Invalid input, requester not in the team, missing permission, name held by someone else, Checkov failure, critical Trivy finding | None, stop at once |
| Waiting on the build | Shared build and signing | Keep checking for up to 15 minutes, then fail |
| Waiting on another system | Argo CD sync, HTTPS going live | Keep checking for up to 5 minutes, then fail |
| Waiting on a person | Pull request approval | Wait up to 30 minutes, then end without marking a failure |

On final failure a separate reporting job records the failed step, the reason and the next action on the issue. The requester or a platform engineer comments /retry to resume the first run. /retry never writes to prod. We chose a new run over GitHub's re-run button because a re-run uses the same commit as the original run. The numbers here are starting values to be reviewed once real runs are measured.

### Failures and how we handle them

| Failure | How it is handled |
| --- | --- |
| Invalid form input, or only one of repository and commit given | Stop before anything is created |
| Requester not in the team, or name already held | Stop at once with the reason |
| Checkov failure | Stop. The cause is fixed and the checks run again |
| The developer's code does not build, or has a critical issue, before approval | Block before approval. A new source commit is needed |
| No approval within 30 minutes | End the run and leave the pull request open |
| The request pull request is closed without merging | Nothing is provisioned and the name is released |
| Terraform stops part way | Apply again. Import a resource missing from state. A platform engineer unlocks only when no run is active |
| The run dies after creating the service repository | The state and marker identify it. See the worked case below |
| The setup commit stops part way | Commit only what is missing |
| The build or signing fails after approval | Nothing is deployed. Temporary faults are retried. A critical finding needs a code fix |
| A push to linkly-gitops is rejected because main moved | Fetch, apply the change again and retry without force |
| The bypass or a key is not working | Permanent failure. A platform engineer fixes access |
| The run dies after pushing the dev entry | The next run finds it, so no second commit is made |
| Dev or prod is unhealthy, or HTTPS does not come up | Fail after the waiting limit and report whether the fault is in the application or the platform |
| Dev changes after the prod pull request is opened | The required check fails and nothing is merged |
| The run dies after opening the prod pull request | The next run finds the same pull request |
| A bad release reaches prod | A reviewed pull request restores the previous prod entry |
| The platform is torn down or unreachable | Report the failure and start the run again once the platform is running |

### Worked case: the automation dies right after creating the repository

The repository exists, but the run ended before recording it. On /retry, steps 1 to 16 are checked and skipped where done. At step 17 the pipeline looks in Terraform state and in GitHub:

| What it finds | What it does |
| --- | --- |
| No repository | Applies, creating it with the marker |
| In state, with this request's marker and a commit on main | Keeps it, corrects the status comment and continues |
| Not in state, but carrying this request's marker | Imports it, plans again and continues. A locked state needs a platform engineer first |
| This request's marker but still empty | Waits, then fails with a message if it stays empty |
| No marker, or another request's marker | Stops, changes nothing and asks a platform engineer |

The result is one repository and no duplicate.

### Minimum for the demonstration

The demonstration needs steps 1 to 9 and 12 to 27 on the template path, including the completion checks, /retry and the worked case above. For the demonstration, an import may be done by a platform engineer following a written note. The repository path, the prod run, automated import, the wider failure tests, the prod alert and clean-up are follow-up tickets.

## Consequences

- **Benefits:** This decision enables us to resume a failed request safely, start a service with or without code, reach dev with one approval, deploy only signed images and keep a second person on prod.
- **Trade-offs:** By choosing this approach, we accept that the dev entry is written without its own review, that waiting uses Actions minutes, that the repository path builds twice and that there are two paths to test.
- **Risks:** The primary risks associated with this decision are misuse of the bypass, a template that does not run, a signing workflow that does not fit this flow, wrong completion checks and Terraform failures that need a person.
- **Mitigations:** These risks will be mitigated as shown below.

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| A fault or stolen key uses the bypass to change prod | Low | High | Separate App, key limited to runs from main, alert on prod changes without an approved pull request |
| The requester approves their own prod pull request | Medium | High | Required check that fails without another person's approval |
| The template application or shared build is not ready for the demonstration | Medium | High | Agree owners now and test the template path early |
| The setup commit does not start the build or signing as expected | Medium | High | Confirm with the author of ADR-0011 and test before relying on it |
| The build takes too long for the 30 minutes | Medium | Medium | Small base image and build cache, then measure |
| A completion check says done when it is not | Medium | High | Check the real system, and test by stopping the run after each step |
| A destroy or teardown removes a service repository | Low | High | Separate state, archive on destroy and destroys blocked |
| Terraform is interrupted and needs an unlock or import | Medium | Medium | Written note for a platform engineer, automated later |
| A request is never resumed or never sent to prod | Medium | Medium | The issue stays open and shows its state. Clean-up is TBD |

Amara's position is that "Fast is fine. Fast and unreviewed is not" (ADR-0003). Prod and the request are both reviewed. The dev entry is not reviewed on its own, which is why the exception needs her agreement.

### Open questions

| Question | Status |
| --- | --- |
| Does the team, including the head of security, agree the bypass for the dev entry? | TBD |
| Does the author of ADR-0011 confirm that the setup commit builds and signs, with the front door waiting? | TBD |
| Who builds the template application, Dockerfile and shared build workflow? | TBD |
| How is the build from the initial template commit stopped from running as well? | TBD |
| Does time spent waiting for approval count towards the 30 minutes? | TBD |
| What are the exact paths and fields of the linkly-gitops entries, JSON or Helm values? | TBD |
| What is in the standard set of resources, and does each service have its own Terraform state file? | TBD |
| Where is the repository Terraform state kept, and who owns that module? | TBD |
| How is the developer's code combined with the template, and what must their repository contain? | TBD |
| Will organisation-wide branch rules block the first commit to a new service repository? | TBD |
| Where do service configuration files live, and how do form team names map to GitHub teams? | TBD |
| How are later releases deployed, and how are abandoned requests cleaned up? | TBD |

## Cost implications

The expected cost implications of this decision are small. Final usage is TBD until measured.

| Item | Cost |
| --- | --- |
| Request progress on the GitHub issue | $0 |
| GitHub Actions | $0 within the included allowance, then $0.006 per Linux minute (list price recorded in the front door ADR) |
| Waiting for approval | At most 30 minutes per wait, which is $0.18 beyond the allowance |
| GitHub Team | Already in place, $4 per user per month (recorded in ADR-0003) |
| Image storage in ECR (eu-west-2) | $0.10 per GB-month (price recorded in ADR-0001). Image sizes are TBD |

## References

- TEAMDELTA-5: Front door failure handling
- TEAMDELTA-13: Build the new-service issue form
- TEAMDELTA-14: Image signing
- 0006-front-door.md: Use a GitHub issue form and GitHub Actions as the front door
- 0005-gitops.md: Generate Argo CD Applications with ApplicationSets from one file per service
- ADR-0001: Keep EKS Auto Mode, and run the platform only during work sessions
- ADR-0003: Use trunk-based development with a protected main branch
- ADR-0011 (proposed): Sign container images with cosign keyless and verify with Kyverno
- 30-minute time budget: docs/30-minute-time-budget.md
- [GitHub: About rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets)
- [GitHub: Actions limits](https://docs.github.com/en/actions/reference/limits)
- [GitHub: Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)
- [GitHub: Control the concurrency of workflows and jobs](https://docs.github.com/en/actions/concepts/workflows-and-actions/concurrency)
- [GitHub: Re-run workflows and jobs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)
- [Terraform GitHub provider: github_repository](https://github.com/terraform-providers/terraform-provider-github/blob/master/website/docs/r/repository.html.markdown)
- [Terraform: State locking](https://developer.hashicorp.com/terraform/language/v1.16.x/state/locking)
- [Amazon ECR pricing](https://aws.amazon.com/ecr/pricing/)
- [Amazon DynamoDB on-demand pricing](https://aws.amazon.com/dynamodb/pricing/on-demand)
