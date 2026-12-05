# ADR-0005: Generate Argo CD Applications with ApplicationSets from one file per service

Status: Proposed  
Date: 2026-12-04  
Author(s): Humdaan Rafique  
Ticket: TEAMDELTA-2

## Context

We need to deploy each new service through Argo CD without anyone writing its configuration by hand.

The key considerations influencing this decision are:

| Driver | Source | Weight |
|---|---|---|
| Use Argo CD ApplicationSets | Linkly requirement | High |
| Adding a service needs no hand-written Argo CD configuration | Our recommendation | High |
| Only approved services are deployed | Our recommendation | High |
| Easy to review and maintain | Stakeholder (CTO) | Medium |

## Options considered

All options use ApplicationSets. They differ in the generator, which is how the list of services is found.

### Option 1: Git files generator

Pros:

- Explicit and reviewable
- Each file carries the team and image digest

Cons:

- The automation has to write the file

### Option 2: Git directories generator

Pros:

- Very simple, a folder is a service

Cons:

- Little information without extra files

### Option 3: SCM provider generator

Pros:

- Nothing to register

Cons:

- A half-built or stray repo could be deployed
- Needs a GitHub token in the cluster

### Option 4: List generator

Pros:

- Easy to read

Cons:

- Every new service edits one shared object

## Comparison

| Driver | Option 1: Git files | Option 2: Git directories | Option 3: SCM provider | Option 4: List |
|---|---|---|---|---|
| Uses ApplicationSets | Yes | Yes | Yes | Yes |
| No hand-written Argo CD configuration | Yes, a file is added | Yes, a folder is added | Yes, repos are found | No, the list is edited |
| Only approved services deploy | Yes, only registered files | Partly, any matching folder | No, stray repos can match | Yes, only listed entries |
| Easy to review and maintain | Yes, one small file each | Partly, details live elsewhere | Partly, needs a token and filters | Partly, one growing object |
| Cost (eu-west-2) | $0 extra per month | $0 extra per month | $0 extra per month | $0 extra per month |

## Decision

We have decided to use the Git files generator, with one ApplicationSet per environment and one shared Helm chart.

The files live in the linkly-gitops repository. The layout below shows the intended shape, and the exact paths and field names are TBD:

```text
gitops/services/<service>/dev.json
gitops/services/<service>/prod.json
gitops/charts/service/
```

Example `dev.json`:

```json
{
  "service": "link-preview",
  "team": "REPLACE-team",
  "env": "dev",
  "imageDigest": "sha256:REPLACE-digest"
}
```

The dev ApplicationSet:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: services-dev
  namespace: argocd
spec:
  goTemplate: true
  goTemplateOptions: ["missingkey=error"]
  syncPolicy:
    preserveResourcesOnDeletion: true
  generators:
    - git:
        repoURL: https://github.com/team-delta-golden-path/linkly-gitops.git
        revision: main
        files:
          - path: gitops/services/*/dev.json
  template:
    metadata:
      name: "{{.service}}-{{.env}}"
    spec:
      project: default
      source:
        repoURL: https://github.com/team-delta-golden-path/linkly-gitops.git
        targetRevision: main
        path: gitops/charts/service
        helm:
          parameters:
            - name: service
              value: "{{.service}}"
            - name: team
              value: "{{.team}}"
            - name: image.digest
              value: "{{.imageDigest}}"
      destination:
        server: https://kubernetes.default.svc
        namespace: "{{.service}}-{{.env}}"
      syncPolicy:
        automated:
          prune: true
          selfHeal: true
        syncOptions:
          - CreateNamespace=true
```

The prod ApplicationSet follows the same pattern and reads each prod.json file.

Dev gets a new image first. For a new service the front door pushes the dev entry straight to main, which needs the exception to ADR-0003 described in ADR-0010 and is not in force until agreed. After testing, a pull request puts the same image digest into prod.json. It needs approval from someone other than the person who requested the service. Once approved and merged, Argo CD syncs prod by itself. This assumes one cluster, with a namespace per service and environment.

This approach was chosen over the alternatives because adding a service is just adding a file, which the automation can do and a reviewer can read, and only registered services deploy.

## Consequences

Benefits: This decision enables us to add services without hand-written Argo CD configuration, and to promote to prod with a one-line change.

Trade-offs: By choosing this approach, we accept that all services share one chart, that removing a file does not clean up the running resources, and that, if the exception is agreed, a new dev entry is written without its own review.

Risks: The primary risks associated with this decision are a bad change affecting every service, leftover resources and an unwanted change reaching prod.

Mitigations: These risks will be mitigated by reviews, a written decommissioning step and required approval on prod changes.

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A bad chart or ApplicationSet change affects every service | Medium | High | Review, render the chart in checks and test in dev |
| Resources are left behind after a file is deleted (`preserveResourcesOnDeletion`) | Medium | Medium | Written manual decommissioning step |
| An unwanted change syncs to prod automatically | Low | High | Require approval on pull requests that change prod |

## Cost implications

The expected cost implications of this decision are no extra AWS service charges: ApplicationSets run as part of Argo CD in the existing cluster. The services themselves use cluster compute, which would apply to any of the options.

## References

- TEAMDELTA-2: Write ADRs for front door, ingress and GitOps
- ADR-0006: Use a GitHub issue form and GitHub Actions as the front door
- ADR-0004: Expose services through an NLB with Traefik and cert-manager
- ADR-0010: Resume failed new-service requests from where they stopped
