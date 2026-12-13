# TEAMDELTA-46: Front door workflow skeleton with saved step state

Plan and hand-over notes. Implements ADR-0010 (steps 1 to 37) as a bare-bones pipeline that remembers where it got to.

## 1. What this ticket delivers

A workflow that walks every step of ADR-0010 in order. Most steps are placeholders that only say they ran. The part that is real is the **saved step state**: progress is kept on the request issue, so a failed request resumes instead of starting again.

Think of it as a checklist taped to the request. A worker goes down the list ticking each line. If the worker is interrupted at line 5, the ticks for lines 1 to 4 are still there, and the next worker carries on from line 5.

| Part of the picture | What it is in the pipeline |
| --- | --- |
| The checklist | One status comment on the request issue |
| The worker | The Python runner |
| The thing that wakes the worker | The GitHub Actions workflow file |

## 2. The files

| File | Path in linkly-golden-path | Job |
| --- | --- | --- |
| `new-service-front-door.yml` | `.github/workflows/` | **Wakes the worker.** Decides when a run starts, who is allowed to start it, and runs the script |
| `front_door_steps.py` | `service-issue-form/scripts/` | **The list of 37 steps.** Number, name, which run, owner ticket, always-run flag. Data only, it does nothing by itself |
| `front_door_runner.py` | `service-issue-form/scripts/` | **The worker.** Walks the list, skips finished steps, runs the rest, retries temporary failures, stops on failure |
| `front_door_state.py` | `service-issue-form/scripts/` | **The memory.** Finds, reads, builds and saves the status comment on the issue, and holds the GitHub calls |
| `test_front_door.py` | `service-issue-form/tests/` | **The proof.** 31 unit tests using an in-memory fake of GitHub. Picked up by the existing `new-service-tests.yml` |

Nothing here replaces an existing file. The existing `validate_request.py` is used unchanged: step 1 runs it.

### How the Python files work together

```
new-service-front-door.yml  ->  front_door_runner.py  ->  front_door_steps.py   (what the steps are)
                                         |
                                         +------------->  front_door_state.py   (load and save progress)
```

- The runner makes every decision: skip, run, retry, fail, stop.
- The state file does the reading and writing of the comment. The runner only ever says `load` and `save`. This keeps the loop readable, lets the tests swap in a fake GitHub, and means the storage could change without touching the loop.
- The steps file is just the shared list.

### Where the code for each step lives

- **Five steps are real**, with their functions in `front_door_runner.py` and linked in `DEFAULT_HANDLERS`: step 1 (runs the form checker), 26 (adds the `deployed-to-dev` label), 28 (stops unless Dev tested is ticked), 29 (stops unless steps 1 to 27 are finished), 37 (adds `completed` and closes the issue).
- **The other 32 steps are placeholders.** The runner looks up each step number in `DEFAULT_HANDLERS`. If there is no entry, it uses one shared `placeholder` function that prints a line naming the step and the ticket that owns the real one. Nothing in the steps file marks a step as a placeholder: a step becomes real the moment its number is added to `DEFAULT_HANDLERS`.

## 3. How the saved state works

1. One comment on the issue, found by the hidden marker `<!-- front-door-status -->`. It holds a table for people and a hidden line of data for the script.
2. A new run reads the comment, or creates it with every step `pending`.
3. The runner goes down the steps once. A step marked `done` or `skipped` is skipped. Anything else is marked `running`, run, then marked `done` or `failed`. The comment is saved after **every** step, so a crash never loses progress.
4. `/retry` starts a new run. It reads the comment, skips what is done and carries on from the first unfinished step.
5. Steps 1, 2, 28 and 30 always run again, as ADR-0010 says. Steps 10 and 11 are marked `skipped` when the form has no source repository.

Statuses: `pending`, `running`, `done`, `failed`, `skipped`.

Failures follow ADR-0010. Temporary ones (timeout, server error, rate limit) retry 3 times after 10, 30 and 90 seconds. Permanent ones (bad input, not in the team, Dev tested not ticked) stop at once. A last step in the same job, `report-failure`, marks any step left on `running` (a killed or timed-out run) as failed.

### A worked example

Issue 12 requests `link-preview`. Pretend step 5 fails the first time.

1. The request is opened. The workflow starts the runner for issue 12, run 1.
2. The runner finds no status comment, so it creates one with all steps `pending`.
3. Steps 1 to 4 run and are ticked `done`. Step 1 runs the real form check. Steps 2 to 4 are placeholders.
4. Step 5 fails. It is marked `failed`, the reason is written in the comment, and the run stops. The comment says "comment `/retry` to resume".
5. Someone comments `/retry`. The runner reads the comment, runs the always-run steps 1 and 2 again, skips 3 and 4, and runs step 5 onwards. Nothing is created twice.

## 4. The workflow file, section by section

**Triggers (`on:`)**

| Trigger | Fires when | Used for |
| --- | --- | --- |
| `issues: [opened, reopened]` | A request issue is opened or reopened | Run 1 |
| `issue_comment: [created]` | Any new comment is added to any issue | `/retry` (the `if:` throws away every other comment) |
| `workflow_dispatch` | Someone presses "Run workflow" | Run 2, dev to prod |

The manual button has two inputs. `issue_number` (text, required) says which request to send to prod. `dev_tested` is a tick box that defaults to unticked. `required: true` only means the field is present, so GitHub lets you submit it unticked. The rule that it must be ticked is enforced by step 28 in the runner, which stops the run unless it is `true`.

**Permissions.** `contents: read` and `issues: write`. The run's token can read code and write to issues (comments, labels, closing), nothing else.

**Environment variables (`env:`).** Named settings the runner reads.

| Variable | Holds | Worked out as |
| --- | --- | --- |
| `ISSUE_NUMBER` | Which request this run is for | The issue number from the event, or the number typed into the manual form |
| `RUN_NUMBER` | Which half of the steps to run | `2` for the manual button, otherwise `1` |
| `DEV_TESTED` | Whether the box was ticked | The tick box value (empty on other triggers). Read by step 28 |
| `RETRY` | Whether a `/retry` comment started this run | `true` for a comment trigger, otherwise `false` |
| `GITHUB_TOKEN` | The key the runner uses for GitHub | The temporary token GitHub creates for each run |

**The job and its gate (`jobs: run: if:`).** The workflow wakes for every new issue and every comment, so the `if:` acts like a bouncer. The job only runs if one of three things is true, joined by `||` (or):

| # | Possibility | Must all be true |
| --- | --- | --- |
| 1 | A new request | The event is an issue being opened or reopened, it has the `new-service` label, and it is open |
| 2 | A valid `/retry` | The event is a comment, it is on an issue and not a pull request, it starts with `/retry`, the issue has the `new-service` label, and the commenter is the person who opened the issue or has the `OWNER` or `MEMBER` relationship to the organisation |
| 3 | A manual run | The event is the "Run workflow" button |

If none match, the job is skipped: nothing runs and nothing is posted. This is how a stranger's `/retry` is ignored.

**What each possibility leads to**

| Trigger | Run | Steps | Status comment | Ends with |
| --- | --- | --- | --- | --- |
| New request | 1 | 1 to 27 | Created | In dev, issue still open |
| `/retry` | 1 | Resumes within 1 to 27 | Reused | In dev, or stops straight away if nothing is left to resume |
| Manual run | 2 | 28 to 37 | Reused | Issue labelled `completed` and closed |

A `/retry` can never reach prod, because it only does run 1.

**Job settings.** `runs-on: ubuntu-latest` picks a fresh Linux machine. `timeout-minutes: 60` kills a stuck job after an hour.

**The one-at-a-time rule (`concurrency:`).** The group name is `front-door-issue-` plus the issue number. GitHub allows one run per name at a time, so runs on the same issue take turns, whichever way they were started, while different issues can run in parallel. `cancel-in-progress: false` means a running run is never killed to make room. GitHub keeps only one waiting run per name, so extra `/retry` comments collapse into one.

**The steps, in order**

| # | Step | What it does |
| --- | --- | --- |
| 1 | `actions/checkout` | Downloads this repo's code onto the machine. The long code after `@` is the exact pinned version. `persist-credentials: false` stops the token being left in the git settings |
| 2 | Create a read-only token for linkly-platform | Uses the GitHub App secrets to make a short-lived key that can only read the private `linkly-platform` repo. Skipped on manual runs, because run 2 does not run step 1 |
| 3 | Fetch the platform's Terraform modules | Downloads only `terraform/modules` from linkly-platform into a folder called `platform`, using that key. Step 1 of the pipeline needs it to check the typed AWS resources. Skipped on manual runs |
| 4 | Walk the front door steps | The step that does the work. Sets `MODULES_DIR` and runs `front_door_runner.py run --run "$RUN_NUMBER"` |
| 5 | Record the failed step on the issue | Runs only if an earlier step failed or the run was cancelled (`if: failure() || cancelled()`). Runs `report-failure`. It is a step in the same job on purpose, so it keeps the one-at-a-time slot. As a separate job, a waiting `/retry` could start first and this would then mark the new run's step as failed |

## 5. Changes after review (boss feedback, 13 Dec)

| Request | What changed |
| --- | --- |
| Stop two runs on the same issue at the same time, so a double `/retry` cannot mess up the status comment | All three ways of starting a run share one one-at-a-time slot per issue. Two more things were needed: (1) `report-failure` moved from a separate job into the last step of the main job, because as its own job it sat outside the slot; (2) a `/retry` now does nothing when every step is already finished, so the second of two `/retry` comments waits its turn, finds nothing left, and stops. A `/retry` after a real failure still resumes |
| Lock `/retry` to the issue author and us | Only the person who opened the issue, or an organisation member or owner, can start a retry. Anyone else's `/retry` is ignored: no job starts and nothing is posted. This replaces the earlier rule, which also allowed outside collaborators |

## 6. What is real and what is a placeholder

| Real in this ticket | Placeholder, built by another ticket |
| --- | --- |
| Step 1: runs the existing form checker | Steps 7, 8, 9, 12: TEAMDELTA-19 |
| Step 26: adds the `deployed-to-dev` label | Step 15: TEAMDELTA-40 |
| Step 28: stops unless Dev tested is selected | Steps 20, 21: TEAMDELTA-14 |
| Step 29: stops unless steps 1 to 27 are finished | All other steps: owner is TBD in the steps table |
| Step 37: adds `completed` and closes the issue | |

The "Built by" column in the issue comment shows this, which covers the "linked to the infra pipeline tickets" checkbox. Fill in the TBD owners in `front_door_steps.py` once the tickets exist.

### To build a real step later

Write a function `def my_step(ctx): ...` in `front_door_runner.py` and add it to `DEFAULT_HANDLERS` under its step number. Raise `PermanentError("message")` to stop at once or `TemporaryError("message")` to retry. Per ADR-0010, a real step should check the real system for "already done", not only the saved note. If many real steps arrive, consider splitting the handlers into a folder with one file per area.

## 7. One change to an existing file

`new-service-validate.yml` currently triggers on `opened, edited, reopened`. The front door now runs the same check as step 1 on `opened` and `reopened`, so change that trigger to `types: [edited]` only. Otherwise the check runs twice when a request is opened.

## 8. Ticket checklist

| Ticket checkbox | Where it is met |
| --- | --- |
| One workflow runs the steps from ADR-0010 in order, with placeholders | `new-service-front-door.yml` plus `front_door_steps.py` |
| Each step records done or failed on the request | `front_door_state.py`, the status comment |
| Re-running skips steps already done (re-run after step 3 failed starts at step 3) | `ResumeTests` in the test file |
| Linked to the infra pipeline tickets for the steps that need them | The "Built by" column, steps 7 to 9, 12, 15, 20 and 21 |
| PR merged after review by one teammate | Open the PR, request one reviewer |

## 9. Testing in GitHub

GitHub uses the workflow file **from the main branch** for the `issues` and `issue_comment` triggers, and the manual button only appears once the file is on main. So the live paths can only be tested after the files are merged to main.

1. Merge the files and the `new-service-validate.yml` edit.
2. Open a test request. The status comment should appear and fill in through step 27.
3. To show resume, temporarily make step 5 raise `PermanentError`, merge, open a request, and see it stop at step 5 with steps 1 to 4 done. Remove the error, comment `/retry`, and show the log skipping steps 3 and 4 and starting real work at step 5.
4. Comment `/retry` twice quickly and check the status comment stays clean.
5. Comment `/retry` from someone who is not the author or a member and check nothing starts.
6. Run the workflow from the Actions tab with the issue number and Dev tested ticked, and show run 2 finish and close the issue. Run it once unticked and show it stop at step 28.

## 10. Checked and not checked

- **Checked:** the 31 unit tests pass, including the double `/retry` cases. The real GitHub client was run against a local fake of the GitHub API through a failure, a `/retry` and run 2. The workflow file parses as YAML.
- **Not checked:** it has not run in real GitHub Actions. Still to confirm there: the `/retry` permission rule (including that a team member's comment really shows as `MEMBER` when their organisation membership is private), that the last `report-failure` step runs after a job timeout, the `deployed-to-dev` and `completed` labels being created on first use, and step 1 with the real platform modules checkout.

## 11. Simplifications to be aware of

- "Us" for `/retry` is any member or owner of the organisation, using the `author_association` GitHub puts on the comment. It is not limited to a named team. A named-team check needs a GitHub App token and belongs with step 2. Step 28's "who started the run" is still a placeholder, so anyone who can click Run workflow can start run 2.
- The one-at-a-time rule is per issue number, not per service name, because the name is inside the issue body. GitHub keeps only one waiting run per group, so a third run replaces the second. A step left on `running` by a dead run is harmless: the next run redoes it.
- The saved comment can be edited by anyone with enough access. This is the known con of ADR-0010 option 1, which is why real steps should check the real system.
- The whole run is one job. When steps need isolation later (for example the developer-code build with no secrets), each job can call the runner with its own steps and still share the same status comment.
