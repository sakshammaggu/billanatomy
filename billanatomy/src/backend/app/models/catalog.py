"""Canonical vertical and service rollout catalog (Wave 1 active vs Wave 2 coming soon)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from app.models.enums import ServiceName, ServiceStatus, Vertical


class ServiceDefinition(BaseModel):
    """Immutable metadata describing a supported or upcoming service subsection."""

    model_config = ConfigDict(frozen=True)

    id: ServiceName
    label: str
    vertical: Vertical
    color: str
    status: ServiceStatus
    rollout_wave: int
    href: str
    known_senders: tuple[str, ...] = ()

    @property
    def is_active(self) -> bool:
        """Return whether the service is enabled in the current release wave."""
        return self.status == ServiceStatus.ACTIVE


SERVICE_CATALOG: dict[ServiceName, ServiceDefinition] = {
    ServiceName.ZOMATO: ServiceDefinition(
        id=ServiceName.ZOMATO,
        label="Zomato",
        vertical=Vertical.FOOD,
        color="#E23744",
        status=ServiceStatus.ACTIVE,
        rollout_wave=1,
        href="/food/zomato",
        known_senders=("no-reply@zomato.com", "noreply@zomato.com", "order@zomato.com"),
    ),
    ServiceName.SWIGGY: ServiceDefinition(
        id=ServiceName.SWIGGY,
        label="Swiggy",
        vertical=Vertical.FOOD,
        color="#FC8019",
        status=ServiceStatus.COMING_SOON,
        rollout_wave=2,
        href="/food/swiggy",
        known_senders=("noreply@swiggy.in", "no-reply@swiggy.in"),
    ),
    ServiceName.UBER: ServiceDefinition(
        id=ServiceName.UBER,
        label="Uber",
        vertical=Vertical.RIDES,
        color="#171717",
        status=ServiceStatus.ACTIVE,
        rollout_wave=1,
        href="/rides/uber",
        known_senders=("noreply@uber.com", "uber.india@uber.com"),
    ),
    ServiceName.RAPIDO: ServiceDefinition(
        id=ServiceName.RAPIDO,
        label="Rapido",
        vertical=Vertical.RIDES,
        color="#FFD700",
        status=ServiceStatus.COMING_SOON,
        rollout_wave=2,
        href="/rides/rapido",
        known_senders=("no-reply@rapido.bike", "noreply@rapido.bike"),
    ),
    ServiceName.BLINKIT: ServiceDefinition(
        id=ServiceName.BLINKIT,
        label="Blinkit",
        vertical=Vertical.QUICK_COMMERCE,
        color="#F7D94E",
        status=ServiceStatus.ACTIVE,
        rollout_wave=1,
        href="/quick-commerce/blinkit",
        known_senders=("no-reply@blinkit.com", "noreply@blinkit.com"),
    ),
    ServiceName.DISTRICT: ServiceDefinition(
        id=ServiceName.DISTRICT,
        label="District",
        vertical=Vertical.EVENTS,
        color="#2563EB",
        status=ServiceStatus.ACTIVE,
        rollout_wave=1,
        href="/events/district",
        known_senders=("noreply@district.in", "no-reply@district.in"),
    ),
    ServiceName.BOOKMYSHOW: ServiceDefinition(
        id=ServiceName.BOOKMYSHOW,
        label="BookMyShow",
        vertical=Vertical.EVENTS,
        color="#C0392B",
        status=ServiceStatus.COMING_SOON,
        rollout_wave=2,
        href="/events/bookmyshow",
        known_senders=("noreply@bookmyshow.com", "tickets@bookmyshow.com"),
    ),
    ServiceName.OTHER: ServiceDefinition(
        id=ServiceName.OTHER,
        label="Other",
        vertical=Vertical.OTHER,
        color="#A3A3A3",
        status=ServiceStatus.ACTIVE,
        rollout_wave=1,
        href="/other",
        known_senders=(),
    ),
}


def get_service_definition(service: str) -> ServiceDefinition | None:
    """Return catalog metadata for a known service slug, or None if custom/unknown."""
    normalized = service.strip().lower()
    try:
        key = ServiceName(normalized)
    except ValueError:
        return None
    return SERVICE_CATALOG.get(key)


def list_services(
    *,
    vertical: str | None = None,
    active_only: bool = False,
) -> list[ServiceDefinition]:
    """List catalog services filtered optionally by vertical and active rollout status."""
    normalized_vertical = vertical.strip().lower() if vertical is not None else None
    results: list[ServiceDefinition] = []
    for definition in SERVICE_CATALOG.values():
        if normalized_vertical is not None and definition.vertical.value != normalized_vertical:
            continue
        if active_only and not definition.is_active:
            continue
        results.append(definition)
    return results


def is_service_active(service: str) -> bool:
    """Return True if a service exists in the catalog and is active in the current wave."""
    definition = get_service_definition(service)
    return definition.is_active if definition is not None else False


def infer_vertical_for_service(service: str) -> str | None:
    """Return the default vertical slug for a catalog service, or None if unknown."""
    definition = get_service_definition(service)
    return definition.vertical.value if definition is not None else None
