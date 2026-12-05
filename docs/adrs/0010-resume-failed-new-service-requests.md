# ADR-0010: Resume failed new-service requests from where they stopped

- **Status:** Proposed
- **Date:** 2026-12-05
- **Author(s):** Humdaan Rafique
- **Ticket:** TEAMDELTA-5

## Context

We need to make sure a failed new-service request can carry on from where it stopped, so that a developer never ends up with a half-built or duplicate service.

> As a Linkly developer using the front door, I want a failed request to pick up where it stopped, so that I never end up with a half-built service or a duplicate.

The front door is a GitHub issue form with GitHub Actions (see 0006-front-door.md). It makes changes in GitHub, AWS and linkly-gitops, the separate repository that holds the Argo CD configuration. A run can therefore fail after some of those changes already exist.

The developer must give a source repository and commit on the form. That exact version of their code is built and scanned before approval, then deployed to dev from a new service repository created from the Linkly service template. The developer tests it in dev, and the same image is then deployed to prod.

To deploy with nothing done by hand, the pipeline needs to write the dev and prod entries to main in linkly-gitops, using the details the developer gave on the form. The branch rules in ADR-0003 currently require an approving review for every change to main and allow nobody to bypass them.

The key considerations influencing this decision are:

| Driver | Source | Weight |
| --- | --- | --- |
| A failed request resumes without leaving a half-built or duplicate service | Linkly requirement (TEAMDELTA-5) | High |
| Every change is reviewed and on record | Stakeholder (Amara, head of security) | High |
| A new service is live within 30 minutes with nothing done by hand | Linkly requirement | High |
| Nothing fancy, and Linkly's team can maintain it | Stakeholder (Kemi, CTO) | High |
| Only a member of the owning team can request a service for it | Our recommendation | High |
| The developer's code is checked before anyone approves it | Our recommendation | High |
| A service is tested in dev before it goes to prod | Our recommendation | High |
| One simple path for every request, with few actions for the developer | Our recommendation | Medium |
| Low running cost | Our recommendation | Medium |

## Options considered

There are four questions: where request progress is stored (options 1 to 4), how the dev and prod entries reach linkly-gitops (options 5 to 7), how the pipeline handles waiting (options 8 to 10) and how the service repository is created (options 11 and 12).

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

### Option 5: The pipeline pushes both the dev and prod entries straight to main

- **Pros:** No further pull requests after the request is approved; dev and prod are written the same way, with the same checks.
- **Cons:** Needs an exception to ADR-0003; prod gets no second review; the person who requested a service can send it to prod; the bypass covers the whole branch.

### Option 6: The pipeline pushes the dev entry, and prod changes through a reviewed pull request

- **Pros:** A second person approves what reaches prod.
- **Cons:** Still needs the bypass for dev; one more pull request to open, approve and recover.

### Option 7: Reviewed pull requests for both dev and prod

- **Pros:** No change to the branch rules; every entry is reviewed.
- **Cons:** Two more pull requests; waiting for approval puts the 30 minutes at risk.

### Option 8: One run stays open through approval and dev testing

- **Pros:** The whole request appears in one run.
- **Cons:** A job on a GitHub-hosted runner is stopped after 6 hours and a whole run after 35 days; dev testing has no fixed length; the built-in approval pause needs GitHub Enterprise for private repositories.

### Option 9: The first run waits up to 30 minutes for approval and ends at dev, and a person starts a second run for prod

- **Pros:** A request approved promptly reaches dev in one run; nothing waits during testing; starting the second run records that someone says dev was tested.
- **Cons:** Waiting uses Actions minutes; an approval after 30 minutes needs the run to be started again.

### Option 10: Runs end at every wait and start again when a pull request is merged

- **Pros:** Nothing runs while waiting.
- **Cons:** More triggers, including one passed from linkly-gitops; a request shows as more runs.

### Option 11: The pipeline creates the service repository by calling the GitHub API

- **Pros:** One call to make and check; no Terraform state to keep for repositories.
- **Cons:** The repository and its settings are not defined as code or shown in the plan.

### Option 12: Terraform creates the service repository

- **Pros:** The repository, team access and branch rules are code and appear in the plan the reviewer approves.
- **Cons:** Needs state that survives teardown; branch rules need a second apply; a half-finished apply may need an import.

### Comparison

Progress storage:

| Driver | Option 1: Issue | Option 2: Git file | Option 3: DynamoDB | Option 4: Artifacts or cache |
| --- | --- | --- | --- | --- |
| Safe resume | Yes, with checks on real systems | Yes, with checks on real systems | Yes, with checks on real systems | Partly, state can expire |
| Reviewed and on record | Yes, history sits with the request | Yes, in Git history | Partly, needs extra logging | No, expires |
| Nothing done by hand | Yes | Partly, conflicts may need a person | Yes | Partly, lost state may need a person |
| Simple to maintain | Yes | Partly, conflict handling | No, another AWS resource | Partly, hard to inspect |
| Cost (eu-west-2) | $0 extra per month | $0 extra per month | TBD | $0 within the included allowance |

Writing the dev and prod entries:

| Driver | Option 5: Push both | Option 6: Push dev, pull request for prod | Option 7: Pull requests for both |
| --- | --- | --- | --- |
| Safe resume | Yes, one commit per entry to check | Partly, a pull request to check | Partly, two pull requests to check |
| Reviewed and on record | No second review of either entry, recorded in Git | Partly, prod reviewed | Yes |
| Within 30 minutes | Yes | Yes | Partly, more waiting |
| Simple, few actions | Yes | Partly | No |
| Cost (eu-west-2) | $0 extra per month | $0 extra per month | $0 extra per month |

Handling waits:

| Driver | Option 8: One open run | Option 9: Wait, then manual run | Option 10: Restart on merges |
| --- | --- | --- | --- |
| Safe resume | No, the run can reach a time limit | Yes | Yes |
| Simple to maintain | Partly, long waiting logic | Yes, one workflow and a short wait | Partly, more triggers |
| Dev tested before prod | Partly, only within the time limits | Yes, a person starts prod | Yes, a person merges the prod change |
| Few actions | Yes | Yes, one manual run | Partly |
| Cost (eu-west-2) | TBD, long waits or GitHub Enterprise | Up to 30 paid minutes per request beyond the allowance | $0 while waiting |

Creating the service repository:

| Driver | Option 11: GitHub API | Option 12: Terraform |
| --- | --- | --- |
| Safe resume | Yes, with a marker check | Yes, with a marker check and an import if state is missing |
| Reviewed and on record | Partly, settings are not in the plan | Yes, shown in the plan |
| Nothing done by hand | Yes | Partly, an import may need a platform engineer |
| Simple to maintain | Yes | Partly, state and two applies |
| Cost (eu-west-2) | $0 extra per month | TBD, state storage |

## Decision

We have decided to:

1. **Show request progress on the GitHub issue, and decide what is already done by checking the real systems** (option 1).
2. **Have the pipeline push both the dev and prod entries straight to main in linkly-gitops** (option 5).
3. **Have the first run wait up to 30 minutes for approval and carry on to dev, then have a person start a second run with Dev tested selected to deploy to prod** (option 9).
4. **Create the service repository, its team access and its branch rules with Terraform** (option 12).

Option 1 adds nothing to run and does not rely on a stored note being correct. Option 5 was chosen over reviewed pull requests because prod receives the same image that was approved and then tested in dev, and a person deliberately starts the prod run, so we do not ask for a second approval. Option 9 was chosen because a prompt approval needs no restart, while testing, which has no fixed length, holds nothing open. We did not add a rule that a second person must start the prod run. Option 12 was chosen over calling the GitHub API because the reviewer then sees the repository and its settings in the plan, and they are managed in the same way as the AWS resources.

Option 5 is an exception to ADR-0003, which also describes promotion to prod as a pull request, as does 0005-gitops.md. It must be agreed by the team, including the head of security, before it is built. If prod without review is not agreed, we will use option 6.

### One workflow, two runs

| Run | Started by | What it does | Steps | Ends when |
| --- | --- | --- | --- | --- |
| 1. Request to dev | A new request on the form | Checks, builds, scans, waits for approval, creates the service and deploys to dev | 1 to 29 | Dev is verified and the developer is told it is ready to test |
| 2. Dev to prod | A person runs the workflow with the issue number and selects Dev tested | Checks the earlier steps, skips what is done and deploys the same image to prod | 30 to 37 | Prod is verified and the issue is closed |

### Waiting for approval

After publishing the check results, the first run checks the pull request about every 30 seconds for up to 30 minutes. Once it is approved on the latest commit, the pipeline merges it and carries on. Merging an approved pull request needs no bypass. The waiting job holds no secrets that can change AWS or linkly-gitops.

If 30 minutes pass without approval, the run ends and the issue shows that it is waiting for approval. This is not a failure. After approval, the requester or a platform engineer comments /retry, and the new run skips what is done and continues.

### Writing to linkly-gitops

The pipeline builds both entries from the service configuration file that was approved and merged, not from the issue, which can be edited afterwards.

| Value in the entry | Where it comes from |
| --- | --- |
| Service name | Form, through the approved configuration file |
| Team | Form, through the approved configuration file |
| Environment | dev in the first run, prod in the second |
| Image tag | The published image: request-{issue-number}-{short-commit} |

Following 0005-gitops.md, the entries are gitops/services/{service}/dev.json and prod.json. Their exact paths in linkly-gitops are TBD. The source repository and commit are used to build the image and are not copied into the entries. The prod entry is written only if the form asked for prod.

Both runs need write access to linkly-gitops and a bypass of its branch rules. The bypass is limited as follows:

- A separate GitHub App, used only for these writes, is on the bypass list for main in linkly-gitops and in no other repository
- The App's key is available only to workflows running from main, using an environment secret with a branch restriction, so an edited copy on another branch cannot use it
- The writes run in their own job, and developer code never runs where the key is available
- The pipeline writes only the dev or prod entry of the requested service
- The prod entry is written only by a run with Dev tested selected, using the image running in dev
- Each commit message records the issue number and who started the run
- Force pushes stay blocked
- Any change to a prod entry that does not match a recorded Dev tested run raises an alert

These safeguards lower the risk but do not remove it.

### Starting the prod run

The person gives the issue number and selects Dev tested. As with /retry, they must be the requester or a platform engineer. The pipeline can check that dev is healthy and that the image is unchanged, but it cannot check that testing happened. It records who selected Dev tested, when and for which image.

### Creating the service repository with Terraform

The plan on the request pull request shows the repository, its team access and its branch rules. They are applied in two stages, because branch rules would otherwise block adding the developer's code.

| Stage | Step | What it does |
| --- | --- | --- |
| First apply | 20 | Creates the repository from the service template, with the marker in its description, and gives the team access |
| Add the code | 21 and 22 | The pipeline adds the approved commit and service files, as this is not a job for Terraform |
| Second apply | 23 | Switches on ownership and branch rules |

- Service repositories are kept in Terraform state that the teardown between work sessions never destroys
- Repositories are set to be archived rather than deleted on destroy, and accidental destroys are blocked
- Once branch rules are on, a resume never runs the first stage in a way that switches them off
- The GitHub App key used by Terraform is available only to workflows running from main, and developer code never runs where it is available

### Standard resources

Every service gets a standard set of resources from a shared Terraform module, filled in from the form. The pipeline does not work out resources from application code. Additional resources are requested through a separate reviewed pull request. The standard list is TBD.

### Request identity

| Item | Marker |
| --- | --- |
| Request branch | request/{issue-number} |
| Service configuration file | Records the issue number |
| Service repository | linkly-request:#{issue-number} in the description, set by Terraform when it creates the repository |
| AWS resources | A tag holding the issue number |
| Container image | Tag request-{issue-number}-{short-commit} |
| Dev and prod entry commits | The issue number in the commit message |

The issue number identifies the request, so a later run can tell its own work from someone else's.

### Authorisation and name reservation

The pipeline checks that the requester belongs to the GitHub team named on the form, and checks again on every later run. A service name is reserved by the open request pull request that holds its configuration file, and stays taken once that pull request is merged. Closing it without merging releases the name. Only one run at a time is allowed for each service name.

### Steps and completion checks

First run, request to dev:

| # | Step | Already done when | On re-run or resume |
| --- | --- | --- | --- |
| 1 | Validate the form inputs | Always runs again, as it changes nothing | Source repository and commit are required, and the commit must exist |
| 2 | Check the requester belongs to the team | Always runs again | Not a member is a permanent failure |
| 3 | Check the service name is free | No other request holds the name | A name held by this request is allowed |
| 4 | Create the request branch | The branch exists, or its pull request is merged | Reuse it |
| 5 | Commit the service configuration file | The file on the branch, or on main after merging, matches the validated inputs | Commit only if missing or different |
| 6 | Open the request pull request, reserving the name | A pull request with the current inputs is open or merged | Never open a second one. Closed without merging means rejected |
| 7 | Terraform format and validation checks | Pass on the latest commit | Results for an older commit do not count |
| 8 | Checkov scan | Passes on the latest commit | A policy failure is permanent |
| 9 | Terraform plan for the AWS resources and service repository | A plan exists for the latest commit | Plan again if the commit changes |
| 10 | Fetch the developer's code | Nothing to check, fetch again if needed | Use the exact commit |
| 11 | Build the image with no secrets | The holding area has the image for this request and commit | If missing, run steps 10 to 14 again |
| 12 | Trivy scan | The held image passed | A critical finding is permanent |
| 13 | Create the software bill of materials (SBOM) | An SBOM exists for the scanned image | Tie it to the image digest |
| 14 | Keep the passed image in the holding area | The exact scanned image is there | Only passed images are stored |
| 15 | Publish check results on the pull request | One results comment matches the latest commit | Update it instead of adding more |
| 16 | Wait for approval, up to 30 minutes | The latest commit is approved, or the pull request is merged | Wait again. Never skip this step |
| 17 | Merge the approved pull request | The pull request is merged | Merge only if approved and checks pass |
| 18 | Terraform apply for the AWS resources | A fresh plan of the merged commit shows no changes | A resource missing from state needs an import |
| 19 | Verify the AWS resources | The required resources exist as configured | Do not rely only on the apply finishing |
| 20 | First Terraform apply for the repository: create it from the template and give team access | The repository is in state, carries this request's marker and has a commit on main | Import a marked repository missing from state. A repository without the marker is never touched |
| 21 | Add the developer's code | Main holds a commit that records the approved source commit | How their code combines with the template is TBD |
| 22 | Apply service-specific configuration | Required files hold the expected values | Fix only what is missing or wrong |
| 23 | Second Terraform apply: switch on ownership and branch rules | A fresh plan of the repository shows no changes | Apply again, as this step can stop part way |
| 24 | Scan, publish to the service's ECR repository and sign | The expected image digest is there with its SBOM and signature | Trivy runs again, then the approved image is copied across. Sign last |
| 25 | Push the dev entry to main in linkly-gitops | The dev entry on main has the expected values | Push only if missing or different. Never force push or overwrite a newer image tag |
| 26 | Wait for the dev deployment | The Argo CD Application is Synced to the expected revision and Healthy | Wait and check only |
| 27 | Verify the application, HTTPS and dashboard in dev | The application is ready, the address returns 200 and the dashboard exists | Check again |
| 28 | Tell the developer dev is ready to test | The notice exists | Update the one status comment |
| 29 | Mark the request as deployed to dev | The issue has the label and stays open | The first run ends |

Second run, dev to prod:

| # | Step | Already done when | On re-run or resume |
| --- | --- | --- | --- |
| 30 | Check the inputs and who started the run | Always runs again | Dev tested must be selected and the form must have asked for prod |
| 31 | Check steps 1 to 29 and skip what is done | Every check passes | If anything is missing or differs, stop without writing to prod |
| 32 | Confirm dev is healthy and note its image | Always runs again | An unhealthy dev stops the run |
| 33 | Record who selected Dev tested | The record for this image exists | Add it once |
| 34 | Push the prod entry to main in linkly-gitops | The prod entry on main has the same image | Push only if missing or different. Never force push or overwrite a newer image tag |
| 35 | Wait for the prod deployment | The Argo CD Application is Synced to the expected revision and Healthy | Wait and check only |
| 36 | Verify the application, HTTPS and dashboard in prod | The application is ready, the address returns 200 and the dashboard exists | Check again |
| 37 | Notify the developer, mark completed and close the issue | The issue is labelled completed and closed | A later run changes nothing |

Once the image is published in step 24, steps 10 to 14 count as done, even if the held copy has expired. Nothing is rebuilt for prod. The service repository is created only after approval. The approved commit is added during this initial setup, before branch rules are applied. Later releases of an existing service are outside this decision.

### Building the developer's code safely

Unapproved code is built with no secrets: no AWS credentials and no GitHub token that can write. Fetching the source and uploading the passed image happen in separate jobs. We recommend accepting only repositories inside Linkly's GitHub organisation.

### Re-run, retries and resume

Every run starts at step 1 and skips each step whose check passes. Nothing is created twice because names come from the request, each create is preceded by a check, and a concurrency group allows one run at a time for each service name. It does not cancel the run in progress and is set to queue waiting runs.

| Type of failure | Examples | Retries |
| --- | --- | --- |
| Temporary | Timeout, server error, rate limit | 3, after about 10, 30 and 90 seconds, checking again before each |
| Permanent | Invalid input, requester not in the team, missing permission, name held by someone else, Checkov failure, critical Trivy finding | None, stop at once |
| Waiting on another system | Argo CD sync, HTTPS going live | Keep checking for up to 5 minutes, then fail |
| Waiting on a person | Pull request approval | Wait up to 30 minutes, then end the run without marking a failure |

On final failure a separate reporting job records the failed step, the reason and the next action on the issue. To resume the first run, the requester or a platform engineer comments /retry. To resume the second, they run the workflow again with Dev tested selected. /retry never writes to prod. The retry numbers are starting values to be reviewed once real runs are measured.

We chose a new run over GitHub's re-run button because a re-run uses the same commit as the original run, so a fix to the pipeline would not be picked up.

### Failures and how we handle them

| Failure | How it is handled |
| --- | --- |
| Invalid form input or a commit that does not exist | Stop before anything is created. The developer corrects it and comments /retry |
| Requester not in the team, or name already held | Stop at once with the reason |
| Checkov failure | Stop. The cause is fixed and the checks run again |
| The developer's code does not build, or Trivy finds a critical issue | Block before approval. A new source commit is needed |
| The held image is lost | Build the same commit again and scan it again |
| No approval within 30 minutes | End the run. Comment /retry after approval |
| The pull request changes while the run waits | End the run. /retry checks the new commit, which needs its own approval |
| The pull request is closed without merging | End the run. Nothing is provisioned and the name is released |
| A new source commit or a wider Terraform plan is needed after approval | A new pull request or approval is required |
| Terraform stops part way | Apply again. Import a resource missing from state. A platform engineer unlocks only when no run is active |
| The run dies after creating the service repository | The state and marker identify it. See the worked case below |
| The repository exists but is missing from Terraform state | Check the marker, import it and plan again |
| Adding code or settings stops part way | Check each item and complete only what is missing |
| The scan before publishing finds a new critical issue | Nothing is published or deployed. A new source commit and approval are needed |
| A push to linkly-gitops is rejected because main moved | Fetch, apply the change again and retry without force |
| A push is refused because the bypass or key is not working | Permanent failure. A platform engineer fixes access, then the run is started again |
| The run dies after pushing an entry | The next run finds the entry, so no second commit is made |
| A newer image tag is already in an entry | Leave it, stop and ask a platform engineer |
| Dev or prod is unhealthy, or HTTPS does not come up | Fail after the waiting limit and report whether the fault is in the application or the platform |
| Dev tested is not selected, or dev has changed | Stop without writing to prod |
| A bad release reaches prod | A platform engineer restores the previous prod entry through a reviewed pull request |
| The platform is torn down or unreachable | Report the failure and start the run again once the platform is running |

### Worked case: the automation dies right after creating the repository

The repository exists, but the run ended before recording it. On /retry, steps 1 to 19 are checked and skipped where done. At step 20 the pipeline looks in Terraform state and in GitHub:

| What it finds | What it does |
| --- | --- |
| No repository | Applies, creating it with the marker |
| In state, with this request's marker and a commit on main | Keeps it, corrects the status comment and continues |
| Not in state, but carrying this request's marker | Imports it, plans again and continues. A locked state needs a platform engineer first |
| This request's marker but still empty | Waits, then fails with a message if it stays empty |
| No marker, or another request's marker | Stops, changes nothing and asks a platform engineer |

The result is one repository and no duplicate. The marker is set when the repository is created, and it is checked before any import.

### Problems found while designing

Nothing has been built or tested yet. These problems were found during design.

| Problem | How the design deals with it |
| --- | --- |
| Writing to linkly-gitops needs a second person's approval | A limited bypass, still to be agreed |
| A run that waits through testing can reach a time limit | Only approval is waited for, for 30 minutes. Prod is a second run |
| Approval may take longer than the wait | The run ends cleanly and /retry continues |
| An edited workflow on another branch could use the bypass key | The key is available only to runs from main |
| A newer waiting run can replace an older one | The concurrency group is set to queue |
| A repository can be created without the run recording it | The marker is set at creation and checked before an import |
| Branch rules would block adding the code | Terraform applies the repository in two stages |
| Teardown could remove service repositories | Their state is kept out of the teardown, and destroy archives |
| Unapproved code could reach secrets while being built | It is built in a job with none |

## Consequences

- **Benefits:** This decision enables us to resume a failed request safely, take a promptly approved service to dev in one run, and send the same image to prod with one manual run.
- **Trade-offs:** By choosing this approach, we accept that neither entry is reviewed on its own, that prod has no second approver and the requester can send their own service there, that waiting uses Actions minutes, and that a developer must have code in a repository before requesting a service.
- **Risks:** The primary risks associated with this decision are untested or unwanted changes reaching prod, misuse of the bypass, wrong completion checks, unsafe handling of unapproved code, Terraform failures that need a person and abandoned requests.
- **Mitigations:** These risks will be mitigated as shown below.

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Dev tested is selected without real testing | Medium | High | Check dev is healthy and the image unchanged, and record who selected it. This does not prove testing |
| A fault or stolen key uses the bypass to change prod | Low | High | Separate App, key limited to runs from main, kept away from developer code, alert on unexpected prod changes |
| A wrong entry is pushed without review | Medium | High | Build it only from the approved configuration file and verify the deployment |
| A completion check says done when it is not | Medium | High | Check the real system, and test by stopping the run after each step |
| Unapproved code reaches secrets | Low | High | Build in a job with no secrets, and keep upload separate |
| The status comment or marker is edited | Low | Medium | Real systems decide what is done. A missing marker stops the run |
| A destroy or teardown removes a service repository | Low | High | Separate state, archive on destroy and destroys blocked |
| Terraform is interrupted and needs an unlock or import | Medium | Medium | Written runbook for a platform engineer |
| A request is never resumed or never sent to prod | Medium | Medium | The issue stays open and shows its state. Clean-up is TBD |
| The developer's code does not fit the shared pipeline | Medium | Medium | State what a repository must contain |

Amara's position is that "Fast is fine. Fast and unreviewed is not" (ADR-0003). This decision does not fully meet it. The service, team and source commit are reviewed once, but the writes to linkly-gitops and the move to prod are not. We trade that review for fewer actions and a shorter path. This is why her agreement is needed.

### Open questions

| Question | Status |
| --- | --- |
| Does the team, including the head of security, agree the bypass and prod without a second review? | TBD |
| ADR-0011 (draft) rebuilds the image after merge, signs only on a push to main and promotes by pull request. Which design do we follow? | TBD |
| Is GitHub Team in place, as needed for branch rules and branch-restricted secrets on private repositories? | TBD |
| Does time spent waiting for approval count towards the 30 minutes? | TBD |
| What are the exact paths and ApplicationSet settings for dev and prod in linkly-gitops? | TBD |
| Is the entry a JSON file, as in the GitOps ADR, or Helm values, as in the repository description? | TBD |
| What is in the standard set of resources, and does each service have its own Terraform state file? | TBD |
| How is the developer's code combined with the template, and what must their repository contain? | TBD |
| Will organisation-wide branch rules block adding the first commit to a new service repository? | TBD |
| Where do service configuration files live, and how do form team names map to GitHub teams? | TBD |
| How is the service repository's own pipeline stopped from building the first commit a second time? | TBD |
| Where is the repository Terraform state kept, and who owns that module? | TBD |
| How are later releases of an existing service deployed? | TBD |
| How are abandoned requests cleaned up, and how long are held images kept? | TBD |

## Cost implications

The expected cost implications of this decision are small. Final usage is TBD until measured.

| Item | Cost |
| --- | --- |
| Request progress on the GitHub issue | $0 |
| GitHub Actions | $0 within the included allowance, then $0.006 per Linux minute (list price recorded in the front door ADR) |
| Waiting for approval | At most 30 minutes per wait, which is $0.18 beyond the allowance |
| GitHub Team | $4 per user per month (recorded in ADR-0003) |
| Holding area in ECR (eu-west-2) | $0.10 per GB-month (price recorded in ADR-0001). Image sizes are TBD |

## References

- TEAMDELTA-5: Front door failure handling
- TEAMDELTA-13: Build the new-service issue form
- TEAMDELTA-14: Image signing
- 0006-front-door.md: Use a GitHub issue form and GitHub Actions as the front door
- 0005-gitops.md: Generate Argo CD Applications with ApplicationSets from one file per service
- ADR-0001: Keep EKS Auto Mode, and run the platform only during work sessions
- ADR-0003: Use trunk-based development with a protected main branch
- ADR-0011 (draft): Sign container images with cosign keyless and verify with Kyverno
- 30-minute time budget: docs/30-minute-time-budget.md
- [GitHub: About rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets)
- [GitHub: Actions limits](https://docs.github.com/en/actions/reference/limits)
- [GitHub: Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)
- [GitHub: Control the concurrency of workflows and jobs](https://docs.github.com/en/actions/concepts/workflows-and-actions/concurrency)
- [GitHub: Re-run workflows and jobs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)
- [GitHub: REST API for repositories](https://docs.github.com/en/rest/repos/repos)
- [GitHub: About the GITHUB_TOKEN](https://docs.github.com/en/actions/automating-your-workflow-with-github-actions/authenticating-with-the-github_token)
- [Terraform GitHub provider: github_repository](https://github.com/terraform-providers/terraform-provider-github/blob/master/website/docs/r/repository.html.markdown)
- [Terraform: State locking](https://developer.hashicorp.com/terraform/language/v1.16.x/state/locking)
- [Amazon ECR: Preventing image tags from being overwritten](https://docs.aws.amazon.com/AmazonECR/latest/userguide/image-tag-mutability.html)
- [Amazon ECR pricing](https://aws.amazon.com/ecr/pricing/)
- [Amazon DynamoDB on-demand pricing](https://aws.amazon.com/dynamodb/pricing/on-demand)
