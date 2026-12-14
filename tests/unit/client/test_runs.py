"""Tests for ``client.runs``: creation modes, manifests, and output deliveries."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from ragnerock.client import RagnerockClient
from ragnerock.errors import RagnerockError
from tests.unit.client.conftest import (
    PROJECT_ID,
    last_json,
    last_params,
    last_request,
    url,
)

RUN_ID = uuid.UUID("00000000-0000-4000-8000-000000000801")
PROVENANCE_ID = uuid.UUID("00000000-0000-4000-8000-000000000802")
DOC_ID = uuid.UUID("00000000-0000-4000-8000-000000000101")
DOC_2 = uuid.UUID("00000000-0000-4000-8000-000000000102")
AGENT_ID = uuid.UUID("00000000-0000-4000-8000-000000000701")
NODE_ID = uuid.UUID("00000000-0000-4000-8000-000000000702")
INPUT_ID = uuid.UUID("00000000-0000-4000-8000-000000000703")
OUTPUT_ID = uuid.UUID("00000000-0000-4000-8000-000000000a01")
GROUP_ID = uuid.UUID("00000000-0000-4000-8000-000000000b01")


def _run(**overrides: Any) -> dict[str, Any]:
    """A run response body."""
    payload: dict[str, Any] = {
        "id": str(RUN_ID),
        "document_id": str(DOC_ID),
        "start_time": "2026-04-16T12:00:00Z",
        "end_time": None,
        "status": 2,
        "status_message": None,
        "kind": 2,
        "should_parse": True,
        "capture_execution_log": False,
        "n_tokens": None,
        "n_pages": None,
        "n_mb": None,
        "phase": "annotation",
        "current_stage_name": "Topics",
        "agent_ids": [str(AGENT_ID)],
        "provenance": {
            "id": str(PROVENANCE_ID),
            "trigger": "manual",
            "status": 2,
            "pins": [],
        },
    }
    payload.update(overrides)
    return payload


class TestListAndGet:
    def test_list_sends_scope_and_filter(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="GET",
            url=url(
                f"/api/runs/?project_id={PROJECT_ID}&status_filter=1%2C2&skip=0&limit=50"
            ),
            json={
                "runs": [_run(document_name="report.pdf")],
                "total": 1,
                "skip": 0,
                "limit": 50,
            },
        )

        result = client.runs.list(project_id=uuid.UUID(PROJECT_ID), status_filter="1,2")

        assert result.runs[0].document_name == "report.pdf"

    def test_list_finds_runs_by_key_and_agent(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        agent_2 = uuid.UUID("00000000-0000-4000-8000-000000000704")
        httpx_mock.add_response(
            method="GET",
            json={
                "runs": [
                    _run(
                        display_name="Flash on 0000320193-26-000101",
                        provenance_id=str(PROVENANCE_ID),
                        run_batch_id=None,
                    )
                ],
                "total": 1,
                "skip": 0,
                "limit": 200,
                "batches": [],
            },
        )

        # The project id may be positional, as the guides write it.
        result = client.runs.list(
            uuid.UUID(PROJECT_ID),
            client_key="0000320193-26-000101:v1",
            group_id=GROUP_ID,
            agent_ids=[AGENT_ID, agent_2],
            limit=200,
        )

        assert last_params(httpx_mock) == {
            "project_id": PROJECT_ID,
            "client_key": "0000320193-26-000101:v1",
            "group_id": str(GROUP_ID),
            "agent_ids": f"{AGENT_ID},{agent_2}",
            "skip": "0",
            "limit": "200",
        }
        [run] = result.runs
        assert run.display_name == "Flash on 0000320193-26-000101"
        assert run.provenance_id == PROVENANCE_ID
        assert run.run_batch_id is None
        assert result.batches == []

    def test_list_parses_folder_runs(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        batch_id = uuid.UUID("00000000-0000-4000-8000-000000000c01")
        httpx_mock.add_response(
            method="GET",
            json={
                "runs": [],
                "total": 1,
                "skip": 0,
                "limit": 50,
                "batches": [
                    {
                        "id": str(batch_id),
                        "project_id": PROJECT_ID,
                        "agent_id": str(AGENT_ID),
                        "agent_name": "Flash",
                        "folder_id": None,
                        "folder_name": None,
                        "created_at": "2026-04-16T12:00:00Z",
                        "run_count": 3,
                        "statuses": {"succeeded": 3},
                    }
                ],
            },
        )

        result = client.runs.list(project_id=uuid.UUID(PROJECT_ID))

        [batch] = result.batches
        assert batch.id == batch_id
        assert batch.run_count == 3
        assert batch.created_at == datetime(2026, 4, 16, 12, tzinfo=UTC)

    def test_get_parses_commonly_read_fields(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="GET", url=url(f"/api/runs/{RUN_ID}"), json=_run()
        )

        run = client.runs.get(RUN_ID)

        assert run.id == RUN_ID
        assert run.status == 2
        assert run.document_id == DOC_ID
        assert run.phase == "annotation"
        assert run.kind == 2
        assert run.agent_ids == [AGENT_ID]
        assert run.start_time == datetime(2026, 4, 16, 12, tzinfo=UTC)
        assert run.end_time is None
        assert run.provenance is not None and run.provenance["id"] == str(PROVENANCE_ID)


class TestCreate:
    def test_fan_out_mode(self, client: RagnerockClient, httpx_mock: Any) -> None:
        httpx_mock.add_response(
            method="POST",
            url=url("/api/runs/"),
            json={"run_ids": [str(RUN_ID)]},
        )

        result = client.runs.create(document_ids=[DOC_ID], agent_ids=[AGENT_ID])

        assert last_json(httpx_mock) == {
            "document_ids": [str(DOC_ID)],
            "agent_ids": [str(AGENT_ID)],
            "capture_execution_log": False,
        }
        assert result.run_ids == [RUN_ID]
        assert result.provenance_ids == []

    def test_empty_memory_list_is_sent_not_dropped(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="POST", url=url("/api/runs/"), json={"run_ids": [str(RUN_ID)]}
        )

        client.runs.create(
            document_ids=[DOC_ID],
            agent_ids=[AGENT_ID],
            recreate_memory_document_ids=[],
        )

        # ``[]`` means "recreate memory for no document", unlike ``None``.
        assert last_json(httpx_mock)["recreate_memory_document_ids"] == []

    def test_explicit_mode(self, client: RagnerockClient, httpx_mock: Any) -> None:
        httpx_mock.add_response(
            method="POST",
            url=url("/api/runs/"),
            json={"run_ids": [str(RUN_ID)], "provenance_ids": [str(PROVENANCE_ID)]},
        )

        result = client.runs.create(
            agent_id=AGENT_ID,
            runs=[
                {"inputs": {"report": DOC_ID, "params": {"k": 1}}, "client_key": "a"}
            ],
            group_id=GROUP_ID,
            capture_execution_log=True,
        )

        body = last_json(httpx_mock)
        assert body == {
            "agent_id": str(AGENT_ID),
            "runs": [
                {
                    "inputs": {"report": str(DOC_ID), "params": {"k": 1}},
                    "client_key": "a",
                }
            ],
            "group_id": str(GROUP_ID),
            "capture_execution_log": True,
        }
        # Explicit mode only: the fan-out fields stay unset.
        assert "document_ids" not in body
        assert "agent_ids" not in body
        # ``run_ids`` are the runs; ``provenance_ids`` are what each pinned.
        assert result.run_ids == [RUN_ID]
        assert result.provenance_ids == [PROVENANCE_ID]

    def test_mixed_modes_surface_the_server_error(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="POST",
            url=url("/api/runs/"),
            status_code=400,
            json={"detail": "Cannot mix fan-out and explicit fields"},
        )

        with pytest.raises(RagnerockError) as exc_info:
            client.runs.create(
                document_ids=[DOC_ID], agent_id=AGENT_ID, runs=[{"inputs": {}}]
            )
        assert exc_info.value.status_code == 400


class TestRunAllIngest:
    def test_posts_agent_and_input(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="POST",
            url=url("/api/runs/ingest-run-all"),
            json={"run_ids": [str(RUN_ID)], "provenance_ids": [str(PROVENANCE_ID)]},
        )

        result = client.runs.run_all_ingest(agent_id=AGENT_ID, input_id=INPUT_ID)

        assert last_json(httpx_mock) == {
            "agent_id": str(AGENT_ID),
            "input_id": str(INPUT_ID),
            "capture_execution_log": False,
        }
        assert result.run_ids == [RUN_ID]
        assert result.provenance_ids == [PROVENANCE_ID]


class TestLifecycleActions:
    def test_cancel(self, client: RagnerockClient, httpx_mock: Any) -> None:
        httpx_mock.add_response(
            method="POST",
            url=url(f"/api/runs/{RUN_ID}/cancel"),
            json={"run_id": str(RUN_ID), "status": "cancelled"},
        )

        assert client.runs.cancel(RUN_ID).status == "cancelled"

    def test_retry(self, client: RagnerockClient, httpx_mock: Any) -> None:
        httpx_mock.add_response(
            method="POST",
            url=url(f"/api/runs/{RUN_ID}/retry"),
            json={"run_id": str(RUN_ID), "status": "retrying"},
        )

        assert client.runs.retry(RUN_ID).run_id == RUN_ID

    def test_rerun_creates_a_new_run(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        new_run = uuid.UUID("00000000-0000-4000-8000-000000000811")
        new_provenance = uuid.UUID("00000000-0000-4000-8000-000000000812")
        httpx_mock.add_response(
            method="POST",
            url=url(f"/api/runs/{RUN_ID}/rerun"),
            json={"run_ids": [str(new_run)], "provenance_ids": [str(new_provenance)]},
        )

        result = client.runs.rerun(RUN_ID)

        assert last_request(httpx_mock).content == b""
        assert result.run_ids == [new_run]
        assert result.provenance_ids == [new_provenance]

    def test_rerun_of_an_unfinished_run_surfaces_the_error(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="POST",
            url=url(f"/api/runs/{RUN_ID}/rerun"),
            status_code=409,
            json={"detail": "Only a succeeded run can be re-run"},
        )

        with pytest.raises(RagnerockError) as exc_info:
            client.runs.rerun(RUN_ID)
        assert exc_info.value.status_code == 409


class TestOutputDeliveries:
    def test_lists_groups_and_deliveries(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        delivery_id = "00000000-0000-4000-8000-000000000a11"
        httpx_mock.add_response(
            method="GET",
            url=url(f"/api/runs/{RUN_ID}/output-deliveries"),
            json={
                "groups": [
                    {
                        "output_id": str(OUTPUT_ID),
                        "output_name": "Weekly email",
                        "kind": "email",
                        "status_counts": {"failed": 1, "succeeded": 2},
                        "notifications_sent": 0,
                        "deliveries": [
                            {
                                "id": delivery_id,
                                "output_id": str(OUTPUT_ID),
                                "provenance_id": str(PROVENANCE_ID),
                                "run_id": str(RUN_ID),
                                "kind": "email",
                                "status": "failed",
                                "reason": "send_rejected",
                                "detail": "Recipient refused",
                                "target_scope": 1,
                                "target_id": str(DOC_ID),
                                "iteration_index": 0,
                                "created_at": "2026-05-01T00:00:00Z",
                                "updated_at": "2026-05-01T00:00:00Z",
                                "sends": [],
                            }
                        ],
                        "truncated": False,
                    }
                ]
            },
        )

        result = client.runs.output_deliveries(RUN_ID)

        group = result.groups[0]
        assert group.output_id == OUTPUT_ID
        assert group.status_counts == {"failed": 1, "succeeded": 2}
        delivery = group.deliveries[0]
        assert delivery.id == uuid.UUID(delivery_id)
        assert delivery.status == "failed"
        assert delivery.reason == "send_rejected"

    def test_empty_run(self, client: RagnerockClient, httpx_mock: Any) -> None:
        httpx_mock.add_response(
            method="GET", url=url(f"/api/runs/{RUN_ID}/output-deliveries"), json={}
        )

        assert client.runs.output_deliveries(RUN_ID).groups == []

    def test_retry_posts_the_output(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="POST",
            url=url(f"/api/runs/{RUN_ID}/output-deliveries/retry"),
            json={"retried": 3},
        )

        result = client.runs.retry_output_deliveries(RUN_ID, output_id=OUTPUT_ID)

        assert last_json(httpx_mock) == {"output_id": str(OUTPUT_ID)}
        assert result.retried == 3


class FakeApi:
    """Serves the requests the manifest flow makes.

    One agent (with a ``report`` file input and a ``params`` value input), a
    paginated document listing, and the run-creation endpoint.
    """

    def __init__(
        self, documents: list[tuple[str, uuid.UUID]], page_size: int = 100
    ) -> None:
        self.documents = documents
        self.page_size = page_size
        self.run_requests: list[dict[str, Any]] = []
        self.list_calls: list[dict[str, str]] = []
        self.agent_gets = 0
        self.fail_run_request: int | None = None
        self.run_ids: list[str] = []
        self.provenance_ids: list[str] = []

    def _agent(self) -> dict[str, Any]:
        return {
            "id": str(AGENT_ID),
            "project_id": PROJECT_ID,
            "name": "triage",
            "inputs": [
                {"id": str(uuid.uuid4()), "name": "report", "type": "file"},
                {"id": str(uuid.uuid4()), "name": "params", "type": "value"},
            ],
        }

    def _document_page(self, skip: int, limit: int) -> dict[str, Any]:
        page = self.documents[skip : skip + min(limit, self.page_size)]
        return {
            "documents": [
                {"id": str(doc_id), "project_id": PROJECT_ID, "name": name}
                for name, doc_id in page
            ],
            "total": len(self.documents),
            "skip": skip,
            "limit": limit,
        }

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "GET" and path == f"/api/agents/{AGENT_ID}":
            self.agent_gets += 1
            return httpx.Response(200, json=self._agent())
        if request.method == "GET" and path == "/api/documents/":
            params = dict(request.url.params)
            self.list_calls.append(params)
            page = self._document_page(int(params["skip"]), int(params["limit"]))
            return httpx.Response(200, json=page)
        if request.method == "POST" and path == "/api/runs/":
            body = json.loads(request.content)
            self.run_requests.append(body)
            if self.fail_run_request == len(self.run_requests):
                return httpx.Response(500, json={"detail": "Server error"})
            count = len(body["runs"])
            run_ids = [str(uuid.uuid4()) for _ in range(count)]
            provenance_ids = [str(uuid.uuid4()) for _ in range(count)]
            self.run_ids.extend(run_ids)
            self.provenance_ids.extend(provenance_ids)
            return httpx.Response(
                200, json={"run_ids": run_ids, "provenance_ids": provenance_ids}
            )
        raise AssertionError(f"unexpected request {request.method} {path}")


class TestCreateFromManifest:
    def test_rows_chunked_under_one_group_with_ordered_ids(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        fake = FakeApi(documents=[])
        httpx_mock.add_callback(fake, is_reusable=True)
        doc_ids = [uuid.uuid4() for _ in range(5)]
        rows = [{"inputs": {"report": str(d)}} for d in doc_ids]

        result = client.runs.create_from_manifest(
            agent_id=AGENT_ID,
            manifest=rows,
            chunk_size=2,
            capture_execution_log=True,
        )

        assert [len(r["runs"]) for r in fake.run_requests] == [2, 2, 1]
        group_ids = {r["group_id"] for r in fake.run_requests}
        assert len(group_ids) == 1
        assert all(r["agent_id"] == str(AGENT_ID) for r in fake.run_requests)
        assert all(r["capture_execution_log"] is True for r in fake.run_requests)
        sent = [run for r in fake.run_requests for run in r["runs"]]
        assert [run["client_key"] for run in sent] == [f"row-{i}" for i in range(5)]
        assert [run["inputs"]["report"] for run in sent] == [str(d) for d in doc_ids]
        assert [str(i) for i in result.run_ids] == fake.run_ids
        assert [str(i) for i in result.provenance_ids] == fake.provenance_ids
        assert len(result.run_ids) == 5
        # Id bindings never trigger a document-name lookup.
        assert fake.list_calls == []
        assert fake.agent_gets == 1

    def test_document_names_resolved_across_pages(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        documents = [(f"doc-{i}.pdf", uuid.uuid4()) for i in range(3)]
        fake = FakeApi(documents=documents, page_size=2)
        httpx_mock.add_callback(fake, is_reusable=True)
        rows = [
            {"inputs": {"report": "doc-2.pdf", "params": "free text"}},
            {"inputs": {"report": "doc-0.pdf"}},
        ]

        client.runs.create_from_manifest(agent_id=AGENT_ID, manifest=rows)

        runs = fake.run_requests[0]["runs"]
        assert runs[0]["inputs"]["report"] == str(documents[2][1])
        # Value inputs pass through untouched, even when not a UUID.
        assert runs[0]["inputs"]["params"] == "free text"
        assert runs[1]["inputs"]["report"] == str(documents[0][1])
        assert [c["skip"] for c in fake.list_calls] == ["0", "2"]
        assert all(c["project_ids"] == PROJECT_ID for c in fake.list_calls)

    def test_unknown_document_name_rejected_before_submission(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        fake = FakeApi(documents=[("a.pdf", uuid.uuid4())])
        httpx_mock.add_callback(fake, is_reusable=True)

        with pytest.raises(ValueError, match=r"unknown document 'missing\.pdf'"):
            client.runs.create_from_manifest(
                agent_id=AGENT_ID,
                manifest=[{"inputs": {"report": "missing.pdf"}}],
            )
        assert fake.run_requests == []

    def test_ambiguous_document_name_rejected(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        fake = FakeApi(documents=[("dup.pdf", DOC_ID), ("dup.pdf", DOC_2)])
        httpx_mock.add_callback(fake, is_reusable=True)

        with pytest.raises(ValueError, match=r"unknown document 'dup\.pdf'"):
            client.runs.create_from_manifest(
                agent_id=AGENT_ID, manifest=[{"inputs": {"report": "dup.pdf"}}]
            )
        assert fake.run_requests == []

    @pytest.mark.parametrize("layout", ["jsonl", "array"])
    def test_manifest_file_formats(
        self,
        client: RagnerockClient,
        httpx_mock: Any,
        tmp_path: Path,
        layout: str,
    ) -> None:
        fake = FakeApi(documents=[])
        httpx_mock.add_callback(fake, is_reusable=True)
        rows = [{"inputs": {"report": str(uuid.uuid4())}} for _ in range(2)]
        manifest = tmp_path / "manifest.jsonl"
        if layout == "jsonl":
            manifest.write_text("\n".join(json.dumps(r) for r in rows) + "\n\n")
        else:
            manifest.write_text(json.dumps(rows))

        result = client.runs.create_from_manifest(agent_id=AGENT_ID, manifest=manifest)

        assert [run["inputs"] for run in fake.run_requests[0]["runs"]] == [
            r["inputs"] for r in rows
        ]
        assert len(result.run_ids) == 2

    def test_chunk_failure_propagates(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        fake = FakeApi(documents=[])
        fake.fail_run_request = 2
        httpx_mock.add_callback(fake, is_reusable=True)
        rows = [{"inputs": {"report": str(uuid.uuid4())}} for _ in range(4)]

        with pytest.raises(RagnerockError) as exc_info:
            client.runs.create_from_manifest(
                agent_id=AGENT_ID, manifest=rows, chunk_size=2
            )
        assert exc_info.value.status_code == 500
        assert len(fake.run_requests) == 2

    def test_rejects_non_positive_chunk_size(self, client: RagnerockClient) -> None:
        with pytest.raises(ValueError, match="chunk_size"):
            client.runs.create_from_manifest(
                agent_id=AGENT_ID, manifest=[], chunk_size=0
            )


def test_list_drops_unset_status_filter(
    client: RagnerockClient, httpx_mock: Any
) -> None:
    """An unset status filter is left out of the query string."""
    httpx_mock.add_response(
        method="GET",
        url=url(f"/api/runs/?project_id={PROJECT_ID}&skip=0&limit=50"),
        json={"runs": [], "total": 0, "skip": 0, "limit": 50},
    )

    client.runs.list(project_id=uuid.UUID(PROJECT_ID))

    assert last_request(httpx_mock).method == "GET"
    assert "status_filter" not in last_params(httpx_mock)


class TestRerunLineage:
    RERUN_ID = uuid.UUID("00000000-0000-4000-8000-000000000803")

    def test_a_fetched_run_names_its_lineage(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        original = uuid.UUID("00000000-0000-4000-8000-000000000804")
        httpx_mock.add_response(
            method="GET",
            url=url(f"/api/runs/{RUN_ID}"),
            json=_run(
                provenance={
                    "id": str(PROVENANCE_ID),
                    "trigger": "manual",
                    "status": 2,
                    "pins": [],
                    "rerun_of_run_id": str(original),
                    "newest_rerun_id": str(self.RERUN_ID),
                }
            ),
        )

        run = client.runs.get(RUN_ID)

        assert run.rerun_of_run_id == original
        assert run.newest_rerun_id == self.RERUN_ID

    def test_a_server_without_lineage_reads_as_none(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="GET", url=url(f"/api/runs/{RUN_ID}"), json=_run()
        )

        run = client.runs.get(RUN_ID)

        assert (run.rerun_of_run_id, run.newest_rerun_id) == (None, None)

    def test_newest_rerun_follows_to_the_rerun(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        lineage = {"id": str(PROVENANCE_ID), "trigger": "manual", "status": 2}
        httpx_mock.add_response(
            method="GET",
            url=url(f"/api/runs/{RUN_ID}"),
            json=_run(provenance={**lineage, "newest_rerun_id": str(self.RERUN_ID)}),
        )
        httpx_mock.add_response(
            method="GET",
            url=url(f"/api/runs/{self.RERUN_ID}"),
            json=_run(
                id=str(self.RERUN_ID),
                provenance={**lineage, "rerun_of_run_id": str(RUN_ID)},
            ),
        )

        newest = client.runs.newest_rerun(RUN_ID)

        assert newest.id == self.RERUN_ID

    def test_newest_rerun_of_a_run_nobody_reran_is_the_run(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="GET", url=url(f"/api/runs/{RUN_ID}"), json=_run()
        )

        assert client.runs.newest_rerun(RUN_ID).id == RUN_ID


class TestRerunFromNode:
    def test_posts_the_node_and_parses_the_new_run(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        new_run = uuid.UUID("00000000-0000-4000-8000-000000000803")
        httpx_mock.add_response(
            method="POST",
            url=url(f"/api/runs/{RUN_ID}/rerun-from-node"),
            json={"run_ids": [str(new_run)], "provenance_ids": [str(PROVENANCE_ID)]},
        )

        result = client.runs.rerun_from_node(RUN_ID, NODE_ID)

        assert last_json(httpx_mock) == {
            "from_node_id": str(NODE_ID),
            "overwrite_edits": False,
        }
        assert result.run_ids == [new_run]
        assert result.provenance_ids == [PROVENANCE_ID]

    def test_overwrite_edits_is_sent(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="POST",
            url=url(f"/api/runs/{RUN_ID}/rerun-from-node"),
            json={"run_ids": [str(RUN_ID)]},
        )

        client.runs.rerun_from_node(RUN_ID, NODE_ID, overwrite_edits=True)

        assert last_json(httpx_mock)["overwrite_edits"] is True

    def test_a_refused_rerun_raises(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="POST",
            url=url(f"/api/runs/{RUN_ID}/rerun-from-node"),
            status_code=409,
            json={"detail": "Only a finished run can be rerun from a node"},
        )

        with pytest.raises(RagnerockError) as exc_info:
            client.runs.rerun_from_node(RUN_ID, NODE_ID)

        assert exc_info.value.status_code == 409


class TestForceRefreshIsDeprecated:
    @pytest.mark.parametrize(
        "kwargs",
        [{"force_refresh": True}, {"force_refresh_node_ids": [NODE_ID]}],
    )
    def test_asking_for_a_refresh_raises_before_sending(
        self, client: RagnerockClient, httpx_mock: Any, kwargs: dict[str, Any]
    ) -> None:
        with pytest.raises(ValueError, match="rerun_from_node"):
            client.runs.create(document_ids=[DOC_ID], agent_ids=[AGENT_ID], **kwargs)

        assert httpx_mock.get_requests() == []

    @pytest.mark.parametrize(
        "kwargs",
        [{"force_refresh": False}, {"force_refresh_node_ids": []}],
    )
    def test_a_falsy_value_warns_and_is_not_sent(
        self, client: RagnerockClient, httpx_mock: Any, kwargs: dict[str, Any]
    ) -> None:
        httpx_mock.add_response(
            method="POST", url=url("/api/runs/"), json={"run_ids": [str(RUN_ID)]}
        )

        with pytest.warns(DeprecationWarning, match="4.0"):
            client.runs.create(document_ids=[DOC_ID], agent_ids=[AGENT_ID], **kwargs)

        body = last_json(httpx_mock)
        assert "force_refresh" not in body
        assert "force_refresh_node_ids" not in body
