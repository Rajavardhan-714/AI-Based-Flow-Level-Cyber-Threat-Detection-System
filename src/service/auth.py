"""
Operator Authentication & Multi-User Identity Resolution (Phase 25 — AUTH-01)

Reads ``OPERATOR_API_TOKENS`` (JSON dict or ``token:operator_id,...``) or
``OPERATOR_API_TOKEN`` from environment. When unset/empty, local single-operator
mode resolves ``"operator"`` so existing single-operator tests remain green.
When configured, requires a matching Bearer or X-Operator-Token header using
constant-time comparison (``hmac.compare_digest``).
"""

from __future__ import annotations

import hmac
import json
import os

from fastapi import HTTPException, Request, status


def load_operator_tokens() -> dict[str, str]:
    """Return mapping of secret token -> operator_id from environment."""
    raw_multi = (os.getenv("OPERATOR_API_TOKENS") or "").strip()
    if raw_multi:
        if raw_multi.startswith("{"):
            try:
                parsed = json.loads(raw_multi)
            except json.JSONDecodeError as exc:
                raise RuntimeError(
                    "OPERATOR_API_TOKENS starts with '{' but is not valid JSON. "
                    "Use a JSON object ({\"token\": \"operator_id\"}) or a "
                    "comma-separated token list."
                ) from exc
            if isinstance(parsed, dict):
                return {
                    str(tok).strip(): str(op).strip() or "operator"
                    for tok, op in parsed.items()
                    if str(tok).strip()
                }
        tokens: dict[str, str] = {}
        for entry in raw_multi.split(","):
            entry = entry.strip()
            if not entry:
                continue
            if ":" in entry:
                tok, op = entry.split(":", 1)
                if tok.strip():
                    tokens[tok.strip()] = op.strip() or "operator"
            else:
                tokens[entry] = "operator"
        return tokens

    single = (os.getenv("OPERATOR_API_TOKEN") or "").strip()
    if single:
        return {single: "operator"}
    return {}


def _extract_bearer_or_header(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization")
    if auth_header:
        parts = auth_header.split(None, 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1].strip()
    alt = request.headers.get("X-Operator-Token")
    if alt:
        return alt.strip()
    return None


async def require_operator(request: Request) -> str:
    """FastAPI dependency returning the authenticated operator_id or raising 401."""
    tokens = load_operator_tokens()
    if not tokens:
        return "operator"

    presented = _extract_bearer_or_header(request)
    if not presented:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Operator authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    matched_operator: str | None = None
    for expected_token, operator_id in tokens.items():
        if hmac.compare_digest(presented, expected_token):
            matched_operator = operator_id

    if matched_operator is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid operator token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return matched_operator
