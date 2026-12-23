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

# Verified in authenticated captures: provider code, account, location, product.
# Account and location are also present at the start of the displayed option label.
from hashlib import sha256

STABLE_ACCOUNT_KEY = "stable_account_key"
_SELECTOR = re.compile(r"([0-9]{4})-([0-9]{6})-([0-9]+)-([^\s]+)")


def stable_selector_key(selector: str, label: str | None = None) -> str | None:
    """Fingerprint the service account/location; retain leading zeros."""
    match = _SELECTOR.fullmatch(selector)
    if match is None:
        return None
    account, location = match.group(2, 3)
    if label is not None and not re.match(
        rf"^{re.escape(account)}-{re.escape(location)}\s+-\s+", label.strip()
    ):
        return None
    return sha256(f"buhrmaster:service:v1:{account}:{location}".encode()).hexdigest()


def verified_stable_key(saved, saved_stable, observed, observed_stable, original_selector=None):
    """Return a verified stable key, or None. Never accept an unrelated account.

    An existing stable binding takes precedence. Legacy entries can bind only
    on an exact selector hash match, or proof of the original selector hash
    plus the same independently corroborated live service account/location.
    """
    if identity_status(observed_stable, observed_stable) != "matched":
        return None
    if saved_stable is not None:
        return observed_stable if identity_status(saved_stable, observed_stable) == "matched" else None
    if identity_status(saved, observed) == "matched":
        return observed_stable
    if original_selector is not None:
        proof = original_selector.strip()
        if identity_status(saved, sha256(proof.encode()).hexdigest()) == "matched":
            if stable_selector_key(proof) == observed_stable:
                return observed_stable
    return None


def refresh_identity_status(saved, saved_stable, observed, observed_stable):
    """Distinguish unavailable live identity evidence from a confirmed mismatch.

    Missing corroboration is retryable, not evidence of a different account.
    No unverified snapshot is accepted for a previously stable-bound entry.
    """
    legacy = identity_status(saved, observed)
    live_verified = identity_status(observed_stable, observed_stable) == "matched"
    if saved_stable is not None:
        if identity_status(saved_stable, saved_stable) != "matched":
            return "saved_stable_identity_invalid"
        if not live_verified:
            return "stable_identity_unverifiable"
        if saved_stable != observed_stable:
            return "stable_account_mismatch"
        return "matched"
    if legacy == "account_fingerprint_mismatch" and not live_verified:
        return "stable_identity_unverifiable"
    return legacy
