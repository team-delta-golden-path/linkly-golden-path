"""Validate and authorise developer service requests."""

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ORG = "team-delta-golden-path"
TEAMS_FILE = Path(__file__).resolve().parent.parent / "teams.txt"

NAME_PATTERN = re.compile(r"[a-z](?:[a-z0-9]|-(?=[a-z0-9])){2,29}")
REPO_PATTERN = re.compile(
    re.escape(ORG) + r"/(?!\.{1,2}$)[A-Za-z0-9._-]{1,100}",
    re.IGNORECASE,
)
COMMIT_PATTERN = re.compile(r"[0-9a-f]{40}")
SAFE_WORD = re.compile(r"[a-z0-9-]{1,30}")

RESERVED_PREFIX = "linkly-"
RESERVED_NAMES = ("argocd", "demo-svc", "grafana", "other-svc")

OWN_CODE = "My own code"
LANGUAGES = {
    "New Go service": "go",
    "New Python service": "python",
}
MAX_RESOURCES = 20

HEADINGS = (
    "Service name",
    "Team",
    "Starting point",
    "AWS resources",
    "Source repository",
    "Source commit",
)


def load_catalogue(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_teams(path=TEAMS_FILE):
    lines = (line.strip() for line in path.read_text().splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def shown(value):
    return f"`{value}`" if SAFE_WORD.fullmatch(value) else "that resource"


def body_hash(body):
    return hashlib.sha256((body or "").encode("utf-8")).hexdigest()


def parse_body(body):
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


def parse_resources(text, catalogue, errors):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    resources = {}

    if len(lines) > MAX_RESOURCES:
        errors.append(f"Ask for at most {MAX_RESOURCES} resources.")
        return {}

    for line in lines:
        parts = [part.strip().lower() for part in line.split(",")]
        name = parts[0]
        choice = parts[1] if len(parts) > 1 else ""

        if len(parts) > 2:
            errors.append(f"Invalid resource format for {shown(name)}.")
            continue

        if name not in catalogue:
            errors.append(
                f"{shown(name)} is not supported. "
                f"Available resources: {', '.join(catalogue) or 'none'}."
            )
            continue

        if name in resources:
            errors.append(f"`{name}` is listed more than once.")
            continue

        definition = catalogue[name]
        option_key = "size" if "tiers" in definition else "type"
        options = definition["tiers" if option_key == "size" else "types"]
        choice = choice or definition["default"]

        if choice not in options:
            errors.append(f"`{name}` must be one of: {', '.join(options)}.")
            continue

        resources[name] = {option_key: choice}

    return resources


def validate(body, teams, catalogue):
    fields, errors = parse_body(body)

    name = fields.get("Service name", "")
    team = fields.get("Team", "")
    start = fields.get("Starting point", "")
    repository = fields.get("Source repository", "")
    commit = fields.get("Source commit", "").lower()

    if not NAME_PATTERN.fullmatch(name):
        errors.append(
            "Service name must be 3 to 30 characters: lowercase letters, "
            "numbers and single hyphens, starting with a letter."
        )
    elif name.startswith(RESERVED_PREFIX):
        errors.append(f"Service name cannot start with '{RESERVED_PREFIX}'.")

    elif name in RESERVED_NAMES:
        errors.append(f"The name '{name}' is used by the platform. Choose another.")

    if team not in teams:
        errors.append(f"Team must be one of: {', '.join(teams)}.")

    resources = parse_resources(
        fields.get("AWS resources", ""), catalogue, errors
    )

    if start in LANGUAGES:
        if repository or commit:
            errors.append(
                f"Leave the source repository and commit empty, or choose '{OWN_CODE}'."
            )
    elif start == OWN_CODE:
        if not repository and not commit:
            errors.append("Give the source repository and commit for your code.")
    else:
        errors.append(
            f"Starting point must be one of: {', '.join([*LANGUAGES, OWN_CODE])}."
        )

    if bool(repository) != bool(commit):
        errors.append("Provide both a source repository and commit, or neither.")

    if repository and not REPO_PATTERN.fullmatch(repository):
        errors.append(f"Source repository must belong to {ORG}.")

    if commit and not COMMIT_PATTERN.fullmatch(commit):
        errors.append("Source commit must be a full 40-character commit SHA.")

    request = {
        "service": name,
        "team": team.lower(),
        "language": LANGUAGES.get(start),
        "resources": resources,
        "source": {
            "repository": repository,
            "commit": commit,
        } if repository else None,
    }

    return request, errors


def github(*args, token=None):
    env = os.environ.copy()

    if token is not None:
        if not token:
            raise RuntimeError("Required GitHub token is missing.")
        env["GH_TOKEN"] = token

    result = subprocess.run(
        ["gh", *args],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )

    return result.stdout


def get_issue(number):
    return json.loads(github(
        "issue", "view", number,
        "--json", "body,state,labels,author",
    ))


def eligible_issue(issue):
    labels = {label["name"] for label in issue["labels"]}

    return (
        issue["state"] == "OPEN"
        and "new-service" in labels
    )


def unchanged_issue(issue, request):
    return (
        eligible_issue(issue)
        and body_hash(issue["body"]) == request["body_hash"]
        and issue["author"]["login"] == request["requester"]
    )


def report_validation(number, errors):
    marker = "<!-- linkly-request-validation -->"

    if errors:
        feedback = "\n".join(f"- {error}" for error in errors)
        message = (
            f"{marker}\n"
            "### Request validation failed\n\n"
            f"{feedback}\n\n"
            "Please edit your request to correct these issues."
        )
    else:
        message = (
            f"{marker}\n"
            "### Request validation passed\n\n"
            "Your request has passed form validation, team authorisation "
            "and source verification."
        )

    comments = json.loads(github(
        "api", "--paginate", "--slurp",
        f"repos/{os.environ['GITHUB_REPOSITORY']}/issues/{number}/comments",
    ))

    existing = next(
        (
            comment
            for page in comments
            for comment in page
            if comment["body"].startswith(marker)
            and comment["user"]["login"] == "github-actions[bot]"
        ),
        None,
    )

    if existing:
        github(
            "api", "--method", "PATCH",
            f"repos/{os.environ['GITHUB_REPOSITORY']}/issues/comments/{existing['id']}",
            "-f", f"body={message}",
        )
    else:
        github("issue", "comment", number, "--body", message)


def write_outputs(valid, request):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"valid={json.dumps(valid)}\n")
        output.write(f"request={json.dumps(request)}\n")


def authorise_team(username, team):
    members = github(
        "api",
        "--paginate",
        f"orgs/{ORG}/teams/{team}/members",
        "--jq", ".[].login",
        token=os.environ["PLATFORM_TOKEN"],
    )

    return username.lower() in {
        member.lower() for member in members.splitlines()
    }


def verify_source(request):
    source = request["source"]

    if source is None:
        return []

    repository = source["repository"]
    commit = source["commit"]
    username = request["requester"]
    token = os.environ["SOURCE_TOKEN"]

    if not REPO_PATTERN.fullmatch(repository):
        return ["Invalid source repository."]

    if not COMMIT_PATTERN.fullmatch(commit):
        return ["Invalid source commit SHA."]

    metadata = json.loads(github(
        "api",
        f"repos/{repository}",
        token=token,
    ))

    if metadata["full_name"].lower() != repository.lower():
        return ["The source repository does not match the requested repository."]

    permissions = json.loads(github(
        "api",
        f"repos/{repository}/collaborators/{username}/permission",
        token=token,
    ))

    if permissions["permission"] not in {
        "read", "triage", "write", "maintain", "admin"
    }:
        return ["You do not have access to the requested source repository."]

    try:
        resolved = json.loads(github(
            "api",
            f"repos/{repository}/commits/{commit}",
            token=token,
        ))
    except subprocess.CalledProcessError as error:
        if "HTTP 404" in (error.stderr or ""):
            return ["The requested source commit could not be accessed."]
        raise

    if resolved["sha"].lower() != commit:
        return ["The resolved commit does not match the requested SHA."]

    return []


def validate_issue(number):
    issue = get_issue(number)

    if not eligible_issue(issue):
        write_outputs(False, None)
        return 0

    labels = {label["name"] for label in issue["labels"]}

    if "request-valid" in labels:
        github("issue", "edit", number, "--remove-label", "request-valid")

    catalogue = load_catalogue(os.environ["CATALOGUE_PATH"])
    request, errors = validate(issue["body"], load_teams(), catalogue)

    if not errors:
        username = issue["author"]["login"]

        if not authorise_team(username, request["team"]):
            errors.append(
                "You must be an active member of the selected team."
            )

    request["requester"] = issue["author"]["login"]
    request["body_hash"] = body_hash(issue["body"])

    latest = get_issue(number)

    if not unchanged_issue(latest, request):
        write_outputs(False, None)
        return 0

    if errors:
        report_validation(number, errors)
        write_outputs(False, None)
        return 0

    if request["source"]:
        request["source"]["repository_name"] = (
            request["source"]["repository"].split("/", 1)[1]
        )

    write_outputs(True, request)
    return 0


def finalise_request(number, request):
    issue = get_issue(number)

    if not unchanged_issue(issue, request):
        write_outputs(False, None)
        return 0

    errors = verify_source(request)

    latest = get_issue(number)

    if not unchanged_issue(latest, request):
        write_outputs(False, None)
        return 0

    report_validation(number, errors)

    if errors:
        write_outputs(False, None)
        return 0

    github("issue", "edit", number, "--add-label", "request-valid")

    write_outputs(True, request)
    return 0


def main():
    if sys.argv[1:] == ["--verify-source"]:
        request = json.loads(os.environ["SERVICE_REQUEST"])

        return finalise_request(
            os.environ["ISSUE_NUMBER"],
            request,
        )

    if os.environ.get("ISSUE_NUMBER"):
        return validate_issue(os.environ["ISSUE_NUMBER"])

    catalogue = load_catalogue(os.environ["CATALOGUE_PATH"])
    request, errors = validate(sys.stdin.read(), load_teams(), catalogue)

    print(json.dumps({
        "valid": not errors,
        "request": request if not errors else None,
        "errors": errors,
    }, indent=2))

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())