"""Config flow: log in with the official app account, reauthenticate, reconfigure.

Logging in takes over the account's only app session, so the phone app is
signed out. The integration never logs in again on its own: when the session
is lost (for example after logging in on the phone again), Home Assistant asks
the user to reauthenticate.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
import logging
from typing import Any

import probatio

from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
)
from homeassistant.const import CONF_NAME, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from . import VolvoConfigEntry
from .api.account import AccountClient, Vehicle
from .api.auth import (
    IamClient,
    LoginResult,
    TokenManager,
    TokenSet,
    describe_token,
    normalize_phone,
)
from .api.client import GrpcClient
from .api.errors import AuthenticationError, ServiceError, VolvoError
from .const import CONF_PHONE, CONF_TOKENS, CONF_VEHICLE_NAMES, DOMAIN
from .helpers import async_get_device_id

_LOGGER = logging.getLogger(__name__)

PASSWORD_SELECTOR = TextSelector(
    TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")
)

USER_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_PHONE): TextSelector(
            TextSelectorConfig(type=TextSelectorType.TEL, autocomplete="tel")
        ),
        probatio.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
    }
)

REAUTH_SCHEMA = probatio.Schema({probatio.Required(CONF_PASSWORD): PASSWORD_SELECTOR})


def mask_phone(phone: str) -> str:
    """Show a phone number like the official app does: 138****8000."""
    number = phone.removeprefix("0086")
    return f"{number[:3]}****{number[-4:]}"


class VolvoCarsCnConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config flow for Volvo Cars CN."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize."""
        self._phone = ""
        self._tokens: TokenSet | None = None
        self._default_names: dict[str, str] = {}
        self._to_name: list[Vehicle] = []
        self._chosen_names: dict[str, str] = {}
        # Shown in the login error: what the account API answered.
        self._server_message = "-"

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the phone number and password."""
        errors: dict[str, str] = {}
        if user_input is not None:
            tokens = await self._async_login_with_phone(user_input, errors)
            if tokens is not None:
                # The account is set up under another phone number, and this
                # login signed that entry out: hand it the new session.
                self._abort_if_unique_id_configured(
                    updates={CONF_PHONE: self._phone, CONF_TOKENS: tokens.as_dict()}
                )
                if (step := await self._async_load_vehicles(tokens, errors)) is not None:
                    return step

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, _typed_phone(user_input)),
            errors=errors,
            description_placeholders={"server_message": self._server_message},
        )

    async def async_step_name_vehicle(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user name cars whose default names are the same."""
        vehicle = self._to_name[0]
        if user_input is not None:
            name = user_input[CONF_NAME].strip() or self._default_names[vehicle.vin]
            self._chosen_names[vehicle.vin] = name
            self._to_name.pop(0)
            if not self._to_name:
                return self._async_create_entry()
            vehicle = self._to_name[0]

        return self.async_show_form(
            step_id="name_vehicle",
            data_schema=probatio.Schema(
                {probatio.Required(CONF_NAME, default=self._default_names[vehicle.vin]): str}
            ),
            description_placeholders={
                "model": " ".join(
                    part for part in (vehicle.model_year, vehicle.model) if part
                )
                or "-",
                "plate": vehicle.licence_plate or "-",
            },
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """The session was lost, usually because the phone app logged in again."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the password again."""
        entry = self._get_reauth_entry()
        phone: str = entry.data[CONF_PHONE]
        errors: dict[str, str] = {}
        if user_input is not None:
            result = await self._async_login(phone, user_input[CONF_PASSWORD], errors)
            if result is not None:
                await self.async_set_unique_id(result.account_id or phone)
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_TOKENS: result.tokens.as_dict()}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=REAUTH_SCHEMA,
            errors=errors,
            description_placeholders={
                "phone": mask_phone(phone),
                "server_message": self._server_message,
            },
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Log in again after the phone number or the password changed."""
        entry = self._get_reconfigure_entry()
        old_phone: str = entry.data[CONF_PHONE]
        errors: dict[str, str] = {}
        if user_input is not None:
            tokens = await self._async_login_with_phone(user_input, errors)
            if tokens is not None:
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    entry,
                    # Keep a title the user chose
                    title=(
                        mask_phone(self._phone)
                        if entry.title == mask_phone(old_phone)
                        else entry.title
                    ),
                    data_updates={CONF_PHONE: self._phone, CONF_TOKENS: tokens.as_dict()},
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                USER_SCHEMA,
                _typed_phone(user_input) or {CONF_PHONE: old_phone.removeprefix("0086")},
            ),
            errors=errors,
            description_placeholders={"server_message": self._server_message},
        )

    @callback
    def async_remove(self) -> None:
        """Ask for the password if the session was lost while the dialog was open.

        Home Assistant starts no reauthentication next to a reconfigure flow,
        and the streams that lost the session have stopped, so they do not ask
        again when the user closes the dialog without logging in. After a login
        the entry is reloading by now, so it is not in the state LOADED.
        """
        if self.source != SOURCE_RECONFIGURE:
            return
        entry: VolvoConfigEntry = self._get_reconfigure_entry()
        if entry.state is ConfigEntryState.LOADED and any(
            coordinator.auth_failed for coordinator in entry.runtime_data.coordinators.values()
        ):
            entry.async_start_reauth(self.hass)

    async def _async_login_with_phone(
        self, user_input: dict[str, Any], errors: dict[str, str]
    ) -> TokenSet | None:
        """Log in with the phone number and password from the form.

        Sets the flow's phone number and unique ID.
        """
        try:
            phone = normalize_phone(user_input[CONF_PHONE])
        except ValueError:
            errors[CONF_PHONE] = "invalid_phone"
            return None
        # Check before logging in: a second login would sign out the other
        # entry that already uses this account.
        self._async_abort_entries_match({CONF_PHONE: phone})
        result = await self._async_login(phone, user_input[CONF_PASSWORD], errors)
        if result is None:
            return None
        await self.async_set_unique_id(result.account_id or phone)
        self._phone = phone
        return result.tokens

    async def _async_login(
        self, phone: str, password: str, errors: dict[str, str]
    ) -> LoginResult | None:
        iam = IamClient(
            async_get_clientsession(self.hass), device_id=await async_get_device_id(self.hass)
        )
        try:
            return await iam.async_login(phone, password)
        except AuthenticationError as err:
            # The API refuses a wrong password and other problems alike, so
            # show and log what it said.
            _LOGGER.warning("Login refused: code %s: %s (%s)", err.code, err.server_message, err)
            self._server_message = _describe(err)
            errors["base"] = "invalid_auth"
        except VolvoError as err:
            _LOGGER.warning("Cannot log in: %s", err)
            errors["base"] = "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected error while logging in")
            errors["base"] = "unknown"
        return None

    async def _async_load_vehicles(
        self, tokens: TokenSet, errors: dict[str, str]
    ) -> ConfigFlowResult | None:
        """Read the cars and their names; ask for names when they clash."""
        iam = IamClient(
            async_get_clientsession(self.hass), device_id=await async_get_device_id(self.hass)
        )
        manager = TokenManager(iam, tokens)
        client = GrpcClient(manager)
        account = AccountClient(iam, manager, client)
        try:
            vehicles = await account.async_get_vehicles()
            names = {
                vehicle.vin: await _async_suggested_name(account, vehicle)
                for vehicle in vehicles
            }
        except VolvoError as err:
            # The login worked (and signed the phone app out); reading the
            # cars did not. Say so, with what the server answered and the
            # format (never the value) of the gRPC token.
            _LOGGER.warning(
                "Logged in, but reading the cars failed: %s. gRPC token: %s",
                err,
                describe_token(manager.tokens.grpc_token),
            )
            self._server_message = _describe(err)
            errors["base"] = "cars_failed"
            return None
        except Exception:
            _LOGGER.exception("Unexpected error while reading the cars")
            errors["base"] = "unknown"
            return None
        finally:
            await client.async_close()

        if not vehicles:
            return self.async_abort(reason="no_vehicles")
        self._tokens = manager.tokens
        self._default_names = names
        counts = Counter(names.values())
        self._to_name = [vehicle for vehicle in vehicles if counts[names[vehicle.vin]] > 1]
        if self._to_name:
            return await self.async_step_name_vehicle()
        return self._async_create_entry()

    def _async_create_entry(self) -> ConfigFlowResult:
        assert self._tokens is not None
        return self.async_create_entry(
            title=mask_phone(self._phone),
            data={
                CONF_PHONE: self._phone,
                CONF_TOKENS: self._tokens.as_dict(),
                CONF_VEHICLE_NAMES: self._chosen_names,
            },
        )


def _typed_phone(user_input: dict[str, Any] | None) -> dict[str, Any]:
    """Keep the phone number when the form is shown again, but not the password."""
    return {} if user_input is None else {CONF_PHONE: user_input[CONF_PHONE]}


def _describe(err: Exception) -> str:
    """What the server said, for the form: its message and code, else the error."""
    message = getattr(err, "server_message", None)
    if message:
        code = getattr(err, "code", None)
        return f"{message} ({code})" if code else message
    return str(err) or type(err).__name__


async def _async_suggested_name(account: AccountClient, vehicle: Vehicle) -> str:
    """The app nickname, else brand and series."""
    try:
        nickname = await account.async_get_nickname(vehicle.vin)
    except ServiceError as err:
        _LOGGER.debug("Cannot read a nickname: %s", err)
        return vehicle.default_name
    return nickname or vehicle.default_name
