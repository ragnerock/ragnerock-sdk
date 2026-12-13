# Changelog

All notable changes to the `ragnerock` Python SDK are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

No changes since 3.0.0.

## [3.0.0] - 2026-11-11

Ragnerock renamed its vocabulary across the product, the REST API and GitOps.
This release follows it as a clean break: the old names are gone, with no
deprecated aliases in Python or the CLI, and 2.x SDKs cannot talk to the renamed
API. See "Migrating to 3.0" in `docs/source/migration.md` for the old-to-new
tables. (#7)

### Changed

- **Breaking:** Renamed the SDK to the agent, task and run vocabulary
  (48fd07e). Workflows are now agents, operators are tasks, jobs are runs,
  workflow runs are run provenance, document groups are document folders,
  workflow resources and sinks are agent inputs and outputs, workflow
  artifacts are output artifacts, and agent tools are tools.
  - Client sections follow the new routes: `client.agents`, `client.runs`,
    `client.tasks`, `client.document_folders` and `client.output_artifacts`,
    with their models, parameters and wire fields renamed. Fields that carried
    both `job_id` and `run_id` now carry `run_id` and `provenance_id`.
  - Resources and `Session`: `Agent`, `AgentNode`, `AgentSchedule`, `Task`,
    `TaskKind`, `Run`, `RunStatus`, `RunKind` and `DocumentFolder`;
    `session.run(agent, ...)` returns a `Run`; `Document.latest_run()`.
  - CLI kinds and aliases use the new words; the old aliases are gone.
  - The frozen endpoint REST contract (`task_id`,
    `ragnerock_metadata.workflow_id`) is unchanged.
- **Breaking:** GitOps manifests require `apiVersion: ragnerock.com/v1alpha2`
  (865e233). Manifest discovery refuses `v1alpha1` before anything is uploaded,
  including on `--dry-run`, reporting the file, the document's index and the
  server's message. `API_VERSION` and `RETIRED_API_VERSIONS` are exported from
  `ragnerock.gitops`.
- Updated the GitOps examples to v1alpha2 (`Task`, `Agent`, `taskKind`,
  `nodes[].task`, `sourceAgent`, `returnFields[].task`, `fail_run`).

### Added

- `runs.rerun`, the agent draft-changes methods, and `task_enabled` on tool
  create and update (48fd07e).
- GitOps examples for `Project`, `Role`, `RoleAssignment`, `Policy` and
  `PolicyAssignment` (865e233).
- A guard test that fails if the retired words appear anywhere in the public
  surface (48fd07e).
- Documentation for agents, tasks and runs, updated guides and API reference,
  and a "Migrating to 3.0" guide (e366041).

### Removed

- Fields the server removed: `TaskKind` `MESSAGE` and `CHANGE_REQUEST`, the
  task notification and change-request fields,
  `EndpointExecutionResponse.task_id` and `referencing_operator_count`
  (48fd07e).

## [2.0.0] - 2026-10-27

### Added

- API token authentication, with retry/backoff and integration tests (#4).
- GitOps apply: `ragnerock apply -f` uploads `ragnerock.com/` manifests to
  `POST /api/gitops/apply` for server-side, upsert-by-name apply (5896a18).
  - New `ragnerock.gitops` package: manifest discovery, client-side Secret
    resolution (`stringData`, `data`, `fromEnv`, GCP/AWS/Azure secret
    managers), sealing to the instance key, dry-run rendering and
    `apply_manifests()`.
  - `client.gitops` section for the apply and sealing-key endpoints.
  - CLI: `--dry-run`, `--plan`, `--no-seal`, `--sealing-public-key`,
    `-o table|json|yaml`, and GitHub Actions log masking and warning
    annotations.
  - `create_client()` and CLI `build_client()` for account-level calls that
    need no project.
  - Optional extras `gcp`, `aws` and `azure` for cloud secret managers;
    `cryptography` is now a core dependency.
- Client sections for the rest of the platform (cdb3e79): skills, tools,
  endpoints, search, workflow artifacts, notebooks, cells, artifacts,
  assignments (SSE stream), ingest sources, AI / embedding / image-summary
  configs, database and blob configs, and web access; expanded projects,
  documents, annotations, jobs, queries and workflows sections. Shared enums
  live in `ragnerock.enums`.
- CLI `get`/`describe` gain read-only kinds for projects, skills, tools,
  endpoints, notebooks, saved queries, workflow artifacts, ingest
  sources/configs, and AI/DB/blob configs.
- `Annotation.document`/`.chunk`/`.page`/`.operator`,
  `doc.list(Annotation, operator=...)`, and
  `QueryResult.truncated`/`.provenance`.
- Per-request timeout/headers and a streaming helper in the transport; the
  transport follows redirects.
- Platform guide and migration guide.

### Changed

- Split the low-level client into a `ragnerock/client/` package with one module
  per API area; public imports from `ragnerock.client` are unchanged (47ebd00).
- Aligned resources and client with the current wire format (7bda712):
  `ChunkType` values match the server, `Chunk` fields renamed, operator create
  always sends `operator_kind`, document metadata is sent as a JSON string,
  server defaults matched (`auto_run_on_upload=False`, `on_error=SKIP_NODE`),
  and timestamps are normalized to timezone-aware UTC.
- `limit()` requests only the page size it needs.

### Fixed

- Nodes embedded in a workflow payload inherit `workflow_id` and the session,
  fixing `>>` wiring on fetched workflows (7bda712).
- `Job.cancel()`/`retry()` refresh from the server instead of dropping the
  action response (7bda712).
- Failing annotation integration test (#6).

### Removed

- **Breaking:** the v1 client-side manifest format, `delete -f`, and
  manifest-shaped `get -o yaml` output (5896a18).
- `db_configs.create_ephemeral`; the server removed the endpoint (4127ad1).

## [1.0.0] - 2026-04-22

Initial release of the Ragnerock Python SDK (#1, #2).
