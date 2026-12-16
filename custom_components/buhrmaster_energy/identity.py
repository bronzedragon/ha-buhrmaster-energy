"""Privacy-preserving account identity validation."""
import re


def identity_status(saved: str | None, observed: str) -> str:
    """Return a non-sensitive reason code; never accept a different account."""
    if not saved:
        return "saved_identity_missing"
    if not isinstance(saved, str) or re.fullmatch(r"[0-9a-f]{64}", saved) is None:
        return "saved_identity_format_invalid"
    if saved != observed:
        return "account_fingerprint_mismatch"
    return "matched"
