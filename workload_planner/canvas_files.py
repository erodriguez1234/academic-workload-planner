"""Explicit read-only course-file metadata and bounded in-memory PDF downloads."""

import json
import hashlib
import re
from dataclasses import dataclass, field
from http.client import HTTPException
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener

from workload_planner.canvas_client import CanvasClient, _NoRedirect
from workload_planner.pdf_text import MAX_PDF_BYTES
from workload_planner.tls import verified_https_context

MAX_DOWNLOAD_BYTES = MAX_PDF_BYTES
MAX_METADATA_BYTES = 128_000
MAX_REDIRECTS = 3
FILE_REQUEST_SECONDS = 45


class CanvasFileError(Exception):
    """Safe failure category; arbitrary exception text never reaches the UI."""

    def __init__(self, message: str, *, code: str = "unavailable_or_unsupported") -> None:
        super().__init__(message)
        allowed = {"unavailable_or_unsupported", "unsupported_location", "file_locked",
                   "not_pdf", "file_metadata_invalid", "pdf_too_large", "file_connection",
                   "file_timeout", "download_invalid", "download_incomplete"}
        self.code = code if (code in allowed or re.fullmatch(r"(?:metadata|download)_http_[1-5][0-9]{2}", code)) else "unavailable_or_unsupported"


@dataclass(frozen=True)
class DownloadedPdf:
    file_id: int
    name: str
    data: bytes = field(repr=False)


class CanvasFileClient(CanvasClient):
    """Reuse Canvas connection validation without altering working list APIs.

    Only fetch_pdf performs requests. Only the initial configured-origin request
    receives the token. Approved storage redirects are credentialless; no cookies,
    proxy settings, arbitrary origins, retries, or on-disk downloads are used.
    """

    def __init__(self, base_url: str, token: str) -> None:
        super().__init__(base_url, token)
        self._opener = build_opener(ProxyHandler({}), _NoRedirect(), HTTPSHandler(context=verified_https_context()))

    @property
    def site_url(self) -> str:
        return self._base_url

    @classmethod
    def from_canvas_client(cls, client: CanvasClient) -> "CanvasFileClient":
        """Reuse the active in-memory connection; never reload secrets from storage."""
        if not isinstance(client, CanvasClient):
            raise TypeError("Expected the active CanvasClient.")
        return cls(client._base_url, client._token)

    @property
    def scope_id(self) -> str:
        """Opaque connection scope prevents reuse across different Canvas tokens."""
        return hashlib.sha256((self.site_url + "\0" + self._token).encode()).hexdigest()

    def _checked_target(self, url: str) -> str:
        try:
            target = urlsplit(url)
            host = target.hostname or ""
            origin = urlsplit(self.site_url)
            same_origin = host == origin.hostname and (target.port or 443) == (origin.port or 443)
            storage = (
                host == "files.instructure.com" or host.endswith(".instructure.com")
                or host.endswith(".instructureusercontent.com") or host.endswith(".inscloudgate.net")
                or host.endswith(".canvas-user-content.com")
                or re.fullmatch(r"[a-z0-9][a-z0-9.-]*\.s3(?:[.-][a-z0-9-]+)?\.amazonaws\.com", host)
            )
            valid = (
                target.scheme == "https" and bool(host) and target.username is None and target.password is None
                and not target.fragment and (same_origin or (storage and (target.port or 443) == 443))
                and not any(c.isspace() or ord(c) < 32 or c == "\\" for c in url)
                and not any(p in (".", "..") for p in unquote(target.path).split("/"))
                and self._token not in unquote(url)
            )
        except (ValueError, TypeError, AttributeError):
            valid = False
        if not valid:
            raise CanvasFileError("Unsupported or unsafe Canvas file location.", code="unsupported_location")
        return url

    def _read_url(self, url: str, *, limit: int, deadline: float, redirects: bool) -> bytes:
        origin = urlsplit(self.site_url)
        for hop in range(MAX_REDIRECTS + 1):
            self._checked_target(url)
            seconds = deadline - monotonic()
            if seconds <= 0:
                raise CanvasFileError("Canvas file request timed out.", code="file_timeout")
            target = urlsplit(url)
            headers = {"Accept": "application/pdf, application/json", "Accept-Encoding": "identity"}
            if hop == 0 and (target.hostname, target.port or 443) == (origin.hostname, origin.port or 443):
                headers["Authorization"] = f"Bearer {self._token}"
            request = Request(url, headers=headers, method="GET")
            try:
                with self._opener.open(request, timeout=min(15, seconds)) as response:
                    declared = response.headers.get("Content-Length")
                    if declared is not None and (not declared.isdigit() or int(declared) > limit):
                        raise CanvasFileError("Canvas file response exceeds its size limit.", code="pdf_too_large")
                    if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                        raise CanvasFileError("Compressed HTTP file responses are unsupported.")
                    mime = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
                    if redirects and mime and mime not in ("application/pdf", "application/octet-stream", "binary/octet-stream"):
                        raise CanvasFileError("Canvas download did not return PDF content.", code="download_invalid")
                    chunks = []
                    size = 0
                    while True:
                        if monotonic() >= deadline:
                            raise CanvasFileError("Canvas file request timed out.", code="file_timeout")
                        chunk = response.read(min(65_536, limit - size + 1))
                        if not chunk:
                            break
                        size += len(chunk)
                        if size > limit:
                            raise CanvasFileError("Canvas file response exceeds its size limit.", code="pdf_too_large")
                        chunks.append(chunk)
                    if monotonic() >= deadline:
                        raise CanvasFileError("Canvas file request timed out.", code="file_timeout")
                    if declared is not None and size != int(declared):
                        raise CanvasFileError("Canvas file response was incomplete.", code="download_incomplete")
                    return b"".join(chunks)
            except HTTPError as error:
                status = error.code
                location = error.headers.get("Location") if error.headers else None
                error.close()
                if redirects and status in (301, 302, 303, 307, 308) and location and hop < MAX_REDIRECTS:
                    url = urljoin(url, location)
                    continue
                raise CanvasFileError(f"Canvas file request failed (HTTP {status}).",
                                      code=f"{'download' if redirects else 'metadata'}_http_{status}") from None
            except (URLError, OSError, HTTPException):
                raise CanvasFileError("Canvas file connection failed or timed out.", code="file_connection") from None
        raise CanvasFileError("Too many Canvas file redirects.")

    def fetch_pdf(self, course_id: int, file_id: int) -> DownloadedPdf:
        """Resolve only the linked file through its assignment course, then download."""
        if any(type(value) is not int or value <= 0 for value in (course_id, file_id)):
            raise ValueError("Course and file IDs must be positive integers.")
        deadline = monotonic() + FILE_REQUEST_SECONDS
        raw = self._read_url(
            f"{self.site_url}/api/v1/courses/{course_id}/files/{file_id}",
            limit=MAX_METADATA_BYTES, deadline=deadline, redirects=False,
        )
        try:
            metadata = json.loads(raw)
        except (ValueError, UnicodeError, RecursionError):
            raise CanvasFileError("Canvas file metadata was invalid.", code="file_metadata_invalid") from None
        if not isinstance(metadata, dict):
            raise CanvasFileError("Canvas file metadata was invalid.", code="file_metadata_invalid")
        size = metadata.get("size")
        name = metadata.get("display_name", metadata.get("filename"))
        mime = metadata.get("content-type")
        if (type(metadata.get("id")) is not int or metadata["id"] != file_id
                or type(size) is not int or size <= 0
                or not isinstance(name, str) or not name.strip() or len(name) > 500):
            raise CanvasFileError("Canvas file metadata was invalid.", code="file_metadata_invalid")
        if any(metadata.get(flag) is True for flag in ("locked", "locked_for_user", "hidden_for_user")):
            raise CanvasFileError("Linked file is locked or hidden.", code="file_locked")
        if mime not in ("application/pdf", "application/octet-stream") or (mime == "application/octet-stream" and not name.lower().endswith(".pdf")):
            # Only metadata has been read; do not download a non-PDF attachment.
            raise CanvasFileError("Linked file is not a supported PDF.", code="not_pdf")
        if size > MAX_DOWNLOAD_BYTES:
            raise CanvasFileError("Linked PDF exceeds its size limit.", code="pdf_too_large")
        url = metadata.get("url")
        self._checked_target(url)
        data = self._read_url(url, limit=MAX_DOWNLOAD_BYTES, deadline=deadline, redirects=True)
        if len(data) != size or not data.startswith(b"%PDF-"):
            raise CanvasFileError("Canvas download was incomplete or not a readable PDF file.", code="download_invalid")
        return DownloadedPdf(file_id, name, data)
