"""Central lock."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.lock import LockEntity, LockEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import VolvoConfigEntry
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
    """The car's central lock."""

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
        """Locked as last reported."""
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
