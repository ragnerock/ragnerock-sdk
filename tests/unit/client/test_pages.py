"""Tests for ``client.pages``: source maps and previews."""

from __future__ import annotations

import base64
import uuid
from typing import Any

import pytest

from ragnerock.client import PagePreviewUnavailableReason, RagnerockClient
from ragnerock.errors import NotFoundError
from tests.unit.client.conftest import last_params, last_request, url

PAGE_ID = uuid.UUID("00000000-0000-4000-8000-000000000f01")


class TestSourceMap:
    def test_parses_the_spans(self, client: RagnerockClient, httpx_mock: Any) -> None:
        httpx_mock.add_response(
            method="GET",
            url=url(f"/api/pages/{PAGE_ID}/source-map"),
            json={
                "version": 1,
                "markdown_sha256": "ab" * 32,
                "spans": [
                    {"start": 0, "end": 7, "tag": "td", "index": 3, "text": "Revenue"},
                    {"start": 10, "end": 14, "tag": "td", "index": 4, "text": "94.9"},
                ],
            },
        )

        source_map = client.pages.source_map(PAGE_ID)

        assert source_map.version == 1
        cell = next(s for s in source_map.spans if s.text == "94.9")
        assert (cell.tag, cell.index, cell.start, cell.end) == ("td", 4, 10, 14)

    def test_a_page_without_a_map_is_not_found(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="GET",
            url=url(f"/api/pages/{PAGE_ID}/source-map"),
            status_code=404,
            json={"detail": "This page has no source map"},
        )

        with pytest.raises(NotFoundError):
            client.pages.source_map(PAGE_ID)


class TestPreview:
    def test_sends_the_width_and_parses_words_and_image(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        png = base64.b64encode(b"\x89PNG...").decode()
        httpx_mock.add_response(
            method="GET",
            json={
                "has_text_layer": True,
                "words": [
                    {"text": "Revenue", "x0": 0.1, "y0": 0.2, "x1": 0.2, "y1": 0.22}
                ],
                "image": {
                    "media_type": "image/png",
                    "width_px": 800,
                    "height_px": 1035,
                    "data_base64": png,
                },
                "unavailable_reason": None,
            },
        )

        preview = client.pages.preview(PAGE_ID, width=800)

        assert last_request(httpx_mock).url.path == f"/api/pages/{PAGE_ID}/preview"
        assert last_params(httpx_mock) == {"width": "800", "include_image": "true"}
        assert preview.words[0].text == "Revenue"
        assert preview.image is not None
        assert base64.b64decode(preview.image.data_base64) == b"\x89PNG..."

    def test_words_alone(self, client: RagnerockClient, httpx_mock: Any) -> None:
        httpx_mock.add_response(
            method="GET",
            json={
                "has_text_layer": True,
                "words": [],
                "image": None,
                "unavailable_reason": None,
            },
        )

        preview = client.pages.preview(PAGE_ID, include_image=False)

        assert last_params(httpx_mock)["include_image"] == "false"
        assert preview.image is None

    def test_a_page_with_no_preview_says_why(
        self, client: RagnerockClient, httpx_mock: Any
    ) -> None:
        httpx_mock.add_response(
            method="GET",
            json={
                "has_text_layer": False,
                "words": [],
                "image": None,
                "unavailable_reason": "not_pdf",
            },
        )

        preview = client.pages.preview(PAGE_ID)

        assert preview.unavailable_reason is PagePreviewUnavailableReason.NOT_PDF
