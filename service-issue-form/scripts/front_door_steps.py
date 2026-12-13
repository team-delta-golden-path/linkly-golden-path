from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    number: int
    name: str
    run: int  # 1 = request to dev, 2 = dev to prod
    demo: bool
    owner: str
    always_run: bool = False
    repository_path_only: bool = False


THIS = "TEAMDELTA-46"

STEPS = (
    Step(1, "Validate the form inputs", 1, True, THIS, always_run=True),
    Step(2, "Check the requester belongs to the team", 1, True, "TBD", always_run=True),
    Step(3, "Check the service name is free", 1, True, "TBD"),
    Step(4, "Create the request branch", 1, True, "TBD"),
    Step(5, "Commit the service configuration file", 1, True, "TBD"),
    Step(6, "Open the request pull request, reserving the name", 1, True, "TBD"),
    Step(7, "Terraform format and validation checks", 1, True, "TEAMDELTA-19"),
    Step(8, "Checkov scan", 1, True, "TEAMDELTA-19"),
    Step(9, "Terraform plan for the AWS resources and service repository", 1, True, "TEAMDELTA-19"),
    Step(10, "Repository path only: fetch the developer's code", 1, False, "TBD", repository_path_only=True),
    Step(11, "Repository path only: build and scan with no secrets", 1, False, "TBD", repository_path_only=True),
    Step(12, "Publish check results on the pull request", 1, True, "TEAMDELTA-19"),
    Step(13, "Wait for approval, up to 30 minutes", 1, True, "TBD"),
    Step(14, "Merge the approved pull request", 1, True, "TBD"),
    Step(15, "Terraform apply for the AWS resources", 1, True, "TEAMDELTA-40"),
    Step(16, "Verify the AWS resources", 1, True, "TBD"),
    Step(17, "First Terraform apply for the repository", 1, True, "TBD"),
    Step(18, "Commit the service settings (and the developer's code) to main", 1, True, "TBD"),
    Step(19, "Second Terraform apply: ownership and branch rules", 1, True, "TBD"),
    Step(20, "Wait for the shared build to build, scan, push and sign", 1, True, "TEAMDELTA-14"),
    Step(21, "Verify the signed image", 1, True, "TEAMDELTA-14"),
    Step(22, "Push the dev entry to main in linkly-gitops", 1, True, "TBD"),
    Step(23, "Wait for the dev deployment", 1, True, "TBD"),
    Step(24, "Verify the application, HTTPS and dashboard in dev", 1, True, "TBD"),
    Step(25, "Tell the developer the address and dashboard", 1, True, "TBD"),
    Step(26, "Mark the request as deployed to dev", 1, True, THIS),
    Step(27, "End the run, closing the issue if prod was not asked for", 1, True, "TBD"),
    Step(28, "Check the inputs and who started the run", 2, False, THIS, always_run=True),
    Step(29, "Check steps 1 to 27 are done", 2, False, THIS),
    Step(30, "Confirm dev is healthy and note its image digest", 2, False, "TBD", always_run=True),
    Step(31, "Record who selected Dev tested", 2, False, "TBD"),
    Step(32, "Open the prod pull request in linkly-gitops", 2, False, "TBD"),
    Step(33, "Wait for approval from someone other than the requester", 2, False, "TBD"),
    Step(34, "Merge the prod pull request", 2, False, "TBD"),
    Step(35, "Wait for the prod deployment", 2, False, "TBD"),
    Step(36, "Verify the application, HTTPS and dashboard in prod", 2, False, "TBD"),
    Step(37, "Notify the developer, mark completed and close the issue", 2, False, THIS),
)


def steps_for_run(run):
    return [step for step in STEPS if step.run == run]
