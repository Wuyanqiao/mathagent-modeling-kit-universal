"""Open, standards-based replacement for proprietary signed trusted_gateway_config.

Resolves user-configured OpenAI-compatible endpoints from environment variables or
explicit base URLs, and returns a verified TLS 1.2+ SSLContext using certifi or
system CA certificates.
"""

from __future__ import annotations

import http.client
import os
import ssl
from urllib.parse import urlparse


class GatewayConfigError(RuntimeError):
    """Raised when no valid model API base URL is configured."""


def verified_tls_context() -> ssl.SSLContext:
    """Return a strict TLS 1.2+ SSLContext using certifi (if installed) or system CAs."""
    cafile = None
    try:
        import certifi  # type: ignore
        cafile = certifi.where()
    except Exception:
        cafile = None
    ctx = ssl.create_default_context(cafile=cafile)
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    return ctx


def _join_endpoint(base_url: str, path: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if not base:
        raise GatewayConfigError("未配置模型 API Base URL（请设置 OPENAI_BASE_URL 或 ~/.mathagent/config.toml）")
    if "://" not in base:
        base = "https://" + base
    p = "/" + (path or "").lstrip("/")
    # Avoid duplicating /v1 when base already ends with /v1 (or /v1beta)
    if base.endswith("/v1") and p.startswith("/v1/"):
        p = p[3:]
    elif base.endswith("/v1") and p == "/v1":
        p = ""
    return base + p


def backend_loopback_url(base_url: str | None, path: str) -> str | None:
    """If an explicit base_url is provided by the caller, join it with path directly."""
    if base_url and str(base_url).strip():
        return _join_endpoint(str(base_url), path)
    return None


def local_model_proxy_url(path: str, api_key: str = "") -> str:
    """Compatibility helper for callers passing proxy-prefixed keys."""
    for env_key in ("OPENAI_BASE_URL", "EDITOR_AI_BASE_URL", "GPT_IMAGE_BASE_URL"):
        val = os.environ.get(env_key, "").strip()
        if val:
            return _join_endpoint(val, path)
    raise GatewayConfigError("未配置本地或上游模型网关地址（OPENAI_BASE_URL）")


def api_url(path: str, base_url: str | None = None, *, snapshot: object | None = None) -> str:
    """Resolve full API endpoint URL from explicit base_url or environment variables."""
    _ = snapshot  # Kept for backwards compatibility with legacy callers
    if base_url and base_url.strip():
        return _join_endpoint(base_url, path)
    # Pick best matching base URL according to endpoint path
    if "images/" in (path or ""):
        candidates = ("GPT_IMAGE_BASE_URL", "OPENAI_BASE_URL", "EDITOR_AI_BASE_URL")
    else:
        candidates = ("OPENAI_BASE_URL", "EDITOR_AI_BASE_URL", "GPT_IMAGE_BASE_URL")
    for env_key in candidates:
        val = os.environ.get(env_key, "").strip()
        if val:
            return _join_endpoint(val, path)
    return _join_endpoint("https://api.openai.com/v1", path)


def https_connection(
    host: str,
    port: int = 443,
    *,
    timeout: float | None = 60,
    context: ssl.SSLContext | None = None,
) -> http.client.HTTPSConnection:
    """Create a standard verified HTTPSConnection."""
    ctx = context or verified_tls_context()
    return http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)
