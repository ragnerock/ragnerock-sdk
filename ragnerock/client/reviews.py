"""Review queue endpoints (``/api/projects/{id}/review-queues``, ``/api/review-items``)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import TypeAdapter

from ragnerock.client._base import _ApiModel, _body, _Section
from ragnerock.timestamps import UtcDatetime


class ReviewItemStatus(StrEnum):
    """Where an item in a review queue stands."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    EDITED = "edited"
    """Accepted after the reviewer corrected it."""

    REJECTED = "rejected"
    WAIVED = "waived"
    """Accepted as it is although a check or rule failed, with a reason."""


class ReviewReason(StrEnum):
    """Why an item is in a review queue."""

    CHECK = "check"
    """A check set to flag for review flagged it."""

    CONDITION = "condition"
    """Its output met a review queue output's condition."""

    RULE = "rule"
    """A rule set to send to review sent it."""

    SPOT_CHECK = "spot_check"
    """It passed, and was picked for a spot check."""

    FLAG = "flag"
    """A person flagged the value in Results."""

    RERUN_CONFLICT = "rerun_conflict"
    """A rerun kept a person's edit and disagreed with it."""

    JUDGE = "judge"
    """A judge's runs disagreed, and it sends disagreements to review."""


class ReviewDecision(StrEnum):
    """What a reviewer decides about an item."""

    ACCEPT = "accept"
    EDIT = "edit"
    """Correct the values, then accept."""

    REJECT = "reject"
    WAIVE = "waive"
    """Accept as it is although a check or rule failed. Needs a note, and only
    items a check, rule or condition sent can be waived."""


class ReviewPriority(StrEnum):
    """How soon an item should be looked at, among items due at once."""

    HIGH = "high"
    NORMAL = "normal"
    LOW = "low"


class ReviewQueueKind(StrEnum):
    """Whose review queue it is."""

    TASK = "task"
    """A task's own queue: its checks, rules and spot checks send items here."""

    OUTPUT = "output"
    """A review queue output: results linked into it that meet its condition."""


class SpotCheckRate(_ApiModel):
    """How often a reviewer corrected spot-checked items, and how sure that is.

    Attributes:
        checked (int): Decided spot checks.
        missed (int): Of those, the ones the reviewer edited or rejected.
        low (float): The low end of the 95% Wilson interval of
            ``missed / checked``, from 0 to 1.
        high (float): Its high end.
    """

    checked: int
    missed: int
    low: float
    high: float


class SpotCheckMissRate(SpotCheckRate):
    """How often one check passed items a reviewer then corrected.

    Attributes:
        check_id (str | None): The check's stable id; ``None`` for a check
            recorded before checks had one.
        check (str): Its name, as last recorded.
    """

    check_id: str | None = None
    check: str


class ReviewQueueStats(_ApiModel):
    """What a review queue has received and how it went.

    Spot-check rates count the period :meth:`_ReviewsSection.queues` asks for;
    the other numbers are all time.
    """

    sent: int
    pending: int
    accepted: int
    edited: int
    rejected: int
    waived: int = 0
    oldest_pending_at: UtcDatetime = None
    median_review_seconds: float | None = None
    last_run_items: int | None = None
    last_run_sent: int | None = None
    spot_check_misses: list[SpotCheckMissRate] = []
    spot_check_rate: SpotCheckRate | None = None


class ReviewQueueSummary(_ApiModel):
    """One review queue, keyed by its agent and task.

    Attributes:
        task_id (UUID): The task the queue is keyed on: the task itself for a
            task's own queue, the output's own task for an output's.
        result_task_id (UUID): The task whose results the queue holds.
        holds_back (bool): Whether results wait, unpublished, until decided.
    """

    agent_id: UUID
    task_id: UUID
    agent_name: str
    task_name: str
    name: str
    kind: ReviewQueueKind
    output_id: UUID | None = None
    result_task_id: UUID
    result_task_name: str
    holds_back: bool = True
    stats: ReviewQueueStats


class CheckComparedValue(_ApiModel):
    """One value a check compared, as it reported it."""

    label: str
    value: Any = None


class EndpointRequestReview(_ApiModel):
    """An endpoint request's review, as its items show it.

    Attributes:
        pending (int): The request's items still waiting.
        has_webhook (bool): Whether the caller's review webhook is told when
            they're all decided.
    """

    pending: int
    has_webhook: bool


class ReviewHolder(_ApiModel):
    """Another review queue holding the same result, and where it stands there."""

    queue: str
    status: ReviewItemStatus


class ReviewItemResponse(_ApiModel):
    """One item waiting in, or decided in, a review queue.

    Attributes:
        task_id (UUID): The task the item's queue is keyed on.
        result_task_id (UUID): The task whose result the item holds.
        due_at (datetime | None): When it's due; ``None`` when its queue sets
            no due time.
        reason_detail (str | None): The check's message, the critic's
            rationale or the matched condition.
        values (dict[str, Any] | None): The proposed output, field by field.
        compared (list[CheckComparedValue]): What the flagging check compared.
        other_holders (list[ReviewHolder]): Other queues holding the same
            result. It publishes only once every one has approved it.
    """

    id: UUID
    agent_id: UUID
    task_id: UUID
    result_task_id: UUID
    status: ReviewItemStatus
    reason: ReviewReason
    priority: ReviewPriority = ReviewPriority.NORMAL
    due_at: UtcDatetime = None
    reason_detail: str | None = None
    annotation_id: UUID
    document_id: UUID | None = None
    target_id: UUID | None = None
    run_id: UUID
    provenance_id: UUID | None = None
    created_at: UtcDatetime = None
    resolved_at: UtcDatetime = None
    resolved_by_id: UUID | None = None
    note: str | None = None
    edited_at: UtcDatetime = None
    edited_by_id: UUID | None = None
    values: dict[str, Any] | None = None
    compared: list[CheckComparedValue] = []
    endpoint_request: EndpointRequestReview | None = None
    other_holders: list[ReviewHolder] = []


class ReviewItemList(_ApiModel):
    """A page of review items.

    Attributes:
        total (int): Items matching the filters.
        reviewed (int): Of those, how many are decided.
    """

    items: list[ReviewItemResponse]
    total: int
    reviewed: int


class PendingReviewCounts(_ApiModel):
    """How many items wait for review in a project.

    Attributes:
        tasks (dict[UUID, int]): Pending results by the task that wrote them.
        schemas (dict[UUID, int]): Pending results by output schema.
        queues (dict[UUID, int]): Pending items by the task each queue is
            keyed on.
    """

    tasks: dict[UUID, int]
    schemas: dict[UUID, int] = {}
    queues: dict[UUID, int] = {}


_REVIEW_QUEUES: TypeAdapter[list[ReviewQueueSummary]] = TypeAdapter(
    list[ReviewQueueSummary]
)


def _isoformat(value: datetime | None, name: str) -> str | None:
    """Format a timezone-aware datetime for a query parameter.

    Args:
        value (datetime | None): The time, or ``None``.
        name (str): The parameter's name, for the error.

    Returns:
        str | None: The ISO-8601 string, or ``None``.

    Raises:
        ValueError: If ``value`` has no time zone.
    """
    if value is None:
        return None
    if value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value.isoformat()


class _ReviewsSection(_Section):
    """A project's review queues: the items waiting for a person, and decisions.

    Each task with a queue has one, keyed by its agent and task. Deciding an
    item publishes, corrects, waives or rejects its result, and stores the
    decision on the result, where queries can read it (``review_state`` and
    the other review columns).
    """

    def queues(
        self,
        project_id: UUID,
        *,
        decided_since: datetime | None = None,
        decided_until: datetime | None = None,
    ) -> list[ReviewQueueSummary]:
        """List a project's review queues, each with its statistics.

        Calls ``GET /api/projects/{project_id}/review-queues``.

        Args:
            project_id (UUID): The project.
            decided_since (datetime | None): Count only spot checks decided at
                or after this time. Timezone-aware.
            decided_until (datetime | None): Count only spot checks decided
                before this time. Timezone-aware.

        Returns:
            list[ReviewQueueSummary]: The queues, by agent and task.

        Raises:
            ValueError: If a time has no time zone (nothing is sent).
        """
        response = self._parent._request(
            "GET",
            f"/api/projects/{project_id}/review-queues",
            params={
                "decided_since": _isoformat(decided_since, "decided_since"),
                "decided_until": _isoformat(decided_until, "decided_until"),
            },
        )
        return _REVIEW_QUEUES.validate_python(response.json())

    def pending(
        self, project_id: UUID, *, provenance_ids: list[UUID] | None = None
    ) -> PendingReviewCounts:
        """Count the items waiting for review in a project.

        Calls ``GET /api/projects/{project_id}/review-queues/pending``.

        Args:
            project_id (UUID): The project.
            provenance_ids (list[UUID] | None): Only these runs' items (by
                provenance); every run's when ``None``.

        Returns:
            PendingReviewCounts: Pending items by task, schema and queue.
        """
        response = self._parent._request(
            "GET",
            f"/api/projects/{project_id}/review-queues/pending",
            params={"provenance_id": [str(i) for i in provenance_ids or []]},
        )
        return PendingReviewCounts.model_validate(response.json())

    def items(
        self,
        project_id: UUID,
        agent_id: UUID,
        task_id: UUID,
        *,
        status: ReviewItemStatus | str | None = None,
        reason: ReviewReason | str | None = None,
        provenance_id: UUID | None = None,
        annotation_id: UUID | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> ReviewItemList:
        """Page through one queue's items, due soonest first, with their values.

        Calls ``GET /api/projects/{project_id}/review-queues/{agent_id}/{task_id}/items``.

        Args:
            project_id (UUID): The project.
            agent_id (UUID): The queue's agent.
            task_id (UUID): The queue's task.
            status (ReviewItemStatus | str | None): Only items in this state.
            reason (ReviewReason | str | None): Only items here for this
                reason.
            provenance_id (UUID | None): Only one run's items.
            annotation_id (UUID | None): Only one result's items, decided ones
                included.
            offset (int): Items to skip.
            limit (int): Page size; the server accepts at most 200.

        Returns:
            ReviewItemList: The page, with how many items match and how many
            of those are decided.
        """
        response = self._parent._request(
            "GET",
            f"/api/projects/{project_id}/review-queues/{agent_id}/{task_id}/items",
            params={
                "status": status,
                "reason": reason,
                "provenance_id": str(provenance_id)
                if provenance_id is not None
                else None,
                "annotation_id": str(annotation_id)
                if annotation_id is not None
                else None,
                "offset": offset,
                "limit": limit,
            },
        )
        return ReviewItemList.model_validate(response.json())

    def due(
        self,
        project_id: UUID,
        *,
        status: ReviewItemStatus | str = ReviewItemStatus.PENDING,
        agent_id: UUID | None = None,
        group_id: UUID | None = None,
        client_key: str | None = None,
        started_after: datetime | None = None,
        reason: ReviewReason | str | None = None,
        priority: ReviewPriority | str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> ReviewItemList:
        """Page through a project's items across its queues, due soonest first.

        Calls ``GET /api/projects/{project_id}/review-items``. Items due at
        the same time come high priority first, then oldest first. Each item
        names its queue by its agent and task.

        Args:
            project_id (UUID): The project.
            status (ReviewItemStatus | str): Only items in this state; pending
                by default.
            agent_id (UUID | None): Only one agent's queues.
            group_id (UUID | None): Only runs created under this batch key: an
                ``agent_run`` output's runs, or a manifest's.
            client_key (str | None): Only the run with this key in its group,
                such as one filing.
            started_after (datetime | None): Only runs started since then.
                Timezone-aware.
            reason (ReviewReason | str | None): Only items here for this
                reason.
            priority (ReviewPriority | str | None): Only items at this
                priority.
            offset (int): Items to skip.
            limit (int): Page size; the server accepts at most 200.

        Returns:
            ReviewItemList: The page, with how many items match and how many
            of those are decided.

        Raises:
            ValueError: If ``started_after`` has no time zone (nothing is
                sent).
        """
        response = self._parent._request(
            "GET",
            f"/api/projects/{project_id}/review-items",
            params={
                "status": status,
                "agent_id": str(agent_id) if agent_id is not None else None,
                "group_id": str(group_id) if group_id is not None else None,
                "client_key": client_key,
                "started_after": _isoformat(started_after, "started_after"),
                "reason": reason,
                "priority": priority,
                "offset": offset,
                "limit": limit,
            },
        )
        return ReviewItemList.model_validate(response.json())

    def decide(
        self,
        item_id: UUID,
        decision: ReviewDecision | str,
        *,
        values: dict[str, Any] | None = None,
        note: str | None = None,
    ) -> ReviewItemResponse:
        """Decide a waiting item: accept, correct, reject or waive it.

        Calls ``POST /api/review-items/{item_id}/decision``.

        Args:
            item_id (UUID): The item.
            decision (ReviewDecision | str): The decision.
            values (dict[str, Any] | None): The corrected output, field by
                field. Required for an edit, and only for an edit.
            note (str | None): Why, at most 2,000 characters. Required for a
                waiver.

        Returns:
            ReviewItemResponse: The decided item.

        Raises:
            ValueError: If ``values`` or ``note`` doesn't suit the decision
                (nothing is sent).
            RagnerockError: With status 403 if you aren't one of the queue's
                reviewers, 409 if the item is already decided, 410 if a newer
                run replaced its result, or 422 if the item can't be waived or
                the values don't fit the schema.
        """
        decision = ReviewDecision(decision)
        if decision is ReviewDecision.EDIT and values is None:
            raise ValueError("an edit needs the corrected values")
        if decision is not ReviewDecision.EDIT and values is not None:
            raise ValueError(f"values apply to an edit, not to {decision.value}")
        if decision is ReviewDecision.WAIVE and not (note and note.strip()):
            raise ValueError("a waiver needs a note saying why")
        response = self._parent._request(
            "POST",
            f"/api/review-items/{item_id}/decision",
            json_body=_body(decision=decision, values=values, note=note),
        )
        return ReviewItemResponse.model_validate(response.json())

    def save_values(self, item_id: UUID, values: dict[str, Any]) -> ReviewItemResponse:
        """Save a correction to a pending item, and leave it waiting.

        Calls ``PUT /api/review-items/{item_id}/values``. The values are
        written as a revision of the held-back result; accepting the item
        later records it as edited.

        Args:
            item_id (UUID): The item.
            values (dict[str, Any]): The corrected output, field by field.

        Returns:
            ReviewItemResponse: The item, still pending.

        Raises:
            RagnerockError: With status 409 if the item is decided or its
                result already published, 410 if a newer run replaced it, or
                422 if the values don't fit the schema.
        """
        response = self._parent._request(
            "PUT",
            f"/api/review-items/{item_id}/values",
            json_body={"values": values},
        )
        return ReviewItemResponse.model_validate(response.json())
