"""Canonical vertical and service rollout catalog (Wave 1 active vs Wave 2 coming soon)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from app.models.enums import ServiceName, ServiceStatus, Vertical


class VerticalDefinition(BaseModel):
    """Immutable metadata describing a supported spending vertical."""

    model_config = ConfigDict(frozen=True)

    id: Vertical
    label: str
    color: str
    href: str
    target_pr: str


VERTICAL_CATALOG: dict[Vertical, VerticalDefinition] = {
    Vertical.FOOD: VerticalDefinition(
        id=Vertical.FOOD,
        label="Food",
        color="#0D9488",
        href="/food",
        target_pr="PR 10",
    ),
    Vertical.QUICK_COMMERCE: VerticalDefinition(
        id=Vertical.QUICK_COMMERCE,
        label="Quick Commerce",
        color="#2563EB",
        href="/quick-commerce",
        target_pr="PR 12",
    ),
    Vertical.RIDES: VerticalDefinition(
        id=Vertical.RIDES,
        label="Rides",
        color="#B45309",
        href="/rides",
        target_pr="PR 11",
    ),
    Vertical.EVENTS: VerticalDefinition(
        id=Vertical.EVENTS,
        label="Events",
        color="#7C3AED",
        href="/events",
        target_pr="PR 13",
    ),
    Vertical.TRAVEL: VerticalDefinition(
        id=Vertical.TRAVEL,
        label="Travel",
        color="#4338CA",
        href="/travel",
        target_pr="Post-Wave 1",
    ),
    Vertical.SUBSCRIPTIONS: VerticalDefinition(
        id=Vertical.SUBSCRIPTIONS,
        label="Subscriptions",
        color="#DB2777",
        href="/subscriptions",
        target_pr="Post-Wave 1",
    ),
    Vertical.SHOPPING: VerticalDefinition(
        id=Vertical.SHOPPING,
        label="Shopping",
        color="#EA580C",
        href="/shopping",
        target_pr="Post-Wave 1",
    ),
    Vertical.OTHER: VerticalDefinition(
        id=Vertical.OTHER,
        label="Other",
        color="#A3A3A3",
        href="/other",
        target_pr="PR 7",
    ),
}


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
    known_domains: tuple[str, ...] = ()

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
        known_domains=("zomato.com",),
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
        known_domains=("swiggy.in",),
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
        known_domains=("uber.com",),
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
        known_domains=("rapido.bike",),
    ),
    ServiceName.BLINKIT: ServiceDefinition(
        id=ServiceName.BLINKIT,
        label="Blinkit",
        vertical=Vertical.QUICK_COMMERCE,
        color="#F7D94E",
        status=ServiceStatus.ACTIVE,
        rollout_wave=1,
        href="/quick-commerce/blinkit",
        known_senders=(
            "no-reply@blinkit.com",
            "noreply@blinkit.com",
            "orders@blinkit.com",
            "info@blinkit.com",
            "invoice@blinkit.com",
            "invoices@blinkit.com",
            "receipts@blinkit.com",
            "support@blinkit.com",
            "care@blinkit.com",
            "no-reply@grofers.com",
            "no-reply@blinkcommerce.com",
        ),
        known_domains=("blinkit.com", "grofers.com", "blinkcommerce.com"),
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
        known_domains=("district.in",),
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
        known_domains=("bookmyshow.com",),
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


def get_vertical_definition(vertical: str) -> VerticalDefinition | None:
    """Return catalog metadata for a spending vertical slug, or None if unknown."""
    normalized = vertical.strip().lower()
    try:
        key = Vertical(normalized)
    except ValueError:
        return None
    return VERTICAL_CATALOG.get(key)


def list_verticals() -> list[VerticalDefinition]:
    """List all canonical spending verticals in display order."""
    return list(VERTICAL_CATALOG.values())
