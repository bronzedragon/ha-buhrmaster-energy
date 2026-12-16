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
