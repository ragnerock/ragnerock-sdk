"""Tests for ``client.reviews``: queues, items across queues, and decisions."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

from ragnerock.client import (
    RagnerockClient,
    ReviewDecision,
    ReviewItemStatus,
    ReviewPriority,
    ReviewQueueKind,
    ReviewReason,
)
from ragnerock.errors import RagnerockError
from tests.unit.client.conftest import (
    PROJECT_ID,
    last_json,
    last_params,
    last_request,
    url,
)

AGENT_ID = uuid.UUID("00000000-0000-4000-8000-000000000701")
TASK_ID = uuid.UUID("00000000-0000-4000-8000-000000000301")
ITEM_ID = uuid.UUID("00000000-0000-4000-8000-000000000e01")
ANNOTATION_ID = uuid.UUID("00000000-0000-4000-8000-000000000e02")
RUN_ID = uuid.UUID("00000000-0000-4000-8000-000000000801")
PROVENANCE_ID = uuid.UUID("00000000-0000-4000-8000-000000000802")
GROUP_ID = uuid.UUID("00000000-0000-4000-8000-000000000b01")


def _item(**overrides: Any) -> dict[str, Any]:
    """A review item response body."""
    payload: dict[str, Any] = {
        "id": str(ITEM_ID),
        "agent_id": str(AGENT_ID),
        "task_id": str(TASK_ID),
        "result_task_id": str(TASK_ID),
        "status": "pending",
        "reason": "rule",
        "priority": "high",
        "due_at": "2026-12-09T21:45:00Z",
        "reason_detail": "Revenue doesn't tie to the segment total",
        "annotation_id": str(ANNOTATION_ID),
        "document_id": None,
        "target_id": None,
        "run_id": str(RUN_ID),
        "provenance_id": str(PROVENANCE_ID),
        "created_at": "2026-12-09T21:00:00Z",
        "values": {"concept": "Revenue", "value": "94.9"},
        "compared": [{"label": "Segment total", "value": 94.8}],
        "endpoint_request": None,
        "other_holders": [{"queue": "Flash · Headline", "status": "pending"}],
    }
    payload.update(overrides)
    return payload


def _page(*items: dict[str, Any]) -> dict[str, Any]:
    return {"items": list(items), "total": len(items), "reviewed": 0}


class TestQueues:
    def test_parses_the_bare_list(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="GET",
            json=[
                {
                    "agent_id": str(AGENT_ID),
                    "task_id": str(TASK_ID),
                    "agent_name": "Flash",
                    "task_name": "Facts",
                    "name": "Flash · Facts",
                    "kind": "task",
                    "result_task_id": str(TASK_ID),
                    "result_task_name": "Facts",
                    "holds_back": False,
                    "stats": {
                        "sent": 10,
                        "pending": 2,
                        "accepted": 6,
                        "edited": 1,
                        "rejected": 0,
                        "waived": 1,
                        "spot_check_misses": [
                            {
                                "check_id": "c1",
                                "check": "Ties out",
                                "checked": 4,
                                "missed": 1,
                                "low": 0.05,
                                "high": 0.7,
                            }
                        ],
                        "spot_check_rate": {
                            "checked": 4,
                            "missed": 1,
                            "low": 0.05,
                            "high": 0.7,
                        },
                    },
                }
            ],
        )
        since = datetime(2026, 12, 8, tzinfo=UTC)

        [queue] = client.reviews.queues(uuid.UUID(PROJECT_ID), decided_since=since)

        assert last_request(httpx_mock).url.path == (
            f"/api/projects/{PROJECT_ID}/review-queues"
        )
        assert last_params(httpx_mock) == {"decided_since": since.isoformat()}
        assert queue.kind is ReviewQueueKind.TASK
        assert queue.holds_back is False
        assert queue.stats.waived == 1
        assert queue.stats.spot_check_misses[0].check == "Ties out"
        assert queue.stats.spot_check_rate is not None
        assert queue.stats.spot_check_rate.high == 0.7

    def test_a_naive_time_is_refused_before_sending(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        with pytest.raises(ValueError, match="decided_until must be timezone-aware"):
            client.reviews.queues(
                uuid.UUID(PROJECT_ID), decided_until=datetime(2026, 12, 8)
            )

        assert httpx_mock.get_requests() == []


class TestPending:
    def test_sends_each_provenance_as_a_repeated_parameter(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        other = uuid.UUID("00000000-0000-4000-8000-000000000803")
        httpx_mock.add_response(
            method="GET",
            json={"tasks": {str(TASK_ID): 2}, "schemas": {}, "queues": {}},
        )

        counts = client.reviews.pending(
            uuid.UUID(PROJECT_ID), provenance_ids=[PROVENANCE_ID, other]
        )

        request = last_request(httpx_mock)
        assert request.url.path == f"/api/projects/{PROJECT_ID}/review-queues/pending"
        assert request.url.params.get_list("provenance_id") == [
            str(PROVENANCE_ID),
            str(other),
        ]
        assert counts.tasks == {TASK_ID: 2}


class TestItems:
    def test_filters_one_queue_and_parses_items(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(method="GET", json=_page(_item()))

        page = client.reviews.items(
            uuid.UUID(PROJECT_ID),
            AGENT_ID,
            TASK_ID,
            status=ReviewItemStatus.PENDING,
            reason=ReviewReason.RULE,
            provenance_id=PROVENANCE_ID,
            limit=200,
        )

        assert last_request(httpx_mock).url.path == (
            f"/api/projects/{PROJECT_ID}/review-queues/{AGENT_ID}/{TASK_ID}/items"
        )
        assert last_params(httpx_mock) == {
            "status": "pending",
            "reason": "rule",
            "provenance_id": str(PROVENANCE_ID),
            "offset": "0",
            "limit": "200",
        }
        [item] = page.items
        assert item.status is ReviewItemStatus.PENDING
        assert item.reason is ReviewReason.RULE
        assert item.priority is ReviewPriority.HIGH
        assert item.due_at == datetime(2026, 12, 9, 21, 45, tzinfo=UTC)
        assert item.values == {"concept": "Revenue", "value": "94.9"}
        assert item.compared[0].label == "Segment total"
        assert item.other_holders[0].queue == "Flash · Headline"


class TestDue:
    def test_defaults_to_pending_and_sends_filters(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(method="GET", json=_page(_item()))
        started = datetime(2026, 12, 9, 16, tzinfo=timezone(timedelta(hours=-5)))

        client.reviews.due(
            uuid.UUID(PROJECT_ID),
            group_id=GROUP_ID,
            client_key="0000320193-26-000101:v1",
            started_after=started,
            priority="high",
        )

        assert last_request(httpx_mock).url.path == (
            f"/api/projects/{PROJECT_ID}/review-items"
        )
        assert last_params(httpx_mock) == {
            "status": "pending",
            "group_id": str(GROUP_ID),
            "client_key": "0000320193-26-000101:v1",
            "started_after": started.isoformat(),
            "priority": "high",
            "offset": "0",
            "limit": "50",
        }


class TestDecide:
    def test_accept_sends_only_the_decision(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="POST",
            url=url(f"/api/review-items/{ITEM_ID}/decision"),
            json=_item(status="accepted"),
        )

        item = client.reviews.decide(ITEM_ID, ReviewDecision.ACCEPT)

        assert last_json(httpx_mock) == {"decision": "accept"}
        assert item.status is ReviewItemStatus.ACCEPTED

    def test_edit_sends_the_values(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="POST",
            url=url(f"/api/review-items/{ITEM_ID}/decision"),
            json=_item(status="edited"),
        )

        client.reviews.decide(
            ITEM_ID, "edit", values={"value": "94.8"}, note="Typo in the release"
        )

        assert last_json(httpx_mock) == {
            "decision": "edit",
            "values": {"value": "94.8"},
            "note": "Typo in the release",
        }

    def test_waive_sends_its_note(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="POST",
            url=url(f"/api/review-items/{ITEM_ID}/decision"),
            json=_item(status="waived", note="Rounding in the release"),
        )

        item = client.reviews.decide(
            ITEM_ID, ReviewDecision.WAIVE, note="Rounding in the release"
        )

        assert last_json(httpx_mock) == {
            "decision": "waive",
            "note": "Rounding in the release",
        }
        assert item.status is ReviewItemStatus.WAIVED

    @pytest.mark.parametrize(
        ("decision", "kwargs", "message"),
        [
            (ReviewDecision.WAIVE, {}, "a waiver needs a note"),
            (ReviewDecision.WAIVE, {"note": "   "}, "a waiver needs a note"),
            (ReviewDecision.EDIT, {}, "an edit needs the corrected values"),
            (ReviewDecision.ACCEPT, {"values": {}}, "values apply to an edit"),
        ],
    )
    def test_misfit_arguments_are_refused_before_sending(
        self,
        client: RagnerockClient,
        httpx_mock: Any,
        decision: ReviewDecision,
        kwargs: dict[str, Any],
        message: str,
    ) -> None:
        with pytest.raises(ValueError, match=message):
            client.reviews.decide(ITEM_ID, decision, **kwargs)

        assert httpx_mock.get_requests() == []

    def test_an_unknown_decision_is_refused(self, client: RagnerockClient) -> None:
        with pytest.raises(ValueError):
            client.reviews.decide(ITEM_ID, "approve")

    def test_a_refusal_carries_its_status(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="POST",
            url=url(f"/api/review-items/{ITEM_ID}/decision"),
            status_code=409,
            json={"detail": "This item is already decided"},
        )

        with pytest.raises(RagnerockError) as exc_info:
            client.reviews.decide(ITEM_ID, ReviewDecision.REJECT)

        assert exc_info.value.status_code == 409


def test_save_values_leaves_the_item_pending(
    client: RagnerockClient, httpx_mock: Any
) -> None:
    httpx_mock.add_response(
        method="PUT",
        url=url(f"/api/review-items/{ITEM_ID}/values"),
        json=_item(edited_at="2026-12-09T21:10:00Z"),
    )

    item = client.reviews.save_values(ITEM_ID, {"value": "94.8"})

    assert last_json(httpx_mock) == {"values": {"value": "94.8"}}
    assert item.status is ReviewItemStatus.PENDING
    assert item.edited_at == datetime(2026, 12, 9, 21, 10, tzinfo=UTC)
