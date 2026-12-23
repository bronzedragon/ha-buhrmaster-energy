"""Identity validation does not permit implicit account rebinding."""
import pytest
from custom_components.buhrmaster_energy.identity import identity_status


@pytest.mark.parametrize(("saved", "observed", "expected"), [
    ("a" * 64, "a" * 64, "matched"),
    ("a" * 64, "b" * 64, "account_fingerprint_mismatch"),
    (None, "a" * 64, "saved_identity_missing"),
    ("", "a" * 64, "saved_identity_missing"),
    ("legacy-id", "a" * 64, "saved_identity_format_invalid"),
])
def test_identity_status(saved, observed, expected):
    assert identity_status(saved, observed) == expected

from hashlib import sha256
from custom_components.buhrmaster_energy.identity import stable_selector_key, verified_stable_key
from custom_components.buhrmaster_energy.api import account_identity


OLD = "1234-123456-1-PROPANE"
NEW = "9876-123456-1-OIL"
OTHER = "9876-123456-2-OIL"
LEGACY = sha256(OLD.encode()).hexdigest()
CURRENT = sha256(NEW.encode()).hexdigest()
STABLE = stable_selector_key(OLD)


def test_stable_identity_ignores_mutable_metadata():
    assert STABLE is not None
    assert STABLE == stable_selector_key(NEW, "123456-1 - Oil - Example")
    assert STABLE != stable_selector_key(OTHER)
    assert stable_selector_key(NEW, "123456-2 - Oil - Example") is None
    assert stable_selector_key("unverified") is None


def test_legacy_migration_requires_proof():
    assert verified_stable_key(LEGACY, None, CURRENT, STABLE) is None
    assert verified_stable_key(LEGACY, None, LEGACY, STABLE) == STABLE
    assert verified_stable_key(LEGACY, None, CURRENT, STABLE, OLD) == STABLE
    assert verified_stable_key(LEGACY, None, CURRENT, STABLE, NEW) is None
    assert verified_stable_key(LEGACY, None, CURRENT, stable_selector_key(OTHER), OLD) is None
    assert verified_stable_key(LEGACY, None, CURRENT, None, OLD) is None


def test_bound_account_never_rebinds():
    assert verified_stable_key(LEGACY, STABLE, CURRENT, STABLE) == STABLE
    assert verified_stable_key(LEGACY, STABLE, LEGACY, stable_selector_key(OTHER), OLD) is None
    assert verified_stable_key(LEGACY, STABLE, LEGACY, None) is None


def test_portal_label_corroboration():
    html = f'<select name="xchange_account"><option value="{NEW}">123456-1 - Oil - Example</option></select>'
    assert account_identity(html) == (CURRENT, STABLE)
    assert account_identity(html.replace('123456-1 - Oil', '123456-2 - Oil')) == (CURRENT, None)


@pytest.mark.parametrize(("saved", "saved_stable", "observed", "observed_stable", "expected"), [
    (LEGACY, STABLE, CURRENT, STABLE, "matched"),
    (LEGACY, STABLE, CURRENT, None, "stable_identity_unverifiable"),
    (LEGACY, STABLE, LEGACY, None, "stable_identity_unverifiable"),
    (LEGACY, STABLE, CURRENT, "malformed", "stable_identity_unverifiable"),
    (LEGACY, STABLE, CURRENT, stable_selector_key(OTHER), "stable_account_mismatch"),
    (LEGACY, "", CURRENT, STABLE, "saved_stable_identity_invalid"),
    (LEGACY, None, LEGACY, None, "matched"),
    (LEGACY, None, LEGACY, STABLE, "matched"),
    (LEGACY, None, CURRENT, None, "stable_identity_unverifiable"),
    (LEGACY, None, CURRENT, STABLE, "account_fingerprint_mismatch"),
    (None, None, CURRENT, STABLE, "saved_identity_missing"),
])
def test_refresh_identity_status(saved, saved_stable, observed, observed_stable, expected):
    from custom_components.buhrmaster_energy.identity import refresh_identity_status
    assert refresh_identity_status(saved, saved_stable, observed, observed_stable) == expected
