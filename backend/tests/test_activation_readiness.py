
"""Unit tests for server-owned activation readiness.

All key material in this module is synthetic and test-only.
No database, runtime credentials or HTTP server is required.
"""

import base64

from dataclasses import FrozenInstanceError, asdict
from itertools import product

import pytest

from app.core.activation_readiness import (
    ActivationReadiness,
    evaluate_activation_readiness,
)


# ==========================================================
# Synthetic test keys
# ==========================================================

KEY_A = base64.urlsafe_b64encode(
    b"A" * 32
).decode("ascii")

KEY_B = base64.urlsafe_b64encode(
    b"B" * 32
).decode("ascii")


def evaluate(
    encryption_key=KEY_A,
    identifier_key=KEY_B,
    adapter_ready=True,
    activation_approved=False,
):
    return evaluate_activation_readiness(
        encryption_key=encryption_key,
        identifier_key=identifier_key,
        adapter_ready=adapter_ready,
        activation_approved=activation_approved,
    )


# ==========================================================
# Group A - Valid configuration (3 tests)
# ==========================================================

def test_valid_configuration_default_closed():
    result = evaluate()

    assert result.encryption_key_valid is True
    assert result.identifier_key_valid is True
    assert result.key_material_separated is True
    assert result.adapter_ready is True

    assert result.configuration_ready is True
    assert result.technical_ready is True

    assert result.activation_approved is False
    assert result.activation_ready is False


def test_explicit_approval_with_valid_configuration():
    result = evaluate(
        activation_approved=True
    )

    assert result.configuration_ready is True
    assert result.technical_ready is True
    assert result.activation_approved is True
    assert result.activation_ready is True


def test_valid_unpadded_identifier_key():
    result = evaluate(
        identifier_key=KEY_B.rstrip("=")
    )

    assert result.identifier_key_valid is True
    assert result.key_material_separated is True
    assert result.technical_ready is True
    assert result.activation_ready is False


# ==========================================================
# Group B - Invalid Fernet key (10 tests)
# ==========================================================

@pytest.mark.parametrize(
    "invalid_key",
    [
        None,
        "",
        "invalid",
        " ",
        KEY_A.rstrip("="),
        KEY_A + "=",
        KEY_A + "\n",
        "!" * 44,
        "é" * 44,
        base64.urlsafe_b64encode(
            b"A" * 31
        ).decode("ascii"),
    ],
)
def test_invalid_encryption_key_fails_closed(
    invalid_key,
):
    result = evaluate(
        encryption_key=invalid_key,
        activation_approved=True,
    )

    assert result.encryption_key_valid is False
    assert result.identifier_key_valid is True
    assert result.key_material_separated is False

    assert result.configuration_ready is False
    assert result.technical_ready is False
    assert result.activation_ready is False


# ==========================================================
# Group C - Invalid HMAC key (10 tests)
# ==========================================================

@pytest.mark.parametrize(
    "invalid_key",
    [
        None,
        "",
        "invalid",
        " ",
        KEY_B + "=",
        KEY_B + "\n",
        "!" * 43,
        "é" * 43,
        base64.urlsafe_b64encode(
            b"B" * 31
        ).decode("ascii"),
        base64.urlsafe_b64encode(
            b"B" * 33
        ).decode("ascii"),
    ],
)
def test_invalid_identifier_key_fails_closed(
    invalid_key,
):
    result = evaluate(
        identifier_key=invalid_key,
        activation_approved=True,
    )

    assert result.encryption_key_valid is True
    assert result.identifier_key_valid is False
    assert result.key_material_separated is False

    assert result.configuration_ready is False
    assert result.technical_ready is False
    assert result.activation_ready is False


# ==========================================================
# Group D - Key material separation (4 tests)
# ==========================================================

@pytest.mark.parametrize(
    "identifier_key",
    [
        KEY_A,
        KEY_A.rstrip("="),
    ],
)
def test_duplicate_key_material_fails_closed(
    identifier_key,
):
    result = evaluate(
        encryption_key=KEY_A,
        identifier_key=identifier_key,
        activation_approved=True,
    )

    assert result.encryption_key_valid is True
    assert result.identifier_key_valid is True

    assert result.key_material_separated is False
    assert result.configuration_ready is False
    assert result.technical_ready is False
    assert result.activation_ready is False


@pytest.mark.parametrize(
    "identifier_key",
    [
        KEY_B,
        KEY_B.rstrip("="),
    ],
)
def test_independent_key_material_is_accepted(
    identifier_key,
):
    result = evaluate(
        encryption_key=KEY_A,
        identifier_key=identifier_key,
    )

    assert result.key_material_separated is True
    assert result.configuration_ready is True
    assert result.technical_ready is True

    # Independent keys do not approve activation.
    assert result.activation_ready is False


# ==========================================================
# Group E - Adapter and strict Boolean (10 tests)
# ==========================================================

@pytest.mark.parametrize(
    "adapter_ready",
    [
        False,
        None,
        0,
        1,
        "true",
    ],
)
def test_adapter_must_be_explicitly_ready(
    adapter_ready,
):
    result = evaluate(
        adapter_ready=adapter_ready,
        activation_approved=True,
    )

    assert result.configuration_ready is True
    assert result.adapter_ready is False
    assert result.technical_ready is False
    assert result.activation_ready is False


@pytest.mark.parametrize(
    "approval",
    [
        False,
        None,
        0,
        1,
        "true",
    ],
)
def test_approval_must_be_explicit_boolean(
    approval,
):
    result = evaluate(
        activation_approved=approval,
    )

    assert result.technical_ready is True
    assert result.activation_approved is False
    assert result.activation_ready is False


# ==========================================================
# Group F - Complete Boolean truth table (32 tests)
# ==========================================================

@pytest.mark.parametrize(
    (
        "encryption_key_valid",
        "identifier_key_valid",
        "key_material_separated",
        "adapter_ready",
        "activation_approved",
    ),
    list(product([False, True], repeat=5)),
)
def test_readiness_truth_table(
    encryption_key_valid,
    identifier_key_valid,
    key_material_separated,
    adapter_ready,
    activation_approved,
):
    result = ActivationReadiness(
        encryption_key_valid=encryption_key_valid,
        identifier_key_valid=identifier_key_valid,
        key_material_separated=key_material_separated,
        adapter_ready=adapter_ready,
        activation_approved=activation_approved,
    )

    expected_configuration = all([
        encryption_key_valid,
        identifier_key_valid,
        key_material_separated,
    ])

    expected_technical = all([
        expected_configuration,
        adapter_ready,
    ])

    expected_activation = all([
        expected_technical,
        activation_approved,
    ])

    assert (
        result.configuration_ready
        is expected_configuration
    )

    assert (
        result.technical_ready
        is expected_technical
    )

    assert (
        result.activation_ready
        is expected_activation
    )


# ==========================================================
# Group G - Immutability and secret exposure (3 tests)
# ==========================================================

def test_readiness_result_is_immutable():
    result = evaluate()

    with pytest.raises(FrozenInstanceError):
        result.activation_approved = True

    assert result.activation_ready is False


def test_readiness_repr_does_not_expose_keys():
    result = evaluate()

    representation = repr(result)

    assert KEY_A not in representation
    assert KEY_B not in representation

    assert KEY_A.rstrip("=") not in representation
    assert KEY_B.rstrip("=") not in representation


def test_readiness_result_contains_only_booleans():
    result = evaluate()

    fields = asdict(result)

    assert set(fields) == {
        "encryption_key_valid",
        "identifier_key_valid",
        "key_material_separated",
        "adapter_ready",
        "activation_approved",
    }

    assert all(
        type(value) is bool
        for value in fields.values()
    )
