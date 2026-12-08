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

## Example request

| Field | Example | Rules |
| --- | --- | --- |
| Service name | `link-preview` | 3 to 30 characters: lowercase letters, numbers and single hyphens. Starts with a letter, does not end with a hyphen, does not start with `linkly-` |
| Team | `Links` | One of the teams in [teams.txt](teams.txt) |
| AWS resources | `postgres, medium` and `queue`, one per line | Optional. A resource name, then optionally a comma and a size or type. Only resources with a Terraform module in linkly-platform are accepted. Dev always uses the smallest size |
| Source repository | left empty | Optional: `team-delta-golden-path/repository-name` |
| Source commit | left empty | Full 40-character SHA. Give both source fields or neither |

Every service goes to dev first, then to prod through a reviewed pull request.

## Typing AWS resources

Type one resource per line. A size or type after a comma is optional, and the first one in the table is used if you leave it out.

| Resource | Sizes or types |
| --- | --- |
| `postgres`, `mysql` | `small`, `medium`, `large` |
| `dynamodb`, `cache`, `stream` | `small`, `medium`, `large` |
| `bucket` | `standard`, `versioned` |
| `queue`, `topic` | `standard`, `fifo` |
| `secret` | none |

A resource is only accepted if linkly-platform has a Terraform module folder for it in `terraform/modules/<resource>`. If that folder does not exist yet, requests with no resources still pass and a requested resource is told no modules are available yet. Typing `queue` passes. Typing `redshift` fails with a message that says there is no module and lists what is available.

## Results

| Label | Meaning |
| --- | --- |
| `new-service` | Added by the form |
| `request-valid` | The request passed validation |
| `request-invalid` | The request needs changes |

Validation is the only step built so far, so nothing is created yet.

## Files

| File | Purpose |
| --- | --- |
| [new-service.yml](../.github/ISSUE_TEMPLATE/new-service.yml) | The form |
| [new-service-validate.yml](../.github/workflows/new-service-validate.yml) | Runs validation on the issue |
| [new-service-tests.yml](../.github/workflows/new-service-tests.yml) | Runs the tests on pull requests |
| [validate_request.py](scripts/validate_request.py) | Validation logic |
| [test_validate_request.py](tests/test_validate_request.py) | Tests |
| [teams.txt](teams.txt) | Allowed teams |

The form and workflows stay under `.github` because GitHub only reads them from there.

## Maintaining the form

- Add a team in both `teams.txt` and the Team drop-down in the form.
- Add a resource by building its Terraform module in linkly-platform (`terraform/modules/<resource>`) and adding its sizes to `RESOURCES` in `validate_request.py`. The form itself does not change.
- The `new-service` label must exist in the repository.
- The validate workflow reads linkly-platform with a short-lived token from an org-owned GitHub App (read-only Contents on linkly-platform only). It needs the repository secrets `PLATFORM_READER_APP_CLIENT_ID` and `PLATFORM_READER_APP_PRIVATE_KEY`.

Run the tests from the repository root:

```bash
python3 -m unittest discover -s service-issue-form/tests
```
