"""Run endpoints (``/api/runs/...``)."""

from __future__ import annotations

import json
import uuid
import warnings
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import UUID

from ragnerock.client._base import _ApiModel, _body, _csv, _Section
from ragnerock.timestamps import UtcDatetime

if TYPE_CHECKING:
    from ragnerock.client._client import RagnerockClient


class RunResponse(_ApiModel):
    """Response payload representing a single run.

    ``status`` is an integer :class:`~ragnerock.resources.run.RunStatus`
    value. Project listings add ``document_name`` and ``created_at``; fetching
    a run by id adds its stage list, subtasks, and provenance.

    Attributes:
        kind (int | None): An integer
            :class:`~ragnerock.resources.run.RunKind` value: ``1``
            (automatic) or ``2`` (manual).
        agent_ids (list[UUID]): The agents the run belongs to.
        provenance (dict[str, Any] | None): What the run pinned: its input
            versions and derived status. ``None`` for runs from before
            provenances were recorded.
        display_name (str | None): What the run is called in the runs list,
            e.g. ``"Sentiment analysis on fomc.pdf"``. Listings only.
        provenance_id (UUID | None): The run's provenance; ``None`` for a
            processing run. Listings only.
        run_batch_id (UUID | None): The folder run this run belongs to, if
            any. Listings only.
        rerun_of_run_id (UUID | None): The run this one reran from a node, read
            from ``provenance``. Fetched runs only.
        newest_rerun_id (UUID | None): The newest rerun descending from this
            run, read from ``provenance``. Fetched runs only.
    """

    id: UUID
    status: int
    document_id: UUID | None = None
    document_name: str | None = None
    display_name: str | None = None
    provenance_id: UUID | None = None
    run_batch_id: UUID | None = None
    status_message: str | None = None
    kind: int | None = None
    phase: str | None = None
    current_stage_name: str | None = None
    current_stage_index: int | None = None
    total_stages: int | None = None
    agent_ids: list[UUID] = []
    capture_execution_log: bool | None = None
    execution_trace: dict[str, Any] | None = None
    provenance: dict[str, Any] | None = None
    created_at: UtcDatetime = None
    start_time: UtcDatetime = None
    end_time: UtcDatetime = None
    archived_at: UtcDatetime = None

    @property
    def rerun_of_run_id(self) -> UUID | None:
        """The run this one reran from a node; ``None`` when it isn't a rerun.

        Returns:
            UUID | None: That run's id.
        """
        return self._provenance_id_field("rerun_of_run_id")

    @property
    def newest_rerun_id(self) -> UUID | None:
        """The newest rerun descending from this run; ``None`` if none.

        A rerun from a node moves the results it reuses onto itself, so a run's
        results are read from its newest rerun: this run's newest rerun, then
        that one's, and so on.

        Returns:
            UUID | None: That rerun's id.
        """
        return self._provenance_id_field("newest_rerun_id")

    def _provenance_id_field(self, name: str) -> UUID | None:
        """A run id the provenance carries, or ``None``.

        Args:
            name (str): The field.

        Returns:
            UUID | None: The id; ``None`` when absent or null, as on a run
                fetched from a server before 3.2.
        """
        value = (self.provenance or {}).get(name)
        return UUID(value) if value else None


class RunBatchListItem(_ApiModel):
    """A folder run: several runs of one agent started together.

    Attributes:
        agent_id (UUID | None): The agent its runs run.
        folder_id (UUID | None): The folder it was started on; ``None`` for
            the project's top level, and for runs on chosen documents.
        run_count (int): How many runs it holds.
        statuses (dict[str, int]): Its runs by status.
    """

    id: UUID
    agent_id: UUID | None = None
    agent_name: str | None = None
    folder_id: UUID | None = None
    folder_name: str | None = None
    run_count: int = 0
    statuses: dict[str, int] = {}
    created_at: UtcDatetime = None
    started_at: UtcDatetime = None
    ended_at: UtcDatetime = None


class RunListResponse(_ApiModel):
    """Paginated list response for runs.

    ``batches`` holds folder runs when the server lists them as one row
    each; the SDK's listing leaves that off, so it is normally empty.
    """

    runs: list[RunResponse]
    total: int
    skip: int
    limit: int
    batches: list[RunBatchListItem] = []


class RunActionResponse(_ApiModel):
    """Response payload for a run lifecycle action (cancel, retry)."""

    run_id: UUID
    status: str | None = None


class CreateManualRunsResponse(_ApiModel):
    """Response payload returned when creating one or more manual runs.

    ``run_ids`` and ``provenance_ids`` are ordered to match the request:
    ``provenance_ids[i]`` records what ``run_ids[i]`` pinned.
    """

    run_ids: list[UUID]
    provenance_ids: list[UUID] = []
    run_batch_id: UUID | None = None


class OutputDeliveryInfo(_ApiModel):
    """What one agent output delivered for one result in a run.

    ``status`` is one of ``"pending"``, ``"running"``, ``"succeeded"``,
    ``"skipped"``, ``"suppressed"``, or ``"failed"``; ``reason`` and
    ``detail`` explain any outcome other than ``"succeeded"``.
    """

    id: UUID
    output_id: UUID | None = None
    kind: str | None = None
    status: str | None = None
    reason: str | None = None
    detail: str | None = None
    document_id: UUID | None = None
    target_id: UUID | None = None
    iteration_index: int | None = None
    composed: dict[str, Any] | None = None
    created_at: UtcDatetime = None
    completed_at: UtcDatetime = None


class OutputDeliveryGroup(_ApiModel):
    """One agent output's deliveries in a run.

    ``deliveries`` holds the most recent deliveries, newest first;
    ``truncated`` says whether it stops short of all of them, and
    ``status_counts`` counts every delivery by status.
    """

    output_id: UUID
    output_name: str | None = None
    kind: str | None = None
    status_counts: dict[str, int] = {}
    notifications_sent: int = 0
    deliveries: list[OutputDeliveryInfo] = []
    truncated: bool = False


class RunOutputDeliveriesResponse(_ApiModel):
    """A run's agent outputs and what each delivered."""

    groups: list[OutputDeliveryGroup] = []


class OutputDeliveryRetryResponse(_ApiModel):
    """How many of an output's deliveries in a run were queued again."""

    retried: int = 0


def _is_uuid(value: str) -> bool:
    """Return whether ``value`` parses as a UUID.

    Args:
        value (str): The candidate string.

    Returns:
        bool: ``True`` if it is a UUID.
    """
    try:
        UUID(value)
    except (ValueError, AttributeError, TypeError):
        return False
    return True


def _load_manifest_rows(
    manifest: str | Path | Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Load manifest rows from a JSONL or JSON-array file, or an iterable.

    Args:
        manifest (str | Path | Iterable[dict[str, Any]]): A path to a JSONL
            file (one object per line; blank lines are skipped) or a JSON
            array file, or the rows themselves.

    Returns:
        list[dict[str, Any]]: The rows, in order.
    """
    if isinstance(manifest, (str, Path)):
        text = Path(manifest).read_text().strip()
        if text.startswith("["):
            return list(json.loads(text))
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    return list(manifest)


def _document_name_index(
    client: RagnerockClient, project_id: UUID | None
) -> dict[str, UUID]:
    """Map each unambiguous document name in a project to its id.

    Names shared by more than one document are left out, so they can only be
    bound by id.

    Args:
        client (RagnerockClient): The client to list documents with.
        project_id (UUID | None): The project to index.

    Returns:
        dict[str, UUID]: Document name to id.
    """
    name_to_id: dict[str, UUID] = {}
    ambiguous: set[str] = set()
    skip = 0
    while True:
        page = client.documents.list(
            project_ids=str(project_id) if project_id is not None else None,
            skip=skip,
            limit=100,
        )
        for doc in page.documents:
            if doc.name in name_to_id:
                ambiguous.add(doc.name)
            name_to_id[doc.name] = doc.id
        skip += len(page.documents)
        if skip >= page.total or not page.documents:
            break
    for name in ambiguous:
        name_to_id.pop(name, None)
    return name_to_id


def _refuse_force_refresh(
    force_refresh: bool | None, force_refresh_node_ids: list[UUID] | None
) -> None:
    """Refuse or warn about the deprecated ``force_refresh`` arguments.

    A new run never reuses earlier results, so the arguments never did
    anything, and the server refuses a truthy value. A falsy value still works
    but warns; neither is sent.

    Args:
        force_refresh (bool | None): The caller's ``force_refresh``.
        force_refresh_node_ids (list[UUID] | None): The caller's
            ``force_refresh_node_ids``.

    Raises:
        ValueError: If either asks for a refresh.
    """
    if force_refresh or force_refresh_node_ids:
        raise ValueError(
            "force_refresh and force_refresh_node_ids are no longer supported: "
            "a new run never reuses earlier results. To recompute part of a "
            "run, use runs.rerun_from_node(run_id, from_node_id)."
        )
    if force_refresh is not None or force_refresh_node_ids is not None:
        warnings.warn(
            "force_refresh and force_refresh_node_ids do nothing and will be "
            "removed in ragnerock 4.0; stop passing them.",
            DeprecationWarning,
            stacklevel=3,
        )


class _RunsSection(_Section):
    """Run creation, inspection, and lifecycle endpoints."""

    def list(
        self,
        project_id: UUID,
        *,
        status_filter: str | None = None,
        client_key: str | None = None,
        group_id: UUID | None = None,
        agent_ids: list[UUID] | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> RunListResponse:
        """List runs in a project, optionally filtered.

        Calls ``GET /api/runs/``. Newest first. To find the run a request
        created, or the run an ``agent_run`` output started, pass its
        ``client_key`` (and ``group_id``, when the request named one). A key
        is unique within its group, so a key alone can match runs from
        several groups.

        Args:
            project_id (UUID): Project to list.
            status_filter (str | None): Comma-separated string of integer
                :class:`RunStatus` values, or ``None`` to list every status.
            client_key (str | None): Only the runs created with this key (at
                most 128 characters).
            group_id (UUID | None): Only the runs created under this batch
                key.
            agent_ids (list[UUID] | None): Only the runs of these agents.
            skip (int): Offset into the result set.
            limit (int): Maximum number of results per page; the server
                accepts at most 200.

        Returns:
            RunListResponse: A page of runs.
        """
        response = self._parent._request(
            "GET",
            "/api/runs/",
            params={
                "project_id": str(project_id),
                "status_filter": status_filter,
                "client_key": client_key,
                "group_id": str(group_id) if group_id is not None else None,
                "agent_ids": _csv(agent_ids),
                "skip": skip,
                "limit": limit,
            },
        )
        return RunListResponse.model_validate(response.json())

    def get(self, run_id: UUID) -> RunResponse:
        """Fetch a single run by id.

        Calls ``GET /api/runs/{run_id}``.

        Args:
            run_id (UUID): UUID of the run.

        Returns:
            RunResponse: The run response.

        Raises:
            NotFoundError: If no run has that id.
        """
        response = self._parent._request("GET", f"/api/runs/{run_id}")
        return RunResponse.model_validate(response.json())

    def newest_rerun(self, run_id: UUID) -> RunResponse:
        """Fetch the newest rerun descending from a run, or the run itself.

        A rerun from a node (:meth:`rerun_from_node`, or the app's
        **Rerun from this task**) moves the results it reuses onto itself, so
        read a run's results from the run this returns.

        Args:
            run_id (UUID): UUID of the run.

        Returns:
            RunResponse: Its newest rerun; the run itself if nobody reran it.

        Raises:
            NotFoundError: If no run has that id.
        """
        run = self.get(run_id)
        newest = run.newest_rerun_id
        return run if newest is None else self.get(newest)

    def create(
        self,
        *,
        document_ids: list[UUID] | None = None,
        agent_ids: list[UUID] | None = None,
        capture_execution_log: bool = False,
        recreate_memory_document_ids: list[UUID] | None = None,
        agent_id: UUID | None = None,
        runs: list[dict[str, Any]] | None = None,
        group_id: UUID | None = None,
        force_refresh: bool | None = None,
        force_refresh_node_ids: list[UUID] | None = None,
    ) -> CreateManualRunsResponse:
        """Create manual runs, each with its own provenance.

        Calls ``POST /api/runs/``. Works in one of two modes, which cannot be
        mixed:

        - **Fan-out**: ``document_ids`` + ``agent_ids`` creates one run per
          document, linked to every listed agent.
        - **Explicit**: ``agent_id`` + ``runs`` creates one run per spec.
          Each spec is ``{"inputs": {...}, "client_key": ...}``: ``inputs``
          maps each agent input name to a document id (file inputs) or an
          inline value (value inputs), and the optional ``client_key`` makes
          a retried request return the runs it already created instead of
          duplicating them (unique within ``group_id``). Inputs left out of
          ``inputs`` that allow it are run empty.

        Args:
            document_ids (list[UUID] | None): Documents to run against
                (fan-out mode).
            agent_ids (list[UUID] | None): Agents to run (fan-out mode).
            capture_execution_log (bool): If ``True``, the server records a
                per-node execution trace on each resulting run. More
                expensive; useful for debugging.
            recreate_memory_document_ids (list[UUID] | None): Documents whose
                runs also rebuild their memories, wiping the existing ones
                first (fan-out mode). ``None`` applies the server default:
                rebuild only when automatic memory is on and the document has
                none yet.
            agent_id (UUID | None): The agent to run (explicit mode).
            runs (list[dict[str, Any]] | None): One spec per run (explicit
                mode).
            group_id (UUID | None): A batch key tying several requests
                together, e.g. the chunks of one manifest; see
                :meth:`create_from_manifest`. Not a document folder.
            force_refresh (bool | None): Deprecated, and will be removed in
                4.0. A new run never reuses earlier results, so this did
                nothing; the server now refuses ``True``. To recompute part of
                a run, use :meth:`rerun_from_node`.
            force_refresh_node_ids (list[UUID] | None): Deprecated, as
                ``force_refresh``.

        Returns:
            CreateManualRunsResponse: The created run and provenance ids,
            ordered to match the request.

        Raises:
            ValueError: If ``force_refresh`` is ``True`` or
                ``force_refresh_node_ids`` is non-empty.
            RagnerockError: If the server rejects the request, e.g. because
                the modes are mixed or a binding is invalid.
        """
        _refuse_force_refresh(force_refresh, force_refresh_node_ids)
        body = _body(
            document_ids=document_ids,
            agent_ids=agent_ids,
            agent_id=agent_id,
            runs=runs,
            group_id=group_id,
            capture_execution_log=capture_execution_log,
            recreate_memory_document_ids=recreate_memory_document_ids,
        )
        response = self._parent._request("POST", "/api/runs/", json_body=body)
        return CreateManualRunsResponse.model_validate(response.json())

    def run_all_ingest(
        self,
        *,
        agent_id: UUID,
        input_id: UUID,
        capture_execution_log: bool = False,
    ) -> CreateManualRunsResponse:
        """Run an agent over every current entry of its ingest source.

        Calls ``POST /api/runs/ingest-run-all``. Creates one manual run per
        live entry of the ingest source bound to ``input_id``, each pinned
        to the source's latest completed ingest run. Use it to reprocess a
        whole source on purpose, e.g. after changing a prompt; runs the source
        starts by itself only cover what changed.

        Args:
            agent_id (UUID): The agent to run.
            input_id (UUID): The agent's ingest input.
            capture_execution_log (bool): Record a per-node execution trace.

        Returns:
            CreateManualRunsResponse: The created run and provenance ids.

        Raises:
            RagnerockError: If the source has no completed run yet, or has
                more entries than one request may run.
        """
        body = _body(
            agent_id=agent_id,
            input_id=input_id,
            capture_execution_log=capture_execution_log,
        )
        response = self._parent._request(
            "POST", "/api/runs/ingest-run-all", json_body=body
        )
        return CreateManualRunsResponse.model_validate(response.json())

    def create_from_manifest(
        self,
        *,
        agent_id: UUID,
        manifest: str | Path | Iterable[dict[str, Any]],
        chunk_size: int = 200,
        capture_execution_log: bool = False,
    ) -> CreateManualRunsResponse:
        """Create many runs of one agent from a manifest.

        Calls ``POST /api/runs/`` in explicit mode once per chunk of
        ``chunk_size`` rows, after reading the agent's inputs with
        ``GET /api/agents/{agent_id}``. Every row is
        ``{"inputs": {...}}``, as in a :meth:`create` run spec. A file
        input may be bound by document id or by exact document name; names
        are resolved within the agent's project (listing its documents
        once, only if needed), and a name shared by several documents must be
        given as an id.

        All chunks share one generated ``group_id`` and each row is keyed by
        its position, so re-sending a chunk after a lost response does not
        create duplicate runs. A failed chunk raises; runs from earlier
        chunks remain.

        Args:
            agent_id (UUID): The agent every run targets.
            manifest (str | Path | Iterable[dict[str, Any]]): A path to a
                JSONL file (one row per line) or a JSON-array file, or the
                rows themselves.
            chunk_size (int): Rows per request; the server accepts at most
                500.
            capture_execution_log (bool): Record a per-node execution trace.

        Returns:
            CreateManualRunsResponse: Every created run and provenance id, in
            manifest order.

        Raises:
            ValueError: If ``chunk_size`` is not positive, or a row names a
                document that does not exist or is ambiguous. Nothing is
                submitted in that case.
            RagnerockError: If the server rejects a chunk.
        """
        if chunk_size < 1:
            raise ValueError("chunk_size must be at least 1")
        rows = _load_manifest_rows(manifest)

        agent = self._parent.agents.get(agent_id)
        file_names = {i.name for i in agent.inputs if i.type == "file"}
        name_to_id: dict[str, UUID] | None = None

        specs: list[dict[str, Any]] = []
        for i, row in enumerate(rows):
            inputs = dict(row.get("inputs", {}))
            for name, value in list(inputs.items()):
                if (
                    name in file_names
                    and isinstance(value, str)
                    and not _is_uuid(value)
                ):
                    if name_to_id is None:
                        name_to_id = _document_name_index(
                            self._parent, agent.project_id
                        )
                    if value not in name_to_id:
                        raise ValueError(
                            f"Manifest references unknown document {value!r}"
                        )
                    inputs[name] = name_to_id[value]
            specs.append({"inputs": inputs, "client_key": f"row-{i}"})

        group_id = uuid.uuid4()
        run_ids: list[UUID] = []
        provenance_ids: list[UUID] = []
        for start in range(0, len(specs), chunk_size):
            result = self.create(
                agent_id=agent_id,
                runs=specs[start : start + chunk_size],
                group_id=group_id,
                capture_execution_log=capture_execution_log,
            )
            run_ids.extend(result.run_ids)
            provenance_ids.extend(result.provenance_ids)
        return CreateManualRunsResponse(run_ids=run_ids, provenance_ids=provenance_ids)

    def cancel(self, run_id: UUID) -> RunActionResponse:
        """Cancel a run in progress.

        Calls ``POST /api/runs/{run_id}/cancel``. Already-terminal runs are
        a no-op server-side.

        Args:
            run_id (UUID): Run to cancel.

        Returns:
            RunActionResponse: The action response with the resulting status.
        """
        response = self._parent._request("POST", f"/api/runs/{run_id}/cancel")
        return RunActionResponse.model_validate(response.json())

    def retry(self, run_id: UUID) -> RunActionResponse:
        """Retry a failed run in place.

        Calls ``POST /api/runs/{run_id}/retry``. The server resets execution
        state and re-queues the run. To run a succeeded run again as a new
        run, use :meth:`rerun`.

        Args:
            run_id (UUID): Run to retry.

        Returns:
            RunActionResponse: The action response with the resulting status.
        """
        response = self._parent._request("POST", f"/api/runs/{run_id}/retry")
        return RunActionResponse.model_validate(response.json())

    def rerun(self, run_id: UUID) -> CreateManualRunsResponse:
        """Re-run a succeeded run as a new run.

        Calls ``POST /api/runs/{run_id}/rerun``. The new run covers the same
        document and agents (or, for an agent with explicit inputs, the same
        inputs). The original run and its results are left as they are.

        Args:
            run_id (UUID): The succeeded run to re-run.

        Returns:
            CreateManualRunsResponse: The new run's id and its provenance's.
        """
        response = self._parent._request("POST", f"/api/runs/{run_id}/rerun")
        return CreateManualRunsResponse.model_validate(response.json())

    def rerun_from_node(
        self,
        run_id: UUID,
        from_node_id: UUID,
        *,
        overwrite_edits: bool = False,
    ) -> CreateManualRunsResponse:
        """Re-run a finished run from one node onward, as a new run.

        Calls ``POST /api/runs/{run_id}/rerun-from-node``. The new run reuses
        the results of the nodes before ``from_node_id`` and runs that node
        and everything after it, delivering their outputs again. Unlike
        :meth:`rerun`, which runs every node.

        Args:
            run_id (UUID): A succeeded or failed run of a single agent.
            from_node_id (UUID): The agent node to run again from.
            overwrite_edits (bool): Replace results a person edited in review.
                By default they are kept.

        Returns:
            CreateManualRunsResponse: The new run's id and its provenance's.

        Raises:
            NotFoundError: If the run doesn't exist, or the node isn't one of
                its agent's.
            RagnerockError: With status 409 if the run hasn't finished, runs
                several agents, or took its inputs from an ingest source.
        """
        response = self._parent._request(
            "POST",
            f"/api/runs/{run_id}/rerun-from-node",
            json_body=_body(from_node_id=from_node_id, overwrite_edits=overwrite_edits),
        )
        return CreateManualRunsResponse.model_validate(response.json())

    def output_deliveries(self, run_id: UUID) -> RunOutputDeliveriesResponse:
        """List a run's agent outputs and what each delivered.

        Calls ``GET /api/runs/{run_id}/output-deliveries``.

        Args:
            run_id (UUID): The run.

        Returns:
            RunOutputDeliveriesResponse: One group per output, with counts by
            status and the most recent deliveries.
        """
        response = self._parent._request("GET", f"/api/runs/{run_id}/output-deliveries")
        return RunOutputDeliveriesResponse.model_validate(response.json())

    def retry_output_deliveries(
        self, run_id: UUID, *, output_id: UUID
    ) -> OutputDeliveryRetryResponse:
        """Retry an output's failed or held-back deliveries in a run.

        Calls ``POST /api/runs/{run_id}/output-deliveries/retry``.

        Args:
            run_id (UUID): The run.
            output_id (UUID): The agent output whose deliveries to retry.

        Returns:
            OutputDeliveryRetryResponse: How many deliveries were queued again.
        """
        response = self._parent._request(
            "POST",
            f"/api/runs/{run_id}/output-deliveries/retry",
            json_body=_body(output_id=output_id),
        )
        return OutputDeliveryRetryResponse.model_validate(response.json())
