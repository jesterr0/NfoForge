"""Every way of starting NfoForge verifies TLS with the operating system.

These run in a fresh interpreter: the trust store is installed by replacing
`ssl.SSLContext` for the whole process, which the test process must not keep.
"""

import subprocess
import sys
from textwrap import dedent

HTTP_CLIENTS = ("aiohttp", "niquests", "requests", "urllib3")


def _run(code: str) -> None:
    result = subprocess.run(  # noqa: S603 - fixed argv, this interpreter
        [sys.executable, "-c", dedent(code)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr


def test_the_launcher_imports_no_http_client_before_the_trust_store() -> None:
    """aiohttp builds its default contexts as it is imported, so a client
    loaded ahead of the launcher would keep OpenSSL's verifier."""
    _run(
        f"""
        import sys
        import nfoforge.launcher
        loaded = [m for m in {HTTP_CLIENTS!r} if m in sys.modules]
        assert not loaded, loaded
        """
    )


def test_aiohttp_verifies_with_the_trust_store_after_start() -> None:
    _run(
        """
        import truststore
        from nfoforge import launcher
        launcher._use_system_trust_store()
        import aiohttp.connector
        assert isinstance(aiohttp.connector._SSL_CONTEXT_VERIFIED, truststore.SSLContext)
        """
    )


def test_an_opted_out_context_still_skips_verification() -> None:
    """rTorrent's "accept any certificate" setting must keep working."""
    _run(
        """
        import ssl
        from nfoforge import launcher
        launcher._use_system_trust_store()
        context = ssl._create_unverified_context()
        assert context.verify_mode == ssl.CERT_NONE
        assert not context.check_hostname
        """
    )
