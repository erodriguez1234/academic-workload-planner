"""Description-local file discovery and PDF preparation, independent of the UI.

All linked-file content remains untrusted. Link context is preserved rather than
guessing that every PDF is required reading or assigning workload from filenames.
"""

import hashlib
import json
import re
from dataclasses import dataclass, replace
from html.parser import HTMLParser
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

from workload_planner.canvas_files import CanvasFileClient, CanvasFileError
from workload_planner.llm_estimator import (
    DEFAULT_TIMEOUT_SECONDS, EstimationDecision, EstimationProvider, estimate_with_provider,
)
from workload_planner.models import Assignment
from workload_planner.pdf_text import extract_pdf_text

MAX_DESCRIPTION_CHARACTERS = 60_000
MAX_LINKS = 20
MAX_DOCUMENTS = 5


def content_notes(issues: tuple[str, ...]) -> tuple[str, ...]:
    """Safe user/model diagnostics without file URLs, tokens or parser errors."""
    messages = []
    descriptions = {
        "not_pdf": "A linked non-PDF file was skipped; its content was not downloaded or interpreted.",
        "unsupported_location": "A PDF download location was not permitted; the file was not retrieved.",
        "file_locked": "Canvas marked a linked file locked or hidden for this account.",
        "file_metadata_invalid": "Canvas returned invalid or mismatched file metadata.",
        "file_connection": "A linked file connection failed or timed out during retrieval.",
        "file_timeout": "A linked file retrieval exceeded its time limit.",
        "download_invalid": "A file download returned non-PDF or incomplete content.",
        "download_incomplete": "A file download ended before the declared content was complete.",
        "unsupported_link": "Some description links were not retrieved; do not assume their contents or add work from them.",
        "unsupported_embedded_content": "Embedded visual content was not interpreted; assess whether the supplied text establishes the workload.",
        "malformed_links": "A description link was malformed and could not be resolved.",
        "visual_content": "PDF visual content was detected but not interpreted; borders and diagrams may be present. Judge workload from the supplied text, without inventing missing requirements.",
        "suspect_text": "Some PDF symbols may not have extracted correctly; assess scope rather than claiming to solve the problems.",
        "unreadable_pages": "One or more PDF pages have no readable text; scanned pages need OCR or another readable source.",
        "unavailable_or_unsupported": "A linked file could not be downloaded as a supported PDF.",
        "invalid_pdf": "A linked PDF could not be parsed as readable text.",
        "encrypted_pdf": "A linked PDF is encrypted and was not opened.",
        "extraction_timeout": "PDF text extraction exceeded its time limit.",
        "extraction_failed": "PDF text extraction failed.",
        "pdf_too_large": "A linked PDF exceeds the file-size limit.",
        "too_many_pages": "A linked PDF exceeds the page limit.",
        "text_too_large": "Extracted PDF text exceeds the text limit.",
        "empty_pdf": "A linked PDF has no pages.",
        "identity_mismatch": "The downloaded file identity did not match the link.",
        "description_too_large": "The assignment description exceeds the input limit.",
        "too_many_links": "The assignment contains more links than can be processed.",
        "too_many_documents": "The assignment contains more PDFs than can be processed.",
    }
    for issue in issues:
        code = re.sub(r"^file_[0-9]+_", "", issue)
        http = re.fullmatch(r"(metadata|download)_http_([1-5][0-9]{2})", code)
        if http:
            messages.append(f"Canvas file {http[1]} request returned HTTP {http[2]}; the PDF was not retrieved.")
        else:
            messages.append(descriptions.get(code, "A linked document could not be prepared completely."))
    return tuple(dict.fromkeys(messages))


def _is_warning(issue: str) -> bool:
    code = re.sub(r"^file_[0-9]+_", "", issue)
    return code in {"not_pdf", "unsupported_link", "unsupported_embedded_content", "malformed_links", "visual_content", "suspect_text"}


@dataclass(frozen=True)
class DocumentLink:
    file_id: int | None
    label: str
    context: str


@dataclass(frozen=True)
class DiscoveredDocuments:
    assignment_id: str
    description_text: str
    links: tuple[DocumentLink, ...]
    issues: tuple[str, ...] = ()


@dataclass(frozen=True)
class PreparedAssignmentContent:
    assignment_id: str
    source_fingerprint: str
    description_text: str
    document_text: str
    issues: tuple[str, ...] = ()
    document_fingerprint: str = ""

    @property
    def essential_content_missing(self) -> bool:
        """Block actual missing/failed PDF text, not merely visual/reference warnings."""
        return any(not _is_warning(issue) for issue in self.issues)


def _fingerprint(assignment: Assignment) -> str:
    source = (assignment.assignment_id, assignment.course, assignment.title, assignment.description)
    return hashlib.sha256(json.dumps(source).encode()).hexdigest()


def _normalized(text: str) -> str:
    return " ".join(text.split())


class _DescriptionParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.raw_links: list[tuple[str, str, int]] = []
        self.issues: list[str] = []
        self.hidden: list[str] = []
        self.anchor: tuple[str, int] | None = None
        self.label_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style", "noscript"):
            self.hidden.append(tag)
        if self.hidden:
            return
        values = dict(attrs)
        if tag in ("p", "div", "li", "br", "h1", "h2", "h3", "tr"):
            self.parts.append("\n")
        if tag in ("img", "iframe", "object", "embed", "math", "svg"):
            self.issues.append("unsupported_embedded_content")
        if tag == "img" and values.get("alt"):
            self.parts.append(" [Image alternative text: " + values["alt"] + "] ")
        if tag == "a" and values.get("href"):
            if self.anchor is not None:
                self.issues.append("malformed_links")
            self.anchor = (values["href"], len("".join(self.parts)))
            self.label_parts = []

    def handle_endtag(self, tag: str) -> None:
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
            return
        if tag == "a" and self.anchor is not None:
            href, offset = self.anchor
            self.raw_links.append((href, _normalized("".join(self.label_parts)), offset))
            self.anchor = None
        if tag in ("p", "div", "li", "tr"):
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)
            if self.anchor is not None:
                self.label_parts.append(data)


def _file_id(href: str, site_url: str, course_id: int) -> int | None:
    """Recognize only same-origin Canvas file routes, before any network access."""
    try:
        original = urlsplit(href)
        if (any(c.isspace() or ord(c) < 32 or c == "\\" for c in href)
                or any(p in (".", "..") for p in unquote(original.path).split("/"))
                or any(key.lower() in ("access_token", "token", "authorization") for key in parse_qs(original.query))):
            return None
        target = urlsplit(urljoin(site_url + "/", href))
        origin = urlsplit(site_url)
        if (target.scheme != "https" or target.hostname != origin.hostname
                or (target.port or 443) != (origin.port or 443)
                or target.username is not None or target.password is not None):
            return None
        match = re.fullmatch(
            r"/(?:api/v1/)?(?:courses/([1-9][0-9]*)/)?files/([1-9][0-9]*)(?:/(?:download|preview))?/?",
            target.path,
        )
        if not match or (match[1] is not None and int(match[1]) != course_id):
            return None
        return int(match[2])
    except (ValueError, TypeError):
        return None


def discover_documents(assignment: Assignment, site_url: str, course_id: int) -> DiscoveredDocuments:
    """Inspect this description only, never a course-wide file listing or webpage."""
    if type(course_id) is not int or course_id <= 0:
        raise ValueError("course_id must be a positive integer.")
    source = urlsplit(site_url)
    prefix = f"canvas:{source.netloc.lower()}:{course_id}:"
    suffix = assignment.assignment_id.removeprefix(prefix)
    if (not assignment.assignment_id.startswith(prefix) or not suffix.isdigit()
            or int(suffix) <= 0 or source.scheme != "https" or source.path not in ("", "/")
            or source.username is not None or source.password is not None or source.query or source.fragment):
        raise ValueError("Assignment does not match the supplied Canvas site and course.")
    if len(assignment.description) > MAX_DESCRIPTION_CHARACTERS:
        return DiscoveredDocuments(assignment.assignment_id, "", (), ("description_too_large",))
    parser = _DescriptionParser()
    parser.feed(assignment.description)
    parser.close()
    if parser.anchor is not None:
        parser.issues.append("malformed_links")
    raw_text = "".join(parser.parts)
    if len(parser.raw_links) > MAX_LINKS:
        return DiscoveredDocuments(assignment.assignment_id, _normalized(raw_text), (), ("too_many_links",))
    links = []
    for href, label, offset in parser.raw_links:
        if href.startswith("#"):
            continue
        file_id = _file_id(href, site_url, course_id)
        if file_id is None:
            parser.issues.append("unsupported_link")
        context = _normalized(raw_text[max(0, offset - 160):offset + len(label) + 160])
        links.append(DocumentLink(file_id, label or "Unlabeled document link", context))
    return DiscoveredDocuments(
        assignment.assignment_id, _normalized(raw_text), tuple(links), tuple(dict.fromkeys(parser.issues)),
    )


def prepare_assignment_content(
    assignment: Assignment, client: CanvasFileClient, *, course_id: int,
) -> PreparedAssignmentContent:
    """Fetch each linked candidate once; retain gaps rather than hiding missing work.

    Visual and unsupported-link limitations go to Qwen as warnings. Failed or
    unreadable linked PDFs remain hard gaps. We do not infer that an optional
    reference is required or assign workload by file size/name/page count.
    """
    discovered = discover_documents(assignment, client.site_url, course_id)
    issues = list(discovered.issues)
    ids = tuple(dict.fromkeys(link.file_id for link in discovered.links if link.file_id is not None))
    sections = []
    document_hashes = []
    if len(ids) > MAX_DOCUMENTS:
        issues.append("too_many_documents")
        ids = ()
    for file_id in ids:
        try:
            downloaded = client.fetch_pdf(course_id, file_id)
        except CanvasFileError as error:
            issues.append(f"file_{file_id}_{error.code}")
            continue
        if downloaded.file_id != file_id:
            issues.append(f"file_{file_id}_identity_mismatch")
            continue
        extracted = extract_pdf_text(downloaded.data)
        document_hashes.append((file_id, hashlib.sha256(downloaded.data).hexdigest()))
        issues.extend(f"file_{file_id}_{issue}" for issue in extracted.issues)
        links = [link for link in discovered.links if link.file_id == file_id]
        labels = " | ".join(dict.fromkeys(link.label for link in links))
        contexts = " | ".join(dict.fromkeys(link.context for link in links))
        sections.append(
            f"[Linked PDF {file_id}: {downloaded.name}]\n"
            f"Link labels: {labels}\nDescription context: {contexts}\n"
            "Role is determined by the assignment instructions; instruction pages are not automatically assigned reading.\n"
            f"{extracted.text}"
        )
    unique_issues = tuple(dict.fromkeys(issues))
    notes = content_notes(unique_issues)
    if notes:
        sections.append("[Content limitations; not additional work]\n" + "\n".join(notes))
    return PreparedAssignmentContent(
        assignment.assignment_id, _fingerprint(assignment), discovered.description_text,
        "\n\n".join(sections), unique_issues,
        hashlib.sha256(json.dumps(document_hashes).encode()).hexdigest(),
    )


def estimate_prepared_assignment(
    assignment: Assignment, prepared: PreparedAssignmentContent, provider: EstimationProvider,
    *, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> EstimationDecision:
    """Explicit backend bridge only; does not wire automatic calls into Streamlit."""
    if (prepared.assignment_id != assignment.assignment_id
            or prepared.source_fingerprint != _fingerprint(assignment)):
        raise ValueError("Prepared content does not match this assignment snapshot.")
    decision = estimate_with_provider(
        replace(assignment, description=prepared.description_text), provider,
        document_text=prepared.document_text,
        essential_content_missing=prepared.essential_content_missing, timeout_seconds=timeout_seconds,
    )
    if prepared.issues:
        explanation = decision.estimate.explanation + " Content check: " + " ".join(content_notes(prepared.issues))
        decision = replace(decision, estimate=replace(decision.estimate, explanation=explanation))
    return decision
