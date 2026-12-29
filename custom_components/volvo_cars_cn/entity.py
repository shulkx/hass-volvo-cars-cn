"""Base entities for Volvo Cars CN."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
import logging
from typing import TYPE_CHECKING, Any

from google.protobuf.message import Message

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api.account import Vehicle
from .api.capabilities import Capability
from .api.client import mask_vin
from .api.commands import CommandResult
from .api.errors import (
    AuthenticationError,
    ClientClosedError,
    CommandError,
    NotSupportedError,
    VolvoError,
)
from .api.services import DataSource
from .const import CONFIRM_TIMEOUT, DOMAIN, MANUFACTURER
from .coordinator import VolvoVehicleCoordinator

if TYPE_CHECKING:
    from homeassistant.helpers.entity import Entity

    from . import VolvoConfigEntry

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class VolvoEntityDescription(EntityDescription):
    """Describes a Volvo entity.

    ``source`` is the state source the entity reads; None for entities that
    only send commands. ``capabilities`` are the flags of the capability table
    that the car needs for this entity; empty if every car has it. A car with
    the flag ``not_with`` has no use for the entity.
    ``reported_fn`` is for values that only some cars report and no flag
    covers: the entity is added once it returns True for the source's state.
    """

    source: DataSource | None = None
    capabilities: tuple[Capability, ...] = ()
    not_with: Capability | None = None
    reported_fn: Callable[[Any], bool] | None = None


def vehicle_unique_id(vehicle: Vehicle, description: VolvoEntityDescription) -> str:
    """Unique ID of a car's entity."""
    return f"{vehicle.vin}_{description.key}"


def vehicle_device_info(coordinator: VolvoVehicleCoordinator) -> DeviceInfo:
    """Device of a car."""
    vehicle = coordinator.vehicle
    return DeviceInfo(
        identifiers={(DOMAIN, vehicle.vin)},
        manufacturer=MANUFACTURER,
        model=vehicle.model,
        name=coordinator.device_name,
    )


@callback
def async_add_vehicle_entities[DescriptionT: VolvoEntityDescription](
    hass: HomeAssistant,
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    platform: str,
    descriptions: Iterable[DescriptionT],
    create: Callable[[VolvoVehicleCoordinator, DescriptionT], Entity],
) -> None:
    """Add the entities of each car, also of cars that come later."""
    account = entry.runtime_data.account
    known: set[str] = set()

    @callback
    def _async_check_vehicles() -> None:
        current = account.data.keys()
        new = current - known
        known.intersection_update(current)
        known.update(new)
        for vin in new:
            _async_add_vehicle(
                hass,
                entry,
                async_add_entities,
                platform,
                descriptions,
                create,
                account.data[vin],
            )

    _async_check_vehicles()
    entry.async_on_unload(account.async_add_listener(_async_check_vehicles))


@callback
def _async_add_vehicle[DescriptionT: VolvoEntityDescription](
    hass: HomeAssistant,
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    platform: str,
    descriptions: Iterable[DescriptionT],
    create: Callable[[VolvoVehicleCoordinator, DescriptionT], Entity],
    coordinator: VolvoVehicleCoordinator,
) -> None:
    """Add the entities a car supports.

    Like the official app, a function the capability table says the car lacks
    is not shown; an entity left from before is removed. If the table does not
    say, for example because it could not be read this time, a known car keeps
    the entities it has and a new car gets all of them.
    """
    registry = er.async_get(hass)
    ready: list[DescriptionT] = []
    waiting: list[DescriptionT] = []
    for description in descriptions:
        entity_id = registry.async_get_entity_id(
            platform, DOMAIN, vehicle_unique_id(coordinator.vehicle, description)
        )
        if (
            entity_id is not None
            and (known := registry.async_get(entity_id)) is not None
            and known.config_entry_id != entry.entry_id
        ):
            entity_id = None  # the same car through another account
        supported = coordinator.capabilities.supports(*description.capabilities)
        if description.not_with is not None and coordinator.capabilities.supports(
            description.not_with
        ):
            supported = False
        if supported is False and entity_id is not None:
            registry.async_remove(entity_id)
        if supported is None:
            supported = coordinator.is_new or entity_id is not None
        if not supported:
            continue
        if description.reported_fn is not None and entity_id is None:
            waiting.append(description)
        else:
            ready.append(description)
    async_add_entities(create(coordinator, description) for description in ready)
    if waiting:
        _async_add_when_reported(entry, async_add_entities, coordinator, waiting, create)


@callback
def _async_add_when_reported[DescriptionT: VolvoEntityDescription](
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    coordinator: VolvoVehicleCoordinator,
    waiting: list[DescriptionT],
    create: Callable[[VolvoVehicleCoordinator, DescriptionT], Entity],
) -> None:
    """Add each entity once the car has reported a value for it."""

    @callback
    def _async_check() -> None:
        reported = [
            description
            for description in waiting
            if description.source is not None
            and description.reported_fn is not None
            and coordinator.has_state(description.source)
            and description.reported_fn(coordinator.data[description.source])
        ]
        if reported:
            for description in reported:
                waiting.remove(description)
            async_add_entities(create(coordinator, description) for description in reported)

    entry.async_on_unload(coordinator.async_add_listener(_async_check))


class VolvoEntity(CoordinatorEntity[VolvoVehicleCoordinator]):
    """An entity of one car."""

    _attr_has_entity_name = True
    entity_description: VolvoEntityDescription

    def __init__(
        self, coordinator: VolvoVehicleCoordinator, description: VolvoEntityDescription
    ) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = vehicle_unique_id(coordinator.vehicle, description)
        self._attr_device_info = vehicle_device_info(coordinator)

    @property
    def available(self) -> bool:
        """Available once the car's state for this entity has arrived."""
        source = self.entity_description.source
        return super().available and (source is None or self.coordinator.has_state(source))

    @property
    def state_message(self) -> Message:
        """Latest state of this entity's source. Only use while available."""
        assert self.entity_description.source is not None
        return self.coordinator.data[self.entity_description.source]

    async def async_run_command(
        self,
        command: Callable[[], Awaitable[CommandResult]],
        *,
        translation_keys: Mapping[str, str] | None = None,
    ) -> CommandResult:
        """Send a command and wait for the car's final status.

        Failures become HomeAssistantError with a translated reason.
        ``translation_keys`` replaces the reason for this entity's command, for
        example "a door is open" instead of "command-specific error".
        """
        try:
            return await command()
        except CommandError as err:
            _LOGGER.debug(
                "Command for %s failed: %s (%s)",
                mask_vin(self.coordinator.vehicle.vin),
                err.status_name,
                err,
            )
            key = err.translation_key
            key = (translation_keys or {}).get(key, key)
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key=key) from err
        except AuthenticationError as err:
            self.coordinator.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from err
        except NotSupportedError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="not_supported"
            ) from err
        except ClientClosedError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="client_closed"
            ) from err
        except VolvoError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="command_failed"
            ) from err


class VolvoTargetEntity(VolvoEntity):
    """A lock or switch that shows the requested state until the car confirms it.

    After a command succeeds, the state push from the car normally follows
    within seconds. Until it arrives the entity shows the requested state (or
    locking/unlocking); if it does not arrive within CONFIRM_TIMEOUT, the
    entity falls back to the reported state and logs a warning.
    """

    _target: bool | None = None
    _cancel_timeout: CALLBACK_TYPE | None = None

    @property
    @abstractmethod
    def reported_state(self) -> bool | None:
        """The state the car last reported."""

    async def async_request_state(
        self,
        target: bool,
        command: Callable[[], Awaitable[CommandResult]],
        *,
        translation_keys: Mapping[str, str] | None = None,
    ) -> None:
        """Send the command for ``target`` and show the transition."""
        self._set_target(target)
        self.async_write_ha_state()
        result: CommandResult | None = None
        try:
            result = await self.async_run_command(command, translation_keys=translation_keys)
        finally:
            if result is None:
                self._clear_target()
                self.async_write_ha_state()
        if self._async_command_succeeded(target, result):
            return
        if self._target is None:
            return  # the state push arrived while the command ran
        if self.reported_state == target:
            self._clear_target()
            self.async_write_ha_state()
            return
        self._cancel_timeout = async_call_later(
            self.hass, CONFIRM_TIMEOUT, self._async_confirm_timeout
        )

    @callback
    def _async_command_succeeded(self, target: bool, result: CommandResult) -> bool:
        """React to the command's result before waiting for the state push.

        Return True when the result settles the state itself, so no
        confirmation is awaited.
        """
        return False

    @callback
    def _async_confirm_timeout(self, _now: datetime) -> None:
        self._cancel_timeout = None
        _LOGGER.warning(
            "%s: the car did not report the new state within %s seconds",
            self.entity_id,
            CONFIRM_TIMEOUT,
        )
        self._target = None
        self.async_write_ha_state()

    @callback
    def _set_target(self, target: bool | None) -> None:
        self._target = target
        if self._cancel_timeout is not None:
            self._cancel_timeout()
            self._cancel_timeout = None

    @callback
    def _clear_target(self) -> None:
        self._set_target(None)

    @callback
    def _handle_coordinator_update(self) -> None:
        if (
            self._target is not None
            and self.available
            and self.reported_state == self._target
        ):
            self._clear_target()
        super()._handle_coordinator_update()

    async def async_will_remove_from_hass(self) -> None:
        """Drop a pending transition."""
        self._clear_target()
        await super().async_will_remove_from_hass()
