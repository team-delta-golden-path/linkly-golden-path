import json
import os
import urllib.error
import urllib.request

from front_door_steps import STEPS

MARKER = "<!-- front-door-status -->"
STATE_START = "<!-- state: "
STATE_END = " -->"
BOT = "github-actions[bot]"

PENDING, RUNNING, DONE, FAILED, SKIPPED = "pending", "running", "done", "failed", "skipped"
FINISHED = (DONE, SKIPPED)


class RequestState:
    def __init__(self, steps=None, note=""):
        self.steps = {step.number: PENDING for step in STEPS}
        for number, status in (steps or {}).items():
            if int(number) in self.steps:
                self.steps[int(number)] = status
        self.note = note

    def status(self, number):
        return self.steps[number]


def _hide(text):
    # "-" is escaped so the data can never close the hidden HTML comment early
    return text.replace("-", "\\u002d")


def render(state, run_url=""):
    data = _hide(json.dumps({"steps": state.steps, "note": state.note}))
    lines = [MARKER, f"{STATE_START}{data}{STATE_END}", "", "## Request progress", ""]
    failed = [step for step in STEPS if state.status(step.number) == FAILED]
    if failed:
        step = failed[0]
        lines.append(f"**Stopped at step {step.number}: {step.name}.** {state.note}")
        if step.run == 1:
            lines.append("Comment `/retry` on this issue to resume from this step.")
        else:
            lines.append("Run the front door workflow again with the issue number and Dev tested selected.")
        lines.append("")
    for run, title in ((1, "Run 1: request to dev"), (2, "Run 2: dev to prod")):
        lines += [f"### {title}", "", "| # | Step | Status | Built by |", "| --- | --- | --- | --- |"]
        for step in STEPS:
            if step.run == run:
                lines.append(f"| {step.number} | {step.name} | {state.status(step.number)} | {step.owner} |")
        lines.append("")
    if run_url:
        lines.append(f"Latest run: {run_url}")
    return "\n".join(lines)


def parse(body):
    for line in body.splitlines():
        if line.startswith(STATE_START) and line.endswith(STATE_END):
            try:
                data = json.loads(line[len(STATE_START) : -len(STATE_END)])
                return RequestState(data.get("steps"), data.get("note", ""))
            except (ValueError, AttributeError):
                break
    return RequestState()


class GitHubClient:
    def __init__(self):
        self.api = os.environ.get("GITHUB_API_URL", "https://api.github.com")
        self.repository = os.environ["GITHUB_REPOSITORY"]
        self.token = os.environ["GITHUB_TOKEN"]

    def _call(self, method, path, payload=None, allow_missing=False):
        call = urllib.request.Request(
            f"{self.api}/repos/{self.repository}{path}",
            data=json.dumps(payload).encode() if payload is not None else None,
            method=method,
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json"},
        )
        try:
            with urllib.request.urlopen(call, timeout=30) as response:
                return json.loads(response.read() or "null")
        except urllib.error.HTTPError as error:
            if allow_missing and error.code == 404:
                return None
            raise

    def get_issue(self, number):
        return self._call("GET", f"/issues/{number}")

    def find_status_comment(self, number):
        page = 1
        while True:
            comments = self._call("GET", f"/issues/{number}/comments?per_page=100&page={page}")
            for comment in comments:
                if comment["user"]["login"] == BOT and comment["body"].startswith(MARKER):
                    return comment
            if len(comments) < 100:
                return None
            page += 1

    def create_comment(self, number, body):
        return self._call("POST", f"/issues/{number}/comments", {"body": body})

    def update_comment(self, comment_id, body):
        self._call("PATCH", f"/issues/comments/{comment_id}", {"body": body})

    def add_label(self, number, label):
        self._call("POST", f"/issues/{number}/labels", {"labels": [label]})

    def close_issue(self, number):
        self._call("PATCH", f"/issues/{number}", {"state": "closed", "state_reason": "completed"})


class StateStore:
    def __init__(self, client, number, run_url=""):
        self.client = client
        self.number = number
        self.run_url = run_url
        self.comment_id = None

    def load(self):
        comment = self.client.find_status_comment(self.number)
        if comment is None:
            return RequestState()
        self.comment_id = comment["id"]
        return parse(comment["body"])

    def save(self, state):
        body = render(state, self.run_url)
        if self.comment_id is None:
            self.comment_id = self.client.create_comment(self.number, body)["id"]
        else:
            self.client.update_comment(self.comment_id, body)
