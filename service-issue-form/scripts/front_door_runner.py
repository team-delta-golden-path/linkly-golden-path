import argparse
import os
import re
import subprocess
import sys
import time
import urllib.error
from pathlib import Path

from front_door_state import DONE, FAILED, FINISHED, RUNNING, SKIPPED, GitHubClient, StateStore
from front_door_steps import STEPS, steps_for_run

REQUEST_LABEL = "new-service"
DEPLOYED_LABEL = "deployed-to-dev"
COMPLETED_LABEL = "completed"
SCRIPTS = Path(__file__).resolve().parent
RETRY_DELAYS = (10, 30, 90)
TEMPORARY_HTTP_CODES = {429, 500, 502, 503, 504}


class PermanentError(Exception):
    pass


class TemporaryError(Exception):
    pass


class Context:
    def __init__(self, step, client, number, issue, state, env):
        self.step, self.client, self.number, self.issue, self.state, self.env = step, client, number, issue, state, env


def validate_form(ctx):
    result = subprocess.run([sys.executable, str(SCRIPTS / "validate_request.py")], env=ctx.env)
    if result.returncode != 0:
        raise PermanentError("The form did not pass the checks. See the validation comment on this issue.")


def mark_deployed_to_dev(ctx):
    ctx.client.add_label(ctx.number, DEPLOYED_LABEL)


def check_run_inputs(ctx):
    if ctx.env.get("DEV_TESTED", "").lower() != "true":
        raise PermanentError("Dev tested was not selected, so nothing is sent to prod.")


def check_run_one_finished(ctx):
    missing = [str(step.number) for step in steps_for_run(1) if ctx.state.status(step.number) not in FINISHED]
    if missing:
        raise PermanentError(f"Steps {', '.join(missing)} of the first run are not finished.")


def complete_request(ctx):
    ctx.client.add_label(ctx.number, COMPLETED_LABEL)
    ctx.client.close_issue(ctx.number)


DEFAULT_HANDLERS = {
    1: validate_form,
    26: mark_deployed_to_dev,
    28: check_run_inputs,
    29: check_run_one_finished,
    37: complete_request,
}


def placeholder(ctx):
    print(f"[placeholder] step {ctx.step.number}: {ctx.step.name}. The real step is owned by {ctx.step.owner}.")


def uses_repository_path(issue):
    # an empty form field arrives as "_No response_"
    match = re.search(r"### Source repository\s*\n+(.*)", issue.get("body") or "")
    value = match.group(1).strip() if match else ""
    return value not in ("", "_No response_")


def is_temporary(error):
    if isinstance(error, TemporaryError):
        return True
    if isinstance(error, urllib.error.HTTPError):
        return error.code in TEMPORARY_HTTP_CODES
    return isinstance(error, (urllib.error.URLError, TimeoutError, ConnectionError))


def run_with_retries(handler, ctx, sleep):
    # the last attempt has no delay after it, so its failure is raised
    for delay in (*RETRY_DELAYS, None):
        try:
            handler(ctx)
            return
        except Exception as error:
            if not is_temporary(error) or delay is None:
                raise
            print(f"Temporary failure at step {ctx.step.number}: {error}. Trying again in {delay} seconds.")
            sleep(delay)


def run_steps(run, client, number, handlers=None, env=None, sleep=time.sleep, run_url="", retry=False):
    handlers = {**DEFAULT_HANDLERS, **(handlers or {})}
    env = dict(os.environ if env is None else env)

    issue = client.get_issue(number)
    if issue["state"] != "open" or REQUEST_LABEL not in [label["name"] for label in issue["labels"]]:
        print("Not an open new-service request. Nothing to do.")
        return 0

    store = StateStore(client, number, run_url)
    state = store.load()
    # a /retry with every step finished stops here, which makes a double /retry harmless
    if retry and store.comment_id is not None and all(state.status(s.number) in FINISHED for s in steps_for_run(run)):
        print("Nothing to resume: every step of this run is already finished.")
        return 0
    store.save(state)

    for step in steps_for_run(run):
        if step.repository_path_only and not uses_repository_path(issue):
            state.steps[step.number] = SKIPPED
            store.save(state)
            print(f"Step {step.number} skipped: the request starts from the service template.")
            continue
        if state.status(step.number) in FINISHED and not step.always_run:
            print(f"Step {step.number} already finished. Skipping: {step.name}")
            continue

        state.steps[step.number] = RUNNING
        store.save(state)
        try:
            run_with_retries(handlers.get(step.number, placeholder), Context(step, client, number, issue, state, env), sleep)
        except Exception as error:
            state.steps[step.number] = FAILED
            state.note = _safe(str(error)) if isinstance(error, PermanentError) else f"Failed after retries: {_safe(str(error))}"
            store.save(state)
            print(f"Step {step.number} failed: {error}")
            return 1
        state.steps[step.number] = DONE
        state.note = ""
        store.save(state)  # saved after every step so a crash never loses progress
    return 0


def report_failure(client, number, run_url=""):
    store = StateStore(client, number, run_url)
    if client.find_status_comment(number) is None:
        return 0
    state = store.load()
    for step in STEPS:
        if state.status(step.number) == RUNNING:
            state.steps[step.number] = FAILED
            state.note = "The run ended unexpectedly while this step was running."
    store.save(state)
    return 0


def _safe(text):
    return text.replace("@", "").replace("\n", " ")[:300]  # a message can never ping someone or break the table


def main(argv=None):
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    run_command = commands.add_parser("run")
    run_command.add_argument("--run", type=int, choices=(1, 2), required=True)
    commands.add_parser("report-failure")
    args = parser.parse_args(argv)

    number = int(os.environ["ISSUE_NUMBER"])
    server, repository, run_id = (os.environ.get(key, "") for key in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID"))
    run_url = f"{server}/{repository}/actions/runs/{run_id}" if run_id else ""
    client = GitHubClient()
    if args.command == "run":
        retry = os.environ.get("RETRY", "").lower() == "true"
        return run_steps(args.run, client, number, run_url=run_url, retry=retry)
    return report_failure(client, number, run_url)


if __name__ == "__main__":
    sys.exit(main())
