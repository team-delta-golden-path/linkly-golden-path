import json
import os
import subprocess
import sys
from urllib.parse import quote

from validate_request import github, get_issue, unchanged_issue


ORG = "team-delta-golden-path"
PLATFORM = f"{ORG}/linkly-platform"
TEMPLATE = f"{ORG}/linkly-service-template"
BASE_BRANCH = "main"


class ReservationError(Exception):
    pass


def api(path, token, method="GET", payload=None):
    args = ["api", "--method", method, path]

    if payload is None:
        return json.loads(github(*args, token=token))

    env = os.environ.copy()
    env["GH_TOKEN"] = token

    result = subprocess.run(
        ["gh", *args, "--input", "-"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )

    return json.loads(result.stdout)


def optional_api(path, token):
    try:
        return api(path, token)
    except subprocess.CalledProcessError as error:
        if "HTTP 404" in (error.stderr or ""):
            return None
        raise


def config_path(service):
    return f"terraform/services/dev/{service}.json"


def reservation_branch(service):
    return f"service-request/{service}"


def resolve_source(request, template_token):
    source = request["source"]

    if source:
        return {
            "type": "repository",
            "repository": source["repository"],
            "commit": source["commit"],
        }

    commit = api(
        f"repos/{TEMPLATE}/commits/HEAD",
        template_token,
    )

    return {
        "type": "template",
        "repository": TEMPLATE,
        "commit": commit["sha"],
        "language": request["language"],
    }


def build_config(request, issue_number, source):
    return {
        "schemaVersion": 1,
        "service": request["service"],
        "team": request["team"],
        "costCentre": request["team"],
        "environment": "dev",
        "request": {
            "issue": int(issue_number),
            "requester": request["requester"],
        },
        "source": source,
        "resources": request["resources"],
    }


def read_config(service, branch, token):
    path = config_path(service)

    response = optional_api(
        f"repos/{PLATFORM}/contents/{path}"
        f"?ref={quote(branch, safe='')}",
        token,
    )

    if response is None:
        return None

    import base64

    return json.loads(
        base64.b64decode(response["content"]).decode("utf-8")
    )


def get_reservation(service, token):
    branch = reservation_branch(service)

    return optional_api(
        f"repos/{PLATFORM}/git/ref/heads/{branch}",
        token,
    )


def verify_reservation(config, existing):
    if existing is None:
        raise ReservationError(
            "Reservation exists without a valid configuration."
        )

    if existing["request"] != config["request"]:
        raise ReservationError(
            "This service name is reserved by another request."
        )

    comparable = dict(config)
    comparable["source"] = existing["source"]

    if existing != comparable:
        raise ReservationError(
            "The existing reservation differs from this request."
        )

    if config["source"]["type"] != existing["source"]["type"]:
        raise ReservationError(
            "The source type has changed."
        )
    
    if config["source"].get("language") != existing["source"].get("language"):
        raise ReservationError(
            "The language has changed."
        )

    if config["source"]["type"] == "repository":
        if config["source"] != existing["source"]:
            raise ReservationError(
                "The requested source commit has changed."
            )

    return existing


def create_reservation(config, token):
    service = config["service"]
    branch = reservation_branch(service)
    path = config_path(service)

    existing_main = read_config(
        service,
        BASE_BRANCH,
        token,
    )

    if existing_main is not None:
        raise ReservationError(
            f"Service '{service}' already exists on main."
        )

    existing_ref = get_reservation(service, token)

    if existing_ref:
        return verify_reservation(
            config,
            read_config(service, branch, token),
        )

    base = api(
        f"repos/{PLATFORM}/git/ref/heads/{BASE_BRANCH}",
        token,
    )

    base_sha = base["object"]["sha"]

    commit = api(
        f"repos/{PLATFORM}/git/commits/{base_sha}",
        token,
    )

    blob = api(
        f"repos/{PLATFORM}/git/blobs",
        token,
        method="POST",
        payload={
            "content": json.dumps(config, indent=2) + "\n",
            "encoding": "utf-8",
        },
    )

    tree = api(
        f"repos/{PLATFORM}/git/trees",
        token,
        method="POST",
        payload={
            "base_tree": commit["tree"]["sha"],
            "tree": [
                {
                    "path": path,
                    "mode": "100644",
                    "type": "blob",
                    "sha": blob["sha"],
                }
            ],
        },
    )

    new_commit = api(
        f"repos/{PLATFORM}/git/commits",
        token,
        method="POST",
        payload={
            "message": f"feat: onboard {service} in dev",
            "tree": tree["sha"],
            "parents": [base_sha],
        },
    )

    try:
        api(
            f"repos/{PLATFORM}/git/refs",
            token,
            method="POST",
            payload={
                "ref": f"refs/heads/{branch}",
                "sha": new_commit["sha"],
            },
        )

    except subprocess.CalledProcessError as error:
        if not any(
            status in (error.stderr or "")
            for status in ("HTTP 409", "HTTP 422")
        ):
            raise

        if get_reservation(service, token) is None:
            raise

        return verify_reservation(
            config,
            read_config(service, branch, token),
        )

    return config


def find_pull_request(service, token):
    branch = reservation_branch(service)

    response = api(
        f"repos/{PLATFORM}/pulls"
        f"?state=all"
        f"&head={quote(f'{ORG}:{branch}', safe='')}"
        f"&base={BASE_BRANCH}",
        token,
    )

    if not response:
        return None

    return response[0]


def create_pull_request(config, token):
    service = config["service"]
    existing = find_pull_request(service, token)

    if existing:
        if existing["state"] == "open":
            return existing

        raise ReservationError(
            "A previous PR exists for this reservation "
            "and requires platform team review."
        )

    issue = config["request"]["issue"]
    requester = config["request"]["requester"]

    issue_url = (
        f"https://github.com/{ORG}/"
        f"linkly-golden-path/issues/{issue}"
    )

    resources = json.dumps(config["resources"], indent=2)

    body = (
        "## Service onboarding request\n\n"
        f"- Service: `{service}`\n"
        f"- Team: `{config['team']}`\n"
        f"- Environment: `dev`\n"
        f"- Requested by: @{requester}\n"
        f"- Original request: {issue_url}\n"
        f"- Source: `{config['source']['repository']}`\n"
        f"- Source commit: `{config['source']['commit']}`\n\n"
        "### Requested resources\n\n"
        f"```json\n{resources}\n```\n\n"
        "Platform approval and required checks must "
        "complete before merging."
    )

    try:
        return api(
            f"repos/{PLATFORM}/pulls",
            token,
            method="POST",
            payload={
                "title": f"Onboard service: {service} (dev)",
                "head": reservation_branch(service),
                "base": BASE_BRANCH,
                "body": body,
            },
        )

    except subprocess.CalledProcessError as error:
        if "HTTP 422" not in (error.stderr or ""):
            raise

        existing = find_pull_request(service, token)

        if existing and existing["state"] == "open":
            return existing

        raise


def report_result(issue_number, message):
    marker = "<!-- linkly-service-reservation -->"
    body = f"{marker}\n{message}"

    comments = json.loads(
        github(
            "api",
            "--paginate",
            "--slurp",
            f"repos/{os.environ['GITHUB_REPOSITORY']}"
            f"/issues/{issue_number}/comments",
        )
    )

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
            "api",
            "--method",
            "PATCH",
            f"repos/{os.environ['GITHUB_REPOSITORY']}"
            f"/issues/comments/{existing['id']}",
            "-f",
            f"body={body}",
        )
    else:
        github(
            "issue",
            "comment",
            issue_number,
            "--body",
            body,
        )


def main():
    issue_number = os.environ["ISSUE_NUMBER"]
    request = json.loads(os.environ["SERVICE_REQUEST"])
    writer_token = os.environ["PLATFORM_WRITER_TOKEN"]
    template_token = os.environ.get("TEMPLATE_TOKEN")

    if not unchanged_issue(get_issue(issue_number), request):
        print("Request changed. Skipping reservation.")
        return 0

    try:
        source = resolve_source(request, template_token)
        config = build_config(request, issue_number, source)

        if not unchanged_issue(get_issue(issue_number), request):
            print("Request changed. Skipping reservation.")
            return 0

        config = create_reservation(config, writer_token)

        if not unchanged_issue(get_issue(issue_number), request):
            print("Request changed after reservation.")
            return 0

        pull_request = create_pull_request(config, writer_token)

        report_result(
            issue_number,
            "### Service request submitted\n\n"
            f"Your service `{config['service']}` has been reserved.\n\n"
            f"Platform PR: {pull_request['html_url']}\n\n"
            "Awaiting required checks and platform approval.",
        )

        return 0

    except ReservationError as error:
        report_result(
            issue_number,
            f"### Service reservation failed\n\n{error}",
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())