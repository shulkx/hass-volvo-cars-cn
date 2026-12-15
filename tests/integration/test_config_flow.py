"""Tests for the config flow."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.volvo_cars_cn.api.account import Vehicle
from custom_components.volvo_cars_cn.api.auth import LoginResult, TokenSet
from custom_components.volvo_cars_cn.api.errors import (
    AuthenticationError,
    CannotConnectError,
    ServiceError,
)
from custom_components.volvo_cars_cn.const import (
    CONF_PHONE,
    CONF_TOKENS,
    CONF_VEHICLE_NAMES,
    DOMAIN,
)
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_NAME, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import TEST_ACCOUNT_ID, TEST_PHONE, TEST_TOKENS, TEST_VIN, TEST_VIN_2

USER_INPUT = {CONF_PHONE: "+86 138 0013 8000", CONF_PASSWORD: "secret"}


@pytest.fixture(autouse=True)
def mock_setup_entry() -> AsyncMock:
    """Do not set the entry up after the flow."""
    with patch(
        "custom_components.volvo_cars_cn.async_setup_entry", return_value=True
    ) as mock:
        yield mock


@pytest.mark.usefixtures("mock_account", "mock_grpc")
async def test_user_flow(hass: HomeAssistant, mock_iam: MagicMock) -> None:
    """Log in and create the entry."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "138****8000"
    assert result["result"].unique_id == TEST_ACCOUNT_ID
    assert result["data"] == {
        CONF_PHONE: TEST_PHONE,
        CONF_TOKENS: TEST_TOKENS.as_dict(),
        CONF_VEHICLE_NAMES: {},
    }
    mock_iam.async_login.assert_awaited_once_with(TEST_PHONE, "secret")


@pytest.mark.usefixtures("mock_account", "mock_grpc")
async def test_user_flow_without_account_id(hass: HomeAssistant, mock_iam: MagicMock) -> None:
    """Fall back to the phone number when the login has no account ID."""
    mock_iam.async_login.return_value = LoginResult(TEST_TOKENS, None)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == TEST_PHONE


@pytest.mark.usefixtures("mock_account", "mock_grpc", "mock_iam")
async def test_invalid_phone(hass: HomeAssistant) -> None:
    """A phone number with letters is rejected before logging in."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PHONE: "abc", CONF_PASSWORD: "secret"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_PHONE: "invalid_phone"}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (AuthenticationError("wrong password"), "invalid_auth"),
        (CannotConnectError("down"), "cannot_connect"),
        (RuntimeError("boom"), "unknown"),
    ],
)
@pytest.mark.usefixtures("mock_account", "mock_grpc")
async def test_login_errors(
    hass: HomeAssistant, mock_iam: MagicMock, error: Exception, reason: str
) -> None:
    """Login errors are shown, and the user can try again."""
    mock_iam.async_login.side_effect = error
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": reason}

    mock_iam.async_login.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.usefixtures("mock_account", "mock_grpc")
async def test_refused_login_shows_server_message(
    hass: HomeAssistant, mock_iam: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    """The API refuses a wrong password and other problems alike: show what it said."""
    mock_iam.async_login.side_effect = AuthenticationError(
        "refused", code="App900028", server_message="网络异常，请重试"
    )
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["description_placeholders"] == {"server_message": "-"}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    assert result["errors"] == {"base": "invalid_auth"}
    assert result["description_placeholders"] == {"server_message": "网络异常，请重试 (App900028)"}
    assert "Login refused: code App900028" in caplog.text
    assert USER_INPUT[CONF_PASSWORD] not in caplog.text


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (AuthenticationError("revoked"), "cars_failed"),
        (CannotConnectError("down"), "cars_failed"),
        (RuntimeError("boom"), "unknown"),
    ],
)
@pytest.mark.usefixtures("mock_iam")
async def test_car_list_errors(
    hass: HomeAssistant,
    mock_account: MagicMock,
    mock_grpc: MagicMock,
    error: Exception,
    reason: str,
) -> None:
    """Errors reading the car list are shown, and the gRPC client is closed."""
    vehicles = mock_account.async_get_vehicles.return_value
    mock_account.async_get_vehicles.side_effect = error
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": reason}
    mock_grpc.async_close.assert_awaited()

    mock_account.async_get_vehicles.side_effect = None
    mock_account.async_get_vehicles.return_value = vehicles
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY



@pytest.mark.usefixtures("mock_iam", "mock_grpc")
async def test_car_list_failure_shows_server_message(
    hass: HomeAssistant, mock_account: MagicMock, caplog: pytest.LogCaptureFixture
) -> None:
    """After a working login, a refused car list says so instead of blaming the password."""
    mock_account.async_get_vehicles.side_effect = AuthenticationError(
        "listBindCar: HTTP 401", code="APIG.0301", server_message="Incorrect authentication"
    )
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    assert result["errors"] == {"base": "cars_failed"}
    assert result["description_placeholders"] == {
        "server_message": "Incorrect authentication (APIG.0301)"
    }
    assert "reading the cars failed" in caplog.text


@pytest.mark.parametrize("vehicles", [[]])
@pytest.mark.usefixtures("mock_account", "mock_grpc", "mock_iam")
async def test_no_vehicles(hass: HomeAssistant) -> None:
    """An account without cars is not added."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_vehicles"


@pytest.mark.parametrize(
    ("vehicles", "nicknames"),
    [
        (
            [
                Vehicle(vin=TEST_VIN, series_name="XC60", licence_plate="TEST-PLATE-1"),
                Vehicle(vin=TEST_VIN_2, series_name="XC60"),
                Vehicle(vin="TESTVIN0000000003", series_name="XC60"),
            ],
            {"TESTVIN0000000003": "Snow"},
        )
    ],
)
@pytest.mark.usefixtures("mock_account", "mock_grpc", "mock_iam")
async def test_name_cars_with_the_same_name(hass: HomeAssistant) -> None:
    """Two cars would both be "Volvo XC60": the user names each of them."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "name_vehicle"
    assert result["description_placeholders"] == {"model": "XC60", "plate": "TEST-PLATE-1"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: " Work car "}
    )

    assert result["step_id"] == "name_vehicle"
    assert result["description_placeholders"] == {"model": "XC60", "plate": "-"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_NAME: " "})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_VEHICLE_NAMES] == {
        TEST_VIN: "Work car",
        TEST_VIN_2: "Volvo XC60",
    }


@pytest.mark.usefixtures("mock_account", "mock_grpc")
async def test_same_phone_aborts_before_login(
    hass: HomeAssistant, mock_iam: MagicMock, mock_config_entry: MockConfigEntry
) -> None:
    """A second login would sign the existing entry out, so do not log in."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    mock_iam.async_login.assert_not_awaited()


@pytest.mark.usefixtures("mock_account", "mock_grpc", "mock_iam")
async def test_same_account_aborts(hass: HomeAssistant) -> None:
    """The same account under another phone number is not added twice.

    The login signed the existing entry out, so it gets the new session and
    phone number.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=TEST_ACCOUNT_ID,
        data={CONF_PHONE: "008613900139000", CONF_TOKENS: {"access_token": "old"}},
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_PHONE] == TEST_PHONE
    assert entry.data[CONF_TOKENS] == TEST_TOKENS.as_dict()


@pytest.mark.usefixtures("mock_grpc", "mock_iam")
async def test_nickname_lookup_failed(hass: HomeAssistant, mock_account: MagicMock) -> None:
    """A failed nickname lookup suggests brand and series instead."""
    mock_account.async_get_nickname.side_effect = ServiceError("down")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)

    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.usefixtures("mock_account", "mock_grpc")
async def test_reauth(
    hass: HomeAssistant, mock_iam: MagicMock, mock_config_entry: MockConfigEntry
) -> None:
    """Log in again with the same phone number; a wrong password can be retried."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert result["description_placeholders"]["phone"] == "138****8000"

    mock_iam.async_login.side_effect = AuthenticationError("wrong password")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "wrong"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}

    mock_iam.async_login.side_effect = None
    mock_iam.async_login.return_value = LoginResult(
        TokenSet("new-access", "new-refresh", "new-global"), TEST_ACCOUNT_ID
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "secret"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_TOKENS]["access_token"] == "new-access"
    assert mock_config_entry.data[CONF_PHONE] == TEST_PHONE
    mock_iam.async_login.assert_awaited_with(TEST_PHONE, "secret")


@pytest.mark.usefixtures("mock_account", "mock_grpc")
async def test_reauth_other_account(
    hass: HomeAssistant, mock_iam: MagicMock, mock_config_entry: MockConfigEntry
) -> None:
    """The login must belong to the same account."""
    mock_config_entry.add_to_hass(hass)
    mock_iam.async_login.return_value = LoginResult(TEST_TOKENS, "someone-else")
    result = await mock_config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "secret"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"
