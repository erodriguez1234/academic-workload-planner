"""Project-local HTTPS trust, including Python installs missing their CA link."""

import ssl

import certifi


def verified_https_context() -> ssl.SSLContext:
    """Augment default trust with Mozilla roots; retain certificate/hostname checks.

    No global SSL monkeypatch, environment mutation, or system certificate edits.
    Failure to load the trusted bundle remains an error, never an insecure retry.
    """
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=certifi.where())
    return context
