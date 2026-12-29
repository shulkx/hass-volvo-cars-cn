"""Central lock."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from homeassistant.components.lock import (
    DOMAIN as LOCK_DOMAIN,
    LockEntity,
    LockEntityDescription,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import VolvoConfigEntry
from .api.commands import CommandResult
from .api.proto import exterior_pb2, invocation_pb2
from .api.services import DataSource
from .const import DOMAIN
from .entity import (
    VolvoEntityDescription,
    VolvoTargetEntity,
    async_add_vehicle_entities,
)

PARALLEL_UPDATES = 1

LockStatus = exterior_pb2.Exterior.LockStatus

# Unlock answer while a ready-to-unlock window is open already. Its deadline
# is just this answer plus two minutes; the car keeps the window it has.
SERVICE_ALREADY_ONGOING = "SERVICE_ALREADY_ONGOING"

# Messages for failed locks, in place of the generic ones.
LOCK_ERROR_KEYS = {
    "invocation_specific_error": "lock_door_open",
    "unknown_car_error": "lock_failed",
}


@dataclass(frozen=True, kw_only=True)
class VolvoLockEntityDescription(VolvoEntityDescription, LockEntityDescription):
    """Describes the Volvo lock."""


LOCK_DESCRIPTION = VolvoLockEntityDescription(
    key="lock", translation_key="lock", source=DataSource.EXTERIOR
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the lock of each car."""
    async_add_vehicle_entities(
        hass, entry, async_add_entities, LOCK_DOMAIN, (LOCK_DESCRIPTION,), VolvoLock
    )


class VolvoLock(VolvoTargetEntity, LockEntity):
    """The car's central lock.

    Unlocking shows "unlocking" until the server confirms the command. Cars
    that answer with "ready to unlock" then show "unlocked" for the two
    minutes in which pulling the tailgate handle unlocks them, since anyone
    can open the car then; if nobody does, they show "locked" again. Like
    the official app, which shows "ready to unlock" for that time.

    Such a car takes a lock command in the window but never carries it out,
    so locking is refused until the window ends. Unlocking again does not
    extend the window.

    A door left open makes locking fail with a command-specific error, which
    the official app explains as an open door. Some cars answer with an
    unknown car error instead (seen with the driver's door open), after
    locking the other doors and arming the alarm; the message for that case
    says to close the doors and try again.
    """

    entity_description: VolvoLockEntityDescription
    state_message: exterior_pb2.Exterior

    @property
    def reported_state(self) -> bool | None:
        """Whether the car reported itself locked."""
        status = self.state_message.central_lock
        if status == LockStatus.LOCK_STATUS_LOCKED:
            return True
        if status == LockStatus.LOCK_STATUS_UNLOCKED:
            return False
        return None

    @property
    def is_locked(self) -> bool | None:
        """Locked as last reported; not while the car is ready to unlock."""
        if self.coordinator.ready_to_unlock_until is not None:
            return False
        return self.reported_state

    @property
    def is_locking(self) -> bool:
        """Lock command sent, not yet confirmed."""
        return self._target is True

    @property
    def is_unlocking(self) -> bool:
        """Unlock command sent, not yet confirmed."""
        return self._target is False

    async def async_lock(self, **kwargs: Any) -> None:
        """Lock the car."""
        if self.coordinator.ready_to_unlock_until is not None:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="lock_ready_to_unlock"
            )
        await self.async_request_state(
            True,
            self.coordinator.commands.async_lock,
            translation_keys=LOCK_ERROR_KEYS,
        )

    async def async_unlock(self, **kwargs: Any) -> None:
        """Unlock the car."""
        await self.async_request_state(False, self.coordinator.commands.async_unlock)

    @callback
    def _async_command_succeeded(self, target: bool, result: CommandResult) -> bool:
        if target:
            return False
        response = result.response
        if (
            not isinstance(response, invocation_pb2.UnlockResponse)
            or not response.ready_to_unlock_until
        ):
            return False  # unlocked directly: wait for the push
        self._clear_target()
        if (
            result.message == SERVICE_ALREADY_ONGOING
            and self.coordinator.ready_to_unlock_until is not None
        ):
            self.async_write_ha_state()  # keep the window the car keeps
            return True
        confirmed_ms = response.response.timestamp
        self.coordinator.async_start_ready_to_unlock(
            datetime.fromtimestamp(response.ready_to_unlock_until / 1000, UTC),
            since=(
                datetime.fromtimestamp(confirmed_ms / 1000, UTC)
                if confirmed_ms
                else dt_util.utcnow()
            ),
        )
        self.async_write_ha_state()
        return True
