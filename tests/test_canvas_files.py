"""Mocked authorized metadata/downloads, never the owner's Canvas account."""

import json
from io import BytesIO
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

import pytest

from tests.pdf_fixtures import make_pdf
from workload_planner.canvas_files import CanvasFileClient, CanvasFileError, MAX_DOWNLOAD_BYTES

SITE = "https://canvas.example.edu"
TOKEN = "synthetic-token-only"
PDF = make_pdf("Solve six fictional problems.")


def response(body: bytes, **headers: str) -> Mock:
    result = Mock()
    result.headers = headers
    stream = BytesIO(body)
    result.read.side_effect = stream.read
    result.__enter__ = Mock(return_value=result)
    result.__exit__ = Mock(return_value=False)
    return result


def metadata(**changes: object) -> Mock:
    value = {"id": 7, "display_name": "Worksheet.pdf", "content-type": "application/pdf",
             "size": len(PDF), "url": SITE + "/files/7/download?verifier=synthetic"}
    value.update(changes)
    return response(json.dumps(value).encode())


@pytest.fixture
def network(monkeypatch):
    opener = Mock()
    builder = Mock(return_value=opener)
    monkeypatch.setattr("workload_planner.canvas_files.build_opener", builder)
    return opener.open


def test_fetches_only_requested_course_file_and_keeps_bytes_in_memory(network) -> None:
    network.side_effect = [metadata(), response(PDF)]
    client = CanvasFileClient(SITE, TOKEN)
    network.assert_not_called()
    result = client.fetch_pdf(42, 7)
    assert result.data == PDF and result.file_id == 7
    assert result.name == "Worksheet.pdf"
    calls = network.call_args_list
    assert calls[0].args[0].full_url == SITE + "/api/v1/courses/42/files/7"
    assert calls[1].args[0].full_url.startswith(SITE + "/files/7/download")
    assert all(c.args[0].get_method() == "GET" for c in calls)
    assert all(c.args[0].get_header("Authorization") == "Bearer " + TOKEN for c in calls)
    assert TOKEN not in repr(result)


def test_supported_signed_storage_redirect_never_receives_canvas_token(network) -> None:
    signed = "https://school-bucket.s3.us-west-2.amazonaws.com/worksheet?signature=synthetic"
    redirect = HTTPError(SITE + "/files/7/download", 302, "redirect", {"Location": signed}, BytesIO())
    network.side_effect = [metadata(), redirect, response(PDF)]
    assert CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7).data == PDF
    assert network.call_args_list[-1].args[0].get_header("Authorization") is None


def test_direct_signed_metadata_url_has_no_authorization(network) -> None:
    network.side_effect = [metadata(url="https://files.instructure.com/file.pdf?sig=synthetic"), response(PDF)]
    CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7)
    assert network.call_args_list[1].args[0].get_header("Authorization") is None


@pytest.mark.parametrize("url", [
    "http://files.instructure.com/file.pdf", "https://evil.example/file.pdf",
    "https://files.instructure.com.evil.example/file.pdf", "https://127.0.0.1/file.pdf",
    "https://user:pass@files.instructure.com/file.pdf", "file:///etc/passwd",
    "https://files.instructure.com:444/file.pdf", "https://files.instructure.com/file#fragment",
    "https://files.instructure.com/file?token=" + TOKEN,
])
def test_unsafe_download_urls_are_refused_before_request(network, url: str) -> None:
    network.side_effect = [metadata(url=url)]
    with pytest.raises(CanvasFileError):
        CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7)
    assert network.call_count == 1


def test_unsafe_redirect_is_not_followed(network) -> None:
    network.side_effect = [metadata(), HTTPError("url", 302, "private", {"Location": "http://localhost/secret"}, BytesIO())]
    with pytest.raises(CanvasFileError):
        CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7)
    assert network.call_count == 2


@pytest.mark.parametrize("changes", [
    {"id": 8}, {"size": True}, {"size": MAX_DOWNLOAD_BYTES + 1},
    {"locked_for_user": True}, {"hidden_for_user": True},
    {"content-type": "text/html"}, {"url": None},
])
def test_unavailable_nonpdf_or_invalid_metadata_is_not_downloaded(network, changes) -> None:
    network.return_value = metadata(**changes)
    with pytest.raises(CanvasFileError):
        CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7)
    assert network.call_count == 1


@pytest.mark.parametrize("body,headers", [
    (b"<html>Login required</html>", {}),
    (PDF, {"Content-Length": str(MAX_DOWNLOAD_BYTES + 1)}),
    (b"%PDF-" + b"x" * MAX_DOWNLOAD_BYTES, {}),
    (PDF, {"Content-Type": "text/html"}),
], ids=["html-login", "declared-size", "actual-size", "mime"])
def test_body_type_and_actual_size_are_checked(network, body, headers) -> None:
    network.side_effect = [metadata(), response(body, **headers)]
    with pytest.raises(CanvasFileError):
        CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7)


@pytest.mark.parametrize("error", [
    URLError("private details"), TimeoutError("private details"),
    HTTPError("private url", 403, "private details", {}, BytesIO()),
])
def test_safe_errors_do_not_echo_tokens_or_response_details(network, error, capsys) -> None:
    network.side_effect = error
    with pytest.raises(CanvasFileError) as raised:
        CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7)
    assert "private" not in str(raised.value) and TOKEN not in str(raised.value)
    assert capsys.readouterr() == ("", "")


def test_metadata_redirect_is_not_followed(network) -> None:
    network.side_effect = HTTPError("url", 302, "redirect", {"Location": "https://files.instructure.com/a"}, BytesIO())
    with pytest.raises(CanvasFileError):
        CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7)
    network.assert_called_once()


@pytest.mark.parametrize("course,file_id", [(True, 7), (42, False), (0, 7), (42, -1), ("42", 7)])
def test_invalid_ids_never_make_requests(network, course, file_id) -> None:
    with pytest.raises(ValueError):
        CanvasFileClient(SITE, TOKEN).fetch_pdf(course, file_id)
    network.assert_not_called()


def test_redirect_back_to_canvas_still_has_no_token(network) -> None:
    signed = "https://files.instructure.com/document.pdf?sig=synthetic"
    network.side_effect = [
        metadata(url=signed),
        HTTPError(signed, 302, "redirect", {"Location": SITE + "/files/7/download"}, BytesIO()),
        response(PDF),
    ]
    CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7)
    assert network.call_args_list[-1].args[0].get_header("Authorization") is None


def test_redirect_loop_is_bounded(network) -> None:
    network.side_effect = [metadata()] + [HTTPError("url", 302, "redirect", {"Location": SITE + "/files/7/download"}, BytesIO())] * 4
    with pytest.raises(CanvasFileError):
        CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7)
    assert network.call_count == 5


@pytest.mark.parametrize("data", [b"invalid", b"null", b"[]", b"\xff"])
def test_invalid_metadata_bodies_fail_closed(network, data) -> None:
    network.return_value = response(data)
    with pytest.raises(CanvasFileError):
        CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7)
    network.assert_called_once()


def test_expired_request_budget_stops_before_connecting(network, monkeypatch) -> None:
    times = iter([0, 46])
    monkeypatch.setattr("workload_planner.canvas_files.monotonic", lambda: next(times))
    with pytest.raises(CanvasFileError, match="timed out"):
        CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7)
    network.assert_not_called()


def test_truncated_download_is_not_accepted(network) -> None:
    network.side_effect = [metadata(), response(PDF[:-10])]
    with pytest.raises(CanvasFileError, match="incomplete"):
        CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7)


@pytest.mark.parametrize("stage, expected", [
    ("metadata", "metadata_http_403"), ("download", "download_http_403"),
    ("location", "unsupported_location"), ("nonpdf", "not_pdf"),
])
def test_failure_categories_identify_stage_without_private_details(network, stage, expected) -> None:
    denied = HTTPError("private-url", 403, "private-response", {}, BytesIO())
    cases = {
        "metadata": [denied],
        "download": [metadata(), denied],
        "location": [metadata(url="https://unapproved.example/private")],
        "nonpdf": [metadata(**{"content-type": "text/html"})],
    }
    network.side_effect = cases[stage]
    with pytest.raises(CanvasFileError) as error:
        CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7)
    assert error.value.code == expected
    assert "private" not in str(error.value)
    if stage == "nonpdf":
        network.assert_called_once()  # Metadata only; no non-PDF body downloaded.


@pytest.mark.parametrize("via_redirect", [False, True])
def test_canvas_user_content_download_has_no_canvas_credentials(network, via_redirect) -> None:
    storage = "https://a123-456.cluster99.canvas-user-content.com/files/7?verifier=synthetic"
    if via_redirect:
        network.side_effect = [metadata(), HTTPError(SITE + "/files/7/download", 302, "redirect",
                                                     {"Location": storage}, BytesIO()), response(PDF)]
    else:
        network.side_effect = [metadata(url=storage), response(PDF)]
    assert CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7).data == PDF
    request = network.call_args_list[-1].args[0]
    assert request.full_url == storage
    assert request.get_header("Authorization") is None
    assert request.get_header("Cookie") is None


@pytest.mark.parametrize("url", [
    "https://canvas-user-content.com.evil.example/file.pdf",
    "https://evilcanvas-user-content.com/file.pdf",
    "http://cluster99.canvas-user-content.com/file.pdf",
    "https://cluster99.canvas-user-content.com:444/file.pdf",
    "https://user:pass@cluster99.canvas-user-content.com/file.pdf",
    "https://cluster99.canvas-user-content.com/file.pdf?token=" + TOKEN,
])
def test_canvas_user_content_does_not_bypass_download_checks(network, url) -> None:
    network.side_effect = [metadata(url=url)]
    with pytest.raises(CanvasFileError):
        CanvasFileClient(SITE, TOKEN).fetch_pdf(42, 7)
    network.assert_called_once()
