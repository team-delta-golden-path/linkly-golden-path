# New service request form

Developers use a GitHub issue form to request a new service, without raising a ticket.

[Open the new service form](https://github.com/team-delta-golden-path/linkly-golden-path/issues/new?template=new-service.yml)

## Example

![New service request form](images/form-example.png)

![New service request form, continued](images/form-example-1.png)

## How to request a service

1. Open the form from the link above, or go to **Issues**, **New issue**, **New service**.
2. Fill in the fields and submit.
3. Wait for the comment on your issue.
4. If the request needs changes, edit the issue. It is checked again.
5. If it passes, the service name is reserved and a pull request is opened in linkly-platform. The issue gets a second comment with the link. A platform engineer reviews and merges it.
6. When the service is live, a comment on your issue has its web address and Grafana dashboard link. Sign in to Grafana with GitHub. You do not need Tailscale.

## Example request

| Field | Example | Rules |
| --- | --- | --- |
| Service name | `link-preview` | 3 to 30 characters: lowercase letters, numbers and single hyphens. Starts with a letter, does not end with a hyphen, does not start with `linkly-`, and is not a platform name such as `grafana` |
| Team | `Links` | One of the teams in [teams.txt](teams.txt) |
| Starting point | `New Go service` | `New Go service` or `New Python service` gives you a small working app. `My own code` copies your repository |
| AWS resources | `postgres, medium` and `queue`, one per line | Optional. A resource name, then optionally a comma and a size or type. Only resources in the platform's catalogue are accepted. Dev always uses the smallest size |
| Source repository | left empty | Only for your own code: `team-delta-golden-path/repository-name` |
| Source commit | left empty | Only for your own code. Full 40-character SHA |

Every service goes to dev first, then to prod through a reviewed pull request.

## Typing AWS resources

Type one resource per line. A size or type after a comma is optional, and the first one in the table is used if you leave it out.

| Resource | Sizes or types |
| --- | --- |
| `postgres`, `dynamodb` | `small`, `medium`, `large` |
| `bucket` | `standard`, `versioned` |
| `queue` | `standard` |

The accepted resources are listed in `terraform/catalogue/resources.json` in linkly-platform. Anything else, such as `redshift`, fails with a message that lists what is available.

## Results

| Label | Meaning |
| --- | --- |
| `new-service` | Added by the form |
| `request-valid` | The request passed validation |

If the request needs changes, `request-valid` is not added and the comment on the issue says what to fix.

## Files

| File | Purpose |
| --- | --- |
| [new-service.yml](../.github/ISSUE_TEMPLATE/new-service.yml) | The form |
| [new-service-validate.yml](../.github/workflows/new-service-validate.yml) | Validates the issue, reserves the name and opens the platform pull request |
| [new-service-tests.yml](../.github/workflows/new-service-tests.yml) | Runs the tests on pull requests |
| [validate_request.py](scripts/validate_request.py) | Validation logic |
| [create_service_request.py](scripts/create_service_request.py) | Reserves the name and opens the platform pull request |
| [tests](tests) | Tests |
| [teams.txt](teams.txt) | Allowed teams |

The form and workflows stay under `.github` because GitHub only reads them from there.

## Maintaining the form

- Add a team in both `teams.txt` and the Team drop-down in the form.
- Add a resource by building its Terraform module in linkly-platform and adding it, with its sizes or types, to `terraform/catalogue/resources.json`. Then add it to the list in the form.
- The `new-service` label must exist in the repository.
- The workflow uses short-lived tokens from two org-owned GitHub Apps. The reader app reads the catalogue, team membership and source repositories. It needs the repository secrets `PLATFORM_READER_APP_CLIENT_ID` and `PLATFORM_READER_APP_PRIVATE_KEY`.
- The writer app creates the branch and pull request in linkly-platform. It needs `PLATFORM_WRITER_APP_CLIENT_ID` and `PLATFORM_WRITER_APP_PRIVATE_KEY`.

Run the tests from the repository root:

```bash
python3 -m unittest discover -s service-issue-form/tests
```
