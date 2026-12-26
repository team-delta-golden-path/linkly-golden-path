# ADR-0005: Generate Argo CD Applications with ApplicationSets from one folder per service

Status: Accepted  
Date: 2026-12-04  
Author(s): Humdaan Rafique  
Ticket: TEAMDELTA-2  
Updated: 2026-12-14 (TEAMDELTA-52), from one file per service to one folder per service

## Updates

**2026-12-26:**

- The ApplicationSets are defined in linkly-platform, not linkly-gitops, under the `services` project. The prod one is built.
- There are two clusters, dev and prod, not one shared cluster.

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

We have decided to use the Git directories generator, with one ApplicationSet per environment and one shared Helm chart. A folder is a service.

The files live in the linkly-gitops repository:

```text
dev/<service>/values.yaml
prod/<service>/values.yaml
gitops/argocd/applicationset-dev.yaml
gitops/charts/service/
```

Example `dev/link-preview/values.yaml`:

```yaml
team: REPLACE-team
costCentre: REPLACE-cost-centre
image:
  digest: sha256:REPLACE-digest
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
  generators:
    - git:
        repoURL: https://github.com/team-delta-golden-path/linkly-gitops.git
        revision: main
        directories:
          - path: dev/*
  template:
    metadata:
      name: "{{.path.basename}}-dev"
    spec:
      project: default
      source:
        repoURL: https://github.com/team-delta-golden-path/linkly-gitops.git
        targetRevision: main
        path: gitops/charts/service
        helm:
          valueFiles:
            - "/{{.path.path}}/values.yaml"
          parameters:
            - name: service
              value: "{{.path.basename}}"
            - name: environment
              value: dev
      destination:
        server: https://kubernetes.default.svc
        namespace: "{{.path.basename}}-dev"
      syncPolicy:
        automated:
          prune: true
          selfHeal: true
        syncOptions:
          - CreateNamespace=true
```

Deleting a dev folder removes the app and its resources. The prod ApplicationSet, not yet built, follows the same pattern for `prod/*`, but sets `preserveResourcesOnDeletion: true`, so deleting a prod folder leaves the service running until it is removed by hand.

Dev gets a new image first. For a new service the front door pushes the dev folder straight to main, which needs the exception to ADR-0003 described in ADR-0010 and is not in force until agreed. After testing, a pull request puts the same image digest into the prod folder. It needs approval from someone other than the person who requested the service. Once approved and merged, Argo CD syncs prod by itself. This assumes one cluster, with a namespace per service and environment.

This approach was chosen over the alternatives because adding a service is just adding a folder, the service name comes from the folder, and the team, cost centre and image stay written down and reviewed in its `values.yaml`.

## Consequences

Benefits: This decision enables us to add services without hand-written Argo CD configuration, to remove a dev service by deleting its folder, and to promote to prod with a one-line change.

Trade-offs: By choosing this approach, we accept that all services share one chart, that any folder under a watched path is treated as a service, that removing a prod service needs a manual step, and that, if the exception is agreed, a new dev folder is written without its own review.

Risks: The primary risks associated with this decision are a bad change affecting every service, a stray folder being deployed, leftover prod resources and an unwanted change reaching prod.

Mitigations: These risks will be mitigated by reviews, a written decommissioning step and required approval on prod changes.

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A bad chart or ApplicationSet change affects every service | Medium | High | Review, render the chart in checks and test in dev |
| A stray folder is deployed | Low | Medium | Only `dev/*` and `prod/*` are watched, and changes are reviewed |
| Prod resources are left behind after a folder is deleted (`preserveResourcesOnDeletion`) | Medium | Medium | Written manual decommissioning step |
| An unwanted change syncs to prod automatically | Low | High | Require approval on pull requests that change prod |

## Cost implications

The expected cost implications of this decision are no extra AWS service charges: ApplicationSets run as part of Argo CD in the existing cluster. The services themselves use cluster compute, which would apply to any of the options.

## References

- TEAMDELTA-2: Write ADRs for front door, ingress and GitOps
- TEAMDELTA-52: Add an ApplicationSet that deploys each gitops folder
- ADR-0006: Use a GitHub issue form and GitHub Actions as the front door
- ADR-0004: Expose services through an NLB with Traefik and cert-manager
- ADR-0010: Resume failed new-service requests from where they stopped
