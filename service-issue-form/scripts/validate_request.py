"""Check a new-service issue and report the result on it. Standard library only."""

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ORG = "team-delta-golden-path"
TEAMS_FILE = Path(__file__).resolve().parent.parent / "teams.txt"

REQUEST_LABEL = "new-service"
VALID_LABEL = "request-valid"
INVALID_LABEL = "request-invalid"
COMMENT_MARKER = "<!-- new-service-validation -->"

NAME_PATTERN = re.compile(r"[a-z](?:[a-z0-9]|-(?=[a-z0-9])){2,29}")
REPO_PATTERN = re.compile(re.escape(ORG) + r"/(?!\.{1,2}$)[A-Za-z0-9._-]{1,100}", re.IGNORECASE)
COMMIT_PATTERN = re.compile(r"[0-9a-f]{40}")
RESERVED_PREFIX = "linkly-"  # used by the platform's own repositories

# What each drop-down choice means. The form must offer exactly these labels (a test checks it).
DATABASE_SIZES = {
    "Small - 2 vCPU, 1 GiB memory (db.t4g.micro)": {"instance_class": "db.t4g.micro"},
    "Medium - 2 vCPU, 4 GiB memory (db.t4g.medium)": {"instance_class": "db.t4g.medium"},
    "Large - 2 vCPU, 8 GiB memory (db.t4g.large)": {"instance_class": "db.t4g.large"},
}
RESOURCES = {
    # form heading: (name in the request, {option label: settings})
    "PostgreSQL database (RDS)": ("postgres", DATABASE_SIZES),
    "MySQL database (RDS)": ("mysql", DATABASE_SIZES),
    "DynamoDB table": (
        "dynamodb",
        {
            "Small - up to 100 read and 100 write units per second": {"max_read_units": 100, "max_write_units": 100},
            "Medium - up to 1,000 read and 1,000 write units per second": {"max_read_units": 1000, "max_write_units": 1000},
            "Large - up to 4,000 read and 4,000 write units per second": {"max_read_units": 4000, "max_write_units": 4000},
        },
    ),
    "Cache (ElastiCache for Valkey)": (
        "cache",
        {
            "Small - 0.5 GiB memory (cache.t4g.micro)": {"node_type": 'cache.t4g.micro'},
            "Medium - 3.09 GiB memory (cache.t4g.medium)": {"node_type": 'cache.t4g.medium'},
            "Large - 6.38 GiB memory (cache.m7g.large)": {"node_type": 'cache.m7g.large'},
        },
    ),
    "Data stream (Kinesis)": (
        "stream",
        {
            "Small - 1 shard": {"shards": 1},
            "Medium - 2 shards": {"shards": 2},
            "Large - 4 shards": {"shards": 4},
        },
    ),
    "S3 bucket": (
        "bucket",
        {
            "Standard": {"versioning": False},
            "Versioned - keeps old copies of files": {"versioning": True},
        },
    ),
    "SQS queue": (
        "queue",
        {
            "Standard": {"fifo": False},
            "FIFO - keeps messages in order": {"fifo": True},
        },
    ),
    "SNS topic": (
        "topic",
        {
            "Standard": {"fifo": False},
            "FIFO - keeps messages in order": {"fifo": True},
        },
    ),
    "Secret (Secrets Manager)": (
        "secret",
        {
            "One empty secret": {},
        },
    ),
}

HEADINGS = ("Service name", "Team", *RESOURCES, "Source repository", "Source commit")


def load_teams(path=TEAMS_FILE):
    lines = (line.strip() for line in path.read_text().splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def parse_body(body):
    """Split an issue form body into {heading: value}. Returns (fields, errors)."""
    sections, errors, current = {}, [], None
    for line in (body or "").replace("\r\n", "\n").split("\n"):
        heading = line[4:].strip() if line.startswith("### ") else None
        if heading in HEADINGS:
            if heading in sections:
                errors.append(f"The heading '{heading}' appears more than once.")
            current = heading
            sections[current] = []
        elif current:
            sections[current].append(line)

    fields = {}
    for heading, lines in sections.items():
        value = "\n".join(lines).strip()
        fields[heading] = "" if value in ("_No response_", "None") else value
    return fields, errors


def validate(body, teams):
    """Return (request, errors). The request is only usable when errors is empty."""
    fields, errors = parse_body(body)

    name = fields.get("Service name", "")
    if not name:
        errors.append("Service name is missing.")
    elif not NAME_PATTERN.fullmatch(name):
        errors.append(
            "Service name must be 3 to 30 characters: lowercase letters, numbers and single "
            "hyphens, starting with a letter and not ending with a hyphen."
        )
    elif name.startswith(RESERVED_PREFIX):
        errors.append(f"Service name cannot start with '{RESERVED_PREFIX}', which is kept for the platform.")

    team = fields.get("Team", "")
    if team not in teams:
        errors.append(f"Team must be one of: {', '.join(teams)}.")

    resources = {}
    for heading, (key, options) in RESOURCES.items():
        choice = fields.get(heading, "")
        if not choice:
            continue
        if choice not in options:
            errors.append(f"{heading} must be one of the options in the form, or left empty.")
            continue
        resources[key] = {"option": choice.split(" - ")[0], **options[choice]}

    repository = fields.get("Source repository", "")
    commit = fields.get("Source commit", "").lower()
    if bool(repository) != bool(commit):
        errors.append("Give both a source repository and a source commit, or leave both empty.")
    if repository and not REPO_PATTERN.fullmatch(repository):
        errors.append(f"Source repository must be written as {ORG}/repository-name.")
    if commit and not COMMIT_PATTERN.fullmatch(commit):
        errors.append("Source commit must be the full 40-character commit SHA.")

    request = {
        "service": name,
        "team": team.lower(),
        "resources": resources,
        "source": {"repository": repository, "commit": commit} if repository else None,
    }
    return request, errors


def build_comment(request, errors):
    """Rejected values are never repeated back, so a comment cannot be used to mention people."""
    if errors:
        problems = "\n".join(f"- {error}" for error in errors)
        return (
            f"{COMMENT_MARKER}\n### Request needs changes\n\n{problems}\n\n"
            "Edit the issue to fix these. It is checked again automatically."
        )
    return (
        f"{COMMENT_MARKER}\n### Request passed validation\n\n"
        f"```json\n{json.dumps(request, indent=2)}\n```\n\n"
        f"Labelled `{VALID_LABEL}`. Nothing has been created yet."
    )


def github(method, path, payload=None, allow_missing=False):
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    call = urllib.request.Request(
        f"{api}/repos/{os.environ['GITHUB_REPOSITORY']}{path}",
        data=json.dumps(payload).encode() if payload is not None else None,
        method=method,
        headers={
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(call, timeout=30) as response:
            return json.loads(response.read() or "null")
    except urllib.error.HTTPError as error:
        if allow_missing and error.code == 404:
            return None
        raise


def find_comment(number):
    page = 1
    while True:
        comments = github("GET", f"/issues/{number}/comments?per_page=100&page={page}")
        for comment in comments:
            if comment["user"]["login"] == "github-actions[bot]" and comment["body"].startswith(COMMENT_MARKER):
                return comment
        if len(comments) < 100:
            return None
        page += 1


def remove_label(number, label):
    github("DELETE", f"/issues/{number}/labels/{urllib.parse.quote(label)}", allow_missing=True)


def main():
    number = int(os.environ["ISSUE_NUMBER"])
    # Read the issue as it is now, so a queued run never checks an out-of-date copy.
    issue = github("GET", f"/issues/{number}")
    if issue["state"] != "open" or REQUEST_LABEL not in [label["name"] for label in issue["labels"]]:
        print("Not an open new-service request. Nothing to do.")
        return 0

    # Drop the old pass first, so a failure part way never leaves a stale one behind.
    remove_label(number, VALID_LABEL)
    request, errors = validate(issue["body"], load_teams())

    body = build_comment(request, errors)
    existing = find_comment(number)
    if existing:
        github("PATCH", f"/issues/comments/{existing['id']}", {"body": body})
    else:
        github("POST", f"/issues/{number}/comments", {"body": body})

    if errors:
        github("POST", f"/issues/{number}/labels", {"labels": [INVALID_LABEL]})
        print("\n".join(errors))
        return 1

    remove_label(number, INVALID_LABEL)
    github("POST", f"/issues/{number}/labels", {"labels": [VALID_LABEL]})
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            output.write(f"request={json.dumps(request)}\n")
    print(json.dumps(request))
    return 0


if __name__ == "__main__":
    sys.exit(main())
