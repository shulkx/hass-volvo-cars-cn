"""Central lock."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from homeassistant.components.lock import LockEntity, LockEntityDescription
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import VolvoConfigEntry
from .api.commands import CommandResult
from .api.proto import exterior_pb2
from .api.services import DataSource
from .entity import VolvoEntityDescription, VolvoTargetEntity

PARALLEL_UPDATES = 1

LockStatus = exterior_pb2.Exterior.LockStatus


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
    async_add_entities(
        VolvoLock(coordinator, LOCK_DESCRIPTION)
        for coordinator in entry.runtime_data.coordinators.values()
    )


class VolvoLock(VolvoTargetEntity, LockEntity):
    """The car's central lock.

    Unlocking shows "unlocking" until the server confirms the command. Cars
    that answer with "ready to unlock" then show "unlocked" for the two
    minutes in which pulling the tailgate handle unlocks them, since anyone
    can open the car then; if nobody does, they show "locked" again. Like
    the official app, which shows "ready to unlock" for that time.
    """

    entity_description: VolvoLockEntityDescription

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
        await self.async_request_state(
            True,
            self.coordinator.commands.async_lock,
            translation_keys={"invocation_specific_error": "lock_door_open"},
        )

    async def async_unlock(self, **kwargs: Any) -> None:
        """Unlock the car."""
        await self.async_request_state(False, self.coordinator.commands.async_unlock)

    @callback
    def _async_command_succeeded(self, target: bool, result: CommandResult) -> bool:
        if target:
            # Locking ends a ready-to-unlock window.
            self.coordinator.async_end_ready_to_unlock()
            return False
        until_ms = getattr(result.response, "ready_to_unlock_until", 0)
        if not until_ms:
            return False  # unlocked directly: wait for the push
        self._clear_target()
        self.coordinator.async_start_ready_to_unlock(
            datetime.fromtimestamp(until_ms / 1000, UTC)
        )
        self.async_write_ha_state()
        return True
