"""Page endpoints (``/api/pages/...``)."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal
from uuid import UUID

from ragnerock.client._base import _ApiModel, _Section


class PageResponse(_ApiModel):
    """Response payload representing a single extracted document page."""

    id: UUID
    document_id: UUID
    page_number: int


class PageListResponse(_ApiModel):
    """Paginated list response for pages."""

    pages: list[PageResponse]
    total: int
    skip: int
    limit: int


class HtmlSourceSpan(_ApiModel):
    """Where one block of an HTML page's markdown came from.

    The element is ``document.getElementsByTagName(tag)[index]`` on the
    stored page, counted over the whole document.

    Attributes:
        start (int): Where the block starts in the page's markdown, as a
            code-point offset (as a chunk's offsets are).
        end (int): Where it ends. A table cell's span leaves out the ``" |"``
            the table adds.
        tag (str): Its element's tag: ``"p"``, ``"td"``, ``"h2"``, ...
        index (int): Its position among the document's elements with that tag.
        text (str): The start of its text, whitespace collapsed: what the
            element found should begin with.
    """

    start: int
    end: int
    tag: str
    index: int
    text: str


class HtmlSourceMap(_ApiModel):
    """An HTML page's markdown, block by block, mapped to the page's elements.

    Attributes:
        markdown_sha256 (str): SHA-256 (hex) of the markdown the spans index.
            A map whose page no longer has that markdown doesn't apply.
        spans (list[HtmlSourceSpan]): Every block, in the order its markdown
            ends.
    """

    version: Literal[1] = 1
    markdown_sha256: str
    spans: list[HtmlSourceSpan]


class PagePreviewUnavailableReason(StrEnum):
    """Why a page has no preview."""

    NOT_PDF = "not_pdf"
    """Only a PDF's pages are rendered."""

    TOO_LARGE = "too_large"
    PAGE_OUT_OF_RANGE = "page_out_of_range"
    """The page's number is past the end of the stored file."""

    RENDER_FAILED = "render_failed"
    """The file could not be opened or the page rendered."""


class PagePreviewWord(_ApiModel):
    """One word of a page's text layer, and where it is on the page.

    Coordinates are fractions of the page as displayed, from its top-left
    corner. A word broken across lines by a hyphen is reported once, whole,
    on its first line; its remainder follows as a word with no text.
    """

    text: str
    x0: float
    y0: float
    x1: float
    y1: float


class PagePreviewImage(_ApiModel):
    """A page rendered as an image.

    Attributes:
        media_type (str): The image's media type, ``image/png``.
        data_base64 (str): The image, base64-encoded.
    """

    media_type: str
    width_px: int
    height_px: int
    data_base64: str


class PagePreviewResponse(_ApiModel):
    """A PDF page's image and the boxes of its words.

    Attributes:
        has_text_layer (bool): ``False`` for a page with no text layer (a
            scan), on which nothing can be located.
        words (list[PagePreviewWord]): The page's words and their boxes.
        image (PagePreviewImage | None): The rendered page; ``None`` when it
            wasn't asked for or there is no preview.
        unavailable_reason (PagePreviewUnavailableReason | None): Why there is
            no preview. When set, every other field is empty.
    """

    has_text_layer: bool
    words: list[PagePreviewWord]
    image: PagePreviewImage | None = None
    unavailable_reason: PagePreviewUnavailableReason | None = None


class _PagesSection(_Section):
    """Read-only page endpoints. Pages are produced by document parsing."""

    def list(
        self, document_id: UUID, *, skip: int = 0, limit: int = 100
    ) -> PageListResponse:
        """List the pages of a document.

        Calls ``GET /api/pages/document/{document_id}``. Pages are ordered by
        ``page_number`` in the response.

        Args:
            document_id (UUID): Document whose pages to list.
            skip (int): Offset into the result set.
            limit (int): Maximum number of results per page.

        Returns:
            PageListResponse: A page of pages.
        """
        response = self._parent._request(
            "GET",
            f"/api/pages/document/{document_id}",
            params={"skip": skip, "limit": limit},
        )
        return PageListResponse.model_validate(response.json())

    def get(self, page_id: UUID) -> PageResponse:
        """Fetch a single page by id.

        Calls ``GET /api/pages/{page_id}``.

        Args:
            page_id (UUID): UUID of the page.

        Returns:
            PageResponse: The page response.

        Raises:
            NotFoundError: If no page has that id.
        """
        response = self._parent._request("GET", f"/api/pages/{page_id}")
        return PageResponse.model_validate(response.json())

    def source_map(self, page_id: UUID) -> HtmlSourceMap:
        """Fetch an HTML page's source map: where each block of its markdown came from.

        Calls ``GET /api/pages/{page_id}/source-map``. Use it to find a value
        from the page's text on the original HTML page: find the span holding
        the value, then the element its ``tag`` and ``index`` name. A page
        parsed again is a new page, so a map never changes under its page's
        id.

        Args:
            page_id (UUID): The page.

        Returns:
            HtmlSourceMap: The page's map.

        Raises:
            NotFoundError: If the page doesn't exist or has no map: it isn't
                from an HTML document, or was parsed before maps were
                recorded.
        """
        response = self._parent._request("GET", f"/api/pages/{page_id}/source-map")
        return HtmlSourceMap.model_validate(response.json())

    def preview(
        self, page_id: UUID, *, width: int = 480, include_image: bool = True
    ) -> PagePreviewResponse:
        """Render a PDF page as an image, with the boxes of its words.

        Calls ``GET /api/pages/{page_id}/preview``. Only PDF pages are
        rendered; for any other page the response says why there is no
        preview rather than failing.

        Args:
            page_id (UUID): The page.
            width (int): The image width in pixels, at least 16. The server
                caps it (1,600 by default).
            include_image (bool): Render the image. ``False`` returns the
                words alone, which is cheaper.

        Returns:
            PagePreviewResponse: The words and image, or why there are none.

        Raises:
            NotFoundError: If the page, its document or its stored file is
                missing.
        """
        response = self._parent._request(
            "GET",
            f"/api/pages/{page_id}/preview",
            params={"width": width, "include_image": include_image},
        )
        return PagePreviewResponse.model_validate(response.json())
