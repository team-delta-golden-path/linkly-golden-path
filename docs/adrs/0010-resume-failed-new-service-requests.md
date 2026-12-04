# ADR-0010: Resume failed new-service requests from where they stopped

- **Status:** Proposed
- **Date:** 2026-12-04
- **Author(s):** Humdaan Rafique
- **Ticket:** TEAMDELTA-5

## Context

We need to make sure a failed new-service request can carry on from where it stopped, so that a developer never ends up with a half-built or duplicate service.

> As a Linkly developer using the front door, I want a failed request to pick up where it stopped, so that I never end up with a half-built service or a duplicate.

The front door is a GitHub issue form with GitHub Actions (see 0006-front-door.md). It makes changes in GitHub, AWS and linkly-gitops, the separate repository that holds the Argo CD configuration. A run can therefore fail after some of those changes already exist.

The developer must give a source repository and commit on the form. That exact version of their code is built and scanned before approval, then deployed to dev from a new service repository created from the Linkly service template. The service is tested in dev before it is promoted to prod.

To deploy to dev with nothing done by hand, the pipeline needs to write to main in linkly-gitops, using the details the developer gave on the form. The branch rules in ADR-0003 currently require an approving review for every change to main and allow nobody to bypass them.

The key considerations influencing this decision are:

| Driver | Source | Weight |
| --- | --- | --- |
| A failed request resumes without leaving a half-built or duplicate service | Linkly requirement (TEAMDELTA-5) | High |
| Every change is reviewed and on record | Stakeholder (Amara, head of security) | High |
| A new service is live within 30 minutes with nothing done by hand | Linkly requirement | High |
| Nothing fancy, and Linkly's team can maintain it | Stakeholder (Kemi, CTO) | High |
| Only a member of the owning team can request a service for it | Our recommendation | High |
| The developer's code is checked before anyone approves it | Our recommendation | High |
| A service is seen working in dev before prod is approved | Our recommendation | High |
| One simple path for every request | Our recommendation | Medium |
| Low running cost | Our recommendation | Medium |

## Options considered

There are three questions: where request progress is stored (options 1 to 4), how the dev entry reaches linkly-gitops (options 5 to 7) and how the pipeline handles waiting (options 8 to 10).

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

### Option 5: The pipeline pushes the dev entry straight to main in linkly-gitops

- **Pros:** One approval takes a new service to dev; no second pull request to open, review or recover.
- **Cons:** Needs an exception to ADR-0003; nobody reviews the dev entry itself; a bypass normally covers the whole branch, including prod entries.

### Option 6: A second pull request, approved at the same time as the request pull request

- **Pros:** No change to the branch rules; a person sees the dev entry before it is applied.
- **Cons:** Two pull requests to review and keep in step.

### Option 7: A second pull request, opened after the infrastructure is built

- **Pros:** No change to the branch rules; simple to follow.
- **Cons:** The request pauses for a second approval before dev.

### Option 8: One pipeline run that stays open while it waits

- **Pros:** The whole request appears in one run.
- **Cons:** A job on a GitHub-hosted runner is stopped after 6 hours and a whole run after 35 days; testing in dev has no fixed length; the built-in approval pause needs GitHub Enterprise for private repositories.

### Option 9: One pipeline that ends when it has to wait and is started again by an event

- **Pros:** Nothing runs while waiting; no limit on how long testing takes; the same checks serve both restarting and retrying.
- **Cons:** A request shows as several runs; an event from linkly-gitops has to be passed to the platform repository.

### Option 10: Separate pipelines for the request, dev deployment and prod

- **Pros:** Each pipeline is small.
- **Cons:** Retry and reporting rules are repeated; harder to see a request from start to finish.

### Comparison

Progress storage:

| Driver | Option 1: Issue | Option 2: Git file | Option 3: DynamoDB | Option 4: Artifacts or cache |
| --- | --- | --- | --- | --- |
| Safe resume | Yes, with checks on real systems | Yes, with checks on real systems | Yes, with checks on real systems | Partly, state can expire |
| Reviewed and on record | Yes, history sits with the request | Yes, in Git history | Partly, needs extra logging | No, expires |
| Nothing done by hand | Yes | Partly, conflicts may need a person | Yes | Partly, lost state may need a person |
| Simple to maintain | Yes | Partly, conflict handling | No, another AWS resource | Partly, hard to inspect |
| Cost (eu-west-2) | $0 extra per month | $0 extra per month | TBD | $0 within the included allowance |

Writing the dev entry:

| Driver | Option 5: Direct push | Option 6: Two pull requests together | Option 7: Later pull request |
| --- | --- | --- | --- |
| Safe resume | Yes, one commit to check | Partly, two pull requests to check | Partly, a second wait to resume |
| Reviewed and on record | Partly, recorded but the entry is not reviewed | Yes | Yes |
| Within 30 minutes | Yes, one approval | Yes, one wait for approval | Partly, two waits for approval |
| Simple to maintain | Partly, needs bypass safeguards | Partly, two pull requests | Partly, a second pause |
| Cost (eu-west-2) | $0 extra per month | $0 extra per month | $0 extra per month |

Handling waits:

| Driver | Option 8: One open run | Option 9: Restarted by events | Option 10: Separate pipelines |
| --- | --- | --- | --- |
| Safe resume | No, the run can reach a time limit | Yes | Partly, rules repeated |
| Simple to maintain | Partly, waiting logic | Yes, one pipeline and one set of rules | Partly, several to keep in step |
| Dev seen working before prod | Partly, only within the time limits | Yes | Yes |
| Cost (eu-west-2) | TBD, paid minutes or GitHub Enterprise | $0 while waiting | $0 while waiting |

## Decision

We have decided to:

1. **Show request progress on the GitHub issue, and decide what is already done by checking the real systems** (option 1).
2. **Have the pipeline push the dev entry straight to main in linkly-gitops once the request pull request is approved and merged** (option 5).
3. **Run one pipeline that ends when it has to wait and is started again by an event** (option 9).

Option 1 adds nothing to run and does not rely on a stored note being correct. A Git file adds conflict handling, DynamoDB adds a resource to protect from teardown, and artifacts expire. Option 5 was chosen over a second pull request because one approval then takes a service to dev. Option 9 was chosen because approval and testing can take any length of time, and one pipeline keeps one set of rules for retrying and resuming.

Option 5 is an exception to ADR-0003. It must be agreed by the team, including the head of security, before it is built. If it is not agreed, we will use option 6.

### One pipeline, three events

The pipeline lives in the platform repository. Every run starts by checking what is already done.

| Event | What the pipeline does | Steps | Then |
| --- | --- | --- | --- |
| 1. A request is submitted | Validates, plans, builds, scans and opens the request pull request | 1 to 15 | Ends and waits for approval |
| 2. The request pull request is merged | Creates the infrastructure and service repository, publishes the image, writes the dev entry and verifies dev | 17 to 28 | Ends. The service is tested in dev |
| 3. The prod promotion pull request is merged | Verifies prod and reports the result | 31 to 34 | Ends |

The third event happens in linkly-gitops. A very small workflow there starts the pipeline in the platform repository. It uses a GitHub App token that can only start and manage workflow runs in the platform repository. The pipeline does not trust what it is sent: it reads the promotion pull request itself and confirms that it was approved and merged.

### Writing to linkly-gitops

The pipeline builds the dev entry from the service configuration file that was approved and merged, not from the issue, which can be edited afterwards.

| Value in the dev entry | Where it comes from |
| --- | --- |
| Service name | Form, through the approved configuration file |
| Team | Form, through the approved configuration file |
| Environment | Set to dev by the pipeline |
| Image tag | The published image: request-{issue-number}-{short-commit} |

Following 0005-gitops.md, the entry is the file gitops/services/{service}/dev.json. Its exact path in linkly-gitops is TBD. The source repository and commit are used to build the image and are not copied into the entry. The environments chosen on the form show whether a prod promotion is expected.

The pipeline pushes only after the image has been published. It first reads the entry on main, pushes only if it is missing or different, and then reads it back.

The bypass is limited as follows:

- A separate GitHub App, used only for this write, is on the bypass list for main in linkly-gitops and in no other repository
- The write runs in its own job, and developer code never runs where the App's key is available
- The pipeline only writes the dev entry of the requested service
- Each commit message records the issue number
- Force pushes stay blocked
- Prod is only changed through a reviewed pull request, and any direct change to a prod entry raises an alert

These safeguards lower the risk but do not remove it, because the bypass itself is not limited to dev files.

### Standard resources

Every service gets a standard set of resources from a shared Terraform module, filled in from the form. The pipeline does not work out resources from application code. Additional resources are requested through a separate reviewed pull request. The standard list is TBD.

### Request identity

The issue number identifies the request. It is attached to what the pipeline creates, so a later run can tell its own work from someone else's.

| Item | Marker |
| --- | --- |
| Request branch | request/{issue-number} |
| Service configuration file | Records the issue number |
| Service repository | linkly-request:#{issue-number} in the description, set in the same call that creates the repository |
| AWS resources | A tag holding the issue number |
| Container image | Tag request-{issue-number}-{short-commit} |
| Dev entry commit | The issue number in the commit message |

The request pull request adds one configuration file for the service in the platform repository, recording the service name, team, environments, source repository, commit and issue number.

### Authorisation and name reservation

The pipeline checks that the requester belongs to the GitHub team named on the form, and checks again on every re-run. A service name is reserved by the open request pull request that holds its configuration file, and stays taken once that pull request is merged. Closing it without merging releases the name. Only one run at a time is allowed for each service name.

### Steps and completion checks

Request and dev:

| # | Step | Already done when | On re-run or resume |
| --- | --- | --- | --- |
| 1 | Validate the form inputs | Always runs again, as it changes nothing | Source repository and commit are required, and the commit must exist |
| 2 | Check the requester belongs to the team | Always runs again | Not a member is a permanent failure |
| 3 | Check the service name is free | No other request holds the name | A name held by this request is allowed |
| 4 | Create the request branch | The branch for this request exists | Reuse it |
| 5 | Commit the service configuration file | The committed file matches the validated inputs | Commit only if missing or different |
| 6 | Open the request pull request, reserving the name | A pull request with the current inputs is open or merged | Never open a second one. Closed without merging means rejected |
| 7 | Terraform format and validation checks | Pass on the latest commit | Results for an older commit do not count |
| 8 | Checkov scan | Passes on the latest commit | A policy failure is permanent |
| 9 | Terraform plan | A plan exists for the latest commit | Plan again if the commit changes |
| 10 | Fetch the developer's code | Nothing to check, fetch again if needed | Use the exact commit |
| 11 | Build the image with no secrets | The holding area has the image for this request and commit | If missing, run steps 10 to 14 again |
| 12 | Trivy scan | The held image passed | A critical finding is permanent |
| 13 | Create the software bill of materials (SBOM) | An SBOM exists for the scanned image | Tie it to the image digest |
| 14 | Keep the passed image in the holding area | The exact scanned image is there | Only passed images are stored |
| 15 | Publish check results on the pull request | One results comment matches the latest commit | Update it instead of adding more |
| 16 | Approval and merge (a person) | The pull request is merged | Waiting is not a failure. The merge starts step 17. The pipeline never skips this step |
| 17 | Terraform apply | A fresh plan of the merged commit shows no changes | A resource missing from state needs an import |
| 18 | Verify the AWS resources | The required resources exist as configured | Do not rely only on the apply finishing |
| 19 | Create the service repository from the template | The repository exists, carries this request's marker and has a commit on main | A repository without the marker is never touched |
| 20 | Add the developer's code | Main holds a commit that records the approved source commit | How their code combines with the template is TBD |
| 21 | Apply service-specific configuration | Required files hold the expected values | Fix only what is missing or wrong |
| 22 | Configure ownership, access and branch rules | Team access and rules match the intended settings | Check each setting, as this step can stop part way |
| 23 | Scan, publish to the service's ECR repository and sign | The expected image digest is there with its SBOM and signature | Trivy runs again, then the approved image is copied across. Sign last |
| 24 | Push the dev entry to main in linkly-gitops | The dev entry on main has the expected values | Push only if missing or different. Never force push or overwrite a newer image tag |
| 25 | Wait for the dev deployment | The Argo CD Application is Synced to the expected revision and Healthy | Wait and check only |
| 26 | Verify the application, HTTPS and dashboard | The application is ready, the address returns 200 and the dashboard exists | Check again |
| 27 | Notify the developer on the issue | The completion notice exists | Update the one status comment |
| 28 | Mark the request completed and close the issue | The issue is labelled completed and closed | A later run changes nothing |

The service repository is created only after approval. The approved commit is added during this initial setup, before branch rules are applied. All later changes need a pull request.

Testing and promotion to prod:

| # | Step | Already done when | On re-run or resume |
| --- | --- | --- | --- |
| 29 | Test in dev, open the promotion pull request and check its image matches the dev entry | The check passes on the latest commit | A different image blocks the merge |
| 30 | Approval and merge (a person) | The promotion pull request is merged | Waiting is not a failure |
| 31 | Start the pipeline from linkly-gitops and confirm the merge | A run exists for the merge commit and the approval is confirmed | Starting it again is safe |
| 32 | Wait for the prod deployment | The Argo CD Application is Synced to the expected revision and Healthy | Wait and check only |
| 33 | Verify the application, HTTPS and dashboard in prod | The application is ready, the address returns 200 and the dashboard exists | Check again |
| 34 | Report on the promotion pull request | One result comment exists | Update it instead of adding more |

The check in step 29 runs before the merge, because Argo CD deploys as soon as the prod entry changes. Nothing is rebuilt for prod. Who or what opens the promotion pull request is TBD.

### Building the developer's code safely

Unapproved code is built with no secrets: no AWS credentials and no GitHub token that can write. Fetching the source and uploading the passed image happen in separate jobs. We recommend accepting only repositories inside Linkly's GitHub organisation.

### Re-run, retries and resume

A re-run of a request starts at step 1, and a re-run for prod starts at step 31. Both skip every step whose check passes. Nothing is created twice because names come from the request, each create is preceded by a check, and a concurrency group allows one run at a time for each service name. It does not cancel the run in progress and is set to queue waiting runs.

| Type of failure | Examples | Retries |
| --- | --- | --- |
| Temporary | Timeout, server error, rate limit | 3, after about 10, 30 and 90 seconds, checking again before each |
| Permanent | Invalid input, requester not in the team, missing permission, name held by someone else, Checkov failure, critical Trivy finding | None, stop at once |
| Waiting on another system | Argo CD sync, HTTPS going live | Keep checking for up to 5 minutes, then fail |

On final failure a separate reporting job records the failed step, the reason and the next action. The requester or a platform engineer then comments /retry, on the issue for a request, or on the promotion pull request for prod. The new run checks every step and continues from the first one that is not done. It cannot pass an approval step unless the pull request is merged. The retry numbers are starting values to be reviewed once real runs are measured.

We chose /retry over GitHub's re-run button because a re-run uses the same commit as the original run, so a fix to the pipeline would not be picked up.

### Failures and how we handle them

| Failure | How it is handled |
| --- | --- |
| Invalid form input or a commit that does not exist | Stop before anything is created. The developer corrects it and comments /retry |
| Requester not in the team, or name already held | Stop at once with the reason |
| Checkov failure | Stop. The cause is fixed and the checks run again |
| The developer's code does not build, or Trivy finds a critical issue | Block before approval. A new source commit is needed |
| The held image is lost | Build the same commit again and scan it again |
| The request pull request is closed without merging | Nothing is provisioned and the name is released |
| The source commit changes before approval | Checks run again and any earlier approval is dismissed |
| A new source commit or a wider Terraform plan is needed after approval | A new pull request or approval is required |
| Terraform stops part way | Apply again. Import a resource missing from state. A platform engineer unlocks only when no run is active |
| The run dies after creating the service repository | The marker identifies it. See the worked case below |
| Adding code or settings stops part way | Check each item and complete only what is missing |
| The scan before publishing finds a new critical issue | Nothing is published or deployed. A new source commit and approval are needed |
| The push to linkly-gitops is rejected because main moved | Fetch, apply the change again and retry without force |
| The push is refused because the bypass or key is not working | Permanent failure. A platform engineer fixes access, then /retry |
| The run dies after pushing the dev entry | Step 24 finds the entry, so no second commit is made |
| A newer image tag is already in the dev entry | Leave it, stop and ask a platform engineer |
| The application is unhealthy or HTTPS does not come up | Fail after the waiting limit and report whether the fault is in the application or the platform |
| The platform is torn down or unreachable | Report the failure. Comment /retry once the platform is running |
| The promotion pull request names a different image | The check blocks the merge |
| The signal from linkly-gitops does not reach the pipeline | Comment /retry on the promotion pull request to send it again |
| Prod is unhealthy after promotion | Report it. A reviewed pull request restores the previous prod entry |

### Worked case: the automation dies right after creating the repository

The repository exists, but the run ended before recording it. On /retry, steps 1 to 18 are checked and skipped where done. At step 19 the pipeline looks for the repository:

| What it finds | What it does |
| --- | --- |
| No repository | Creates it, with the marker |
| This request's marker and a commit on main | Keeps it, corrects the status comment and continues |
| This request's marker but still empty | Waits, then fails with a message if it stays empty |
| No marker, or another request's marker | Stops, changes nothing and asks a platform engineer |

The result is one repository and no duplicate. The marker is set in the creating call, so there is no gap in which the repository exists unmarked.

### Problems found while designing

Nothing has been built or tested yet. These problems were found during design.

| Problem | How the design deals with it |
| --- | --- |
| Writing to linkly-gitops needs a second person's approval | A limited bypass, still to be agreed, with option 6 as the fallback |
| A run left waiting can reach a time limit | The pipeline ends and is started again by an event |
| A merge in linkly-gitops does not by itself start the platform pipeline | A very small workflow in linkly-gitops starts it |
| Checking the prod image after the merge is too late | The check is required before the merge |
| A newer waiting run can replace an older one | The concurrency group is set to queue |
| A repository can be created without the run recording it | The marker is set in the creating call |
| Unapproved code could reach secrets while being built | It is built in a job with none |

## Consequences

- **Benefits:** This decision enables us to resume a failed request safely, take a new service to dev with one approval, and promote the same image to prod after testing.
- **Trade-offs:** By choosing this approach, we accept that dev entries are written without their own review, that every step needs a completion check, that a person has to type /retry, and that a developer must have code in a repository before requesting a service.
- **Risks:** The primary risks associated with this decision are misuse of the branch rule bypass, wrong completion checks, unsafe handling of unapproved code, Terraform failures that need a person and abandoned requests.
- **Mitigations:** These risks will be mitigated as shown below.

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| A fault or stolen key uses the bypass to change prod without review | Low | High | Separate App for one repository, key kept away from developer code, alert on direct prod changes |
| A wrong dev entry is pushed without review | Medium | Low | Build it only from the approved configuration file and verify the deployment |
| The token that starts the pipeline from linkly-gitops is misused | Low | Medium | Limit it to the platform repository, and confirm every promotion against the pull request |
| A completion check says done when it is not | Medium | High | Check the real system, and test by stopping the run after each step |
| Unapproved code reaches secrets | Low | High | Build in a job with no secrets, and keep upload separate |
| The status comment or marker is edited | Low | Medium | Real systems decide what is done. A missing marker stops the run |
| Terraform is interrupted and needs an unlock or import | Medium | Medium | Written runbook for a platform engineer |
| A request is never resumed and stays part built | Medium | Medium | Failure is shown on the issue. Clean-up is TBD |
| The developer's code does not fit the shared pipeline | Medium | Medium | State what a repository must contain |

Amara's position is that "Fast is fine. Fast and unreviewed is not" (ADR-0003). The direct dev write sits uneasily with this. The service, team and source commit are reviewed, but the commit to linkly-gitops is not. Prod keeps its own review. This is why the bypass needs her agreement.

### Open questions

| Question | Status |
| --- | --- |
| Does the team, including the head of security, agree the bypass on linkly-gitops? | TBD |
| Does time spent waiting for approval count towards the 30 minutes? | TBD |
| What are the exact paths and ApplicationSet settings for dev and prod in linkly-gitops? | TBD |
| Is the entry a JSON file, as in the GitOps ADR, or Helm values, as in the repository description? | TBD |
| Who or what opens the promotion pull request? | TBD |
| What is in the standard set of resources, and does each service have its own Terraform state file? | TBD |
| How is the developer's code combined with the template, and what must their repository contain? | TBD |
| Will organisation-wide branch rules block adding the first commit to a new service repository? | TBD |
| Where do service configuration files live, and how do form team names map to GitHub teams? | TBD |
| How is the service repository's own pipeline stopped from building the first commit a second time? | TBD |
| How are abandoned requests cleaned up, and how long are held images kept? | TBD |

## Cost implications

The expected cost implications of this decision are small. Final usage is TBD until measured.

| Item | Cost |
| --- | --- |
| Request progress on the GitHub issue | $0 |
| GitHub Actions | $0 within the included allowance, then $0.006 per Linux minute (list price recorded in the front door ADR). Nothing runs while waiting |
| Holding area in ECR (eu-west-2) | $0.10 per GB-month (price recorded in ADR-0001). Image sizes are TBD |

## References

- TEAMDELTA-5: Front door failure handling
- TEAMDELTA-13: Build the new-service issue form
- 0006-front-door.md: Use a GitHub issue form and GitHub Actions as the front door
- 0005-gitops.md: Generate Argo CD Applications with ApplicationSets from one file per service
- ADR-0001: Keep EKS Auto Mode, and run the platform only during work sessions
- ADR-0003: Use trunk-based development with a protected main branch
- 30-minute time budget: docs/30-minute-time-budget.md
- [GitHub: About rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets)
- [GitHub: Actions limits](https://docs.github.com/en/actions/reference/limits)
- [GitHub: Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)
- [GitHub: REST API for workflows, including starting a run](https://docs.github.com/en/rest/actions/workflows)
- [GitHub: Control the concurrency of workflows and jobs](https://docs.github.com/en/actions/concepts/workflows-and-actions/concurrency)
- [GitHub: Re-run workflows and jobs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)
- [GitHub: REST API for repositories, including creation from a template](https://docs.github.com/en/rest/repos/repos)
- [GitHub: About the GITHUB_TOKEN](https://docs.github.com/en/actions/automating-your-workflow-with-github-actions/authenticating-with-the-github_token)
- [Terraform: State locking](https://developer.hashicorp.com/terraform/language/v1.16.x/state/locking)
- [Amazon ECR: Preventing image tags from being overwritten](https://docs.aws.amazon.com/AmazonECR/latest/userguide/image-tag-mutability.html)
- [Amazon ECR pricing](https://aws.amazon.com/ecr/pricing/)
- [Amazon DynamoDB on-demand pricing](https://aws.amazon.com/dynamodb/pricing/on-demand)
