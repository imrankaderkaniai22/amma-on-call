"""Check that a request really came from Vobiz or GitHub.

Vobiz rules: https://www.vobiz.ai/docs/concepts/validating-callbacks
"""
import base64
import hashlib
import hmac


def _b64(key: str, message: str, algorithm) -> str:
    return base64.b64encode(hmac.new(key.encode(), message.encode(), algorithm).digest()).decode()


def _same(expected: str, received: str) -> bool:
    return hmac.compare_digest(expected.encode(), received.encode())


def vobiz_v1(base_url: str, form: dict, token: str) -> str:
    """Covers the URL and the form fields, such as which key was pressed."""
    return _b64(token, base_url + "&".join(f"{k}={form[k]}" for k in sorted(form)), hashlib.sha1)


def vobiz_v3(base_url: str, nonce: str, token: str) -> str:
    return _b64(token, f"{base_url}.{nonce}", hashlib.sha256)


def vobiz_ok(base_url: str, form: dict, headers, token: str) -> bool:
    nonce = headers.get("X-Vobiz-Signature-V3-Nonce", "")
    if not nonce:
        return False
    return _same(vobiz_v3(base_url, nonce, token), headers.get("X-Vobiz-Signature-V3", "")) and _same(
        vobiz_v1(base_url, form, token), headers.get("X-Vobiz-Signature", "")
    )


def github(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def github_ok(body: bytes, header: str, secret: str) -> bool:
    return _same(github(body, secret), header or "")
