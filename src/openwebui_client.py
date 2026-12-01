"""
Small Open WebUI REST client shared by the experiment scripts.

Authentication (in order of precedence):
  1. OPENWEBUI_API_KEY            -> sent as "Authorization: Bearer <key>"
  2. OPENWEBUI_EMAIL + OPENWEBUI_PASSWORD -> POST {base}/v1/auths/signin

TLS:
  verify=True by default. Use a CA bundle (e.g. the Caddy internal root CA)
  via OPENWEBUI_CA_BUNDLE or --ca-bundle. Disabling verification (--insecure)
  is possible but not recommended.
"""

import os
import time

import requests

DEFAULT_TIMEOUT = 300  # seconds


def resolve_verify(ca_bundle: str | None = None, insecure: bool = False):
    """Return the value for requests' `verify` parameter."""
    if insecure:
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        print("[WARN] TLS certificate verification DISABLED (--insecure).")
        return False
    bundle = ca_bundle or os.getenv("OPENWEBUI_CA_BUNDLE")
    return bundle if bundle else True


class OpenWebUIClient:
    """Thin wrapper around the Open WebUI endpoints used in the experiment."""

    TOKEN_TTL = 3600  # seconds

    def __init__(self, base_url: str, verify=True, timeout: int = DEFAULT_TIMEOUT):
        if not base_url:
            raise ValueError("base_url is required (e.g. https://<host>/api)")
        self.base_url = base_url.rstrip("/")
        self.verify = verify
        self.timeout = timeout
        self._token = None
        self._token_ts = 0.0

    # auth
    def token(self) -> str:
        api_key = os.getenv("OPENWEBUI_API_KEY")
        if api_key:
            return api_key
        if self._token and (time.time() - self._token_ts < self.TOKEN_TTL):
            return self._token
        email = os.getenv("OPENWEBUI_EMAIL")
        password = os.getenv("OPENWEBUI_PASSWORD")
        if not email or not password:
            raise RuntimeError(
                "Missing credentials: set OPENWEBUI_API_KEY or "
                "OPENWEBUI_EMAIL + OPENWEBUI_PASSWORD (see .env.example)."
            )
        res = requests.post(
            f"{self.base_url}/v1/auths/signin",
            json={"email": email, "password": password},
            verify=self.verify,
            timeout=self.timeout,
        )
        if res.status_code != 200:
            raise RuntimeError(f"Open WebUI login failed (HTTP {res.status_code}).")
        self._token = res.json()["token"]
        self._token_ts = time.time()
        return self._token

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.token()}",
            "Content-Type": "application/json",
        }

    # endpoints
    def chat_completions_v1(self, payload: dict) -> dict:
        """OpenAI-compatible endpoint {base}/v1/chat/completions (LLM-Wiki agent)."""
        r = requests.post(
            f"{self.base_url}/v1/chat/completions",
            headers=self._headers(),
            json=payload,
            verify=self.verify,
            timeout=self.timeout,
        )
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:500]}")
        return r.json()

    def chat_with_sources(self, model: str, question: str,
                          system_prompt: str | None = None) -> dict:
        """
        Native Open WebUI endpoint {base}/chat/completions (no /v1), which
        applies the knowledge collection attached to the custom model and
        returns RAG metadata.

        Returns {"reply": str|None, "sources": [str], "distances": [float]}.
        No sampling parameters are sent; the custom model's settings apply.
        """
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": question})
        data = {"model": model, "messages": messages, "files": []}

        r = requests.post(
            f"{self.base_url}/chat/completions",
            headers=self._headers(),
            json=data,
            verify=self.verify,
            timeout=self.timeout,
        )
        result = {"reply": None, "sources": [], "distances": []}
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:500]}")

        body = r.json()
        result["reply"] = body["choices"][0]["message"]["content"]
        # File names (deduplicated per source block) and distances.
        for source_block in body.get("sources", []):
            seen = set()
            for meta in source_block.get("metadata", []):
                name = meta.get("name") or meta.get("source")
                if name and name not in seen:
                    result["sources"].append(name)
                    seen.add(name)
            result["distances"] = source_block.get("distances", [])
        return result
