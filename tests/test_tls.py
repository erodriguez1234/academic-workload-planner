"""Trusted roots are added without bypassing hostname/certificate checks."""

import ssl
from urllib.request import HTTPSHandler
from unittest.mock import Mock

from workload_planner.tls import verified_https_context
from workload_planner.canvas_client import CanvasClient
from workload_planner.canvas_files import CanvasFileClient


def test_context_keeps_verification_enabled_and_loads_roots():
    context = verified_https_context()
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert len(context.get_ca_certs()) > 0


def test_certifi_augments_default_trust_without_changing_global_ssl(monkeypatch):
    context = Mock()
    default_factory = Mock(return_value=context)
    monkeypatch.setattr("workload_planner.tls.ssl.create_default_context", default_factory)
    monkeypatch.setattr("workload_planner.tls.certifi.where", lambda: "/synthetic/roots.pem")
    original = ssl._create_default_https_context
    assert verified_https_context() is context
    context.load_verify_locations.assert_called_once_with(cafile="/synthetic/roots.pem")
    assert ssl._create_default_https_context is original


def test_canvas_transport_uses_verified_context():
    client = CanvasClient("https://canvas.example.edu", "synthetic-token")
    handler = next(h for h in client._opener.handlers if isinstance(h, HTTPSHandler))
    assert handler._context is not None
    assert handler._context.verify_mode == ssl.CERT_REQUIRED


def test_pdf_transport_uses_verified_context(monkeypatch):
    builder = Mock()
    monkeypatch.setattr("workload_planner.canvas_files.build_opener", builder)
    CanvasFileClient("https://canvas.example.edu", "synthetic-token")
    handler = next(h for h in builder.call_args.args if isinstance(h, HTTPSHandler))
    assert handler._context.verify_mode == ssl.CERT_REQUIRED
