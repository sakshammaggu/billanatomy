"""Known sender classification registry and email parser registry backed by SERVICE_CATALOG."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal, Protocol, runtime_checkable

from app.models.catalog import SERVICE_CATALOG, ServiceDefinition
from app.models.enums import ServiceStatus
from app.parsers.base import (
    DEFAULT_RECEIPT_SUBJECT_KEYWORDS,
    decode_rfc2047,
    extract_sender_email,
)

if TYPE_CHECKING:
    from app.models.bill import Bill

RECEIPT_SUBJECT_KEYWORDS: tuple[str, ...] = DEFAULT_RECEIPT_SUBJECT_KEYWORDS


@dataclass(frozen=True, slots=True)
class SenderClassification:
    """Result of matching an email sender and subject against SERVICE_CATALOG."""

    service: str
    vertical: str
    matched_sender: str
    match_reason: Literal["exact_sender", "domain_receipt"]
    is_active: bool


@runtime_checkable
class EmailParserProtocol(Protocol):
    """Structural interface implemented by service-specific HTML email parsers (PR 5+)."""

    service_name: str
    vertical: str

    async def can_parse(self, sender: str, subject: str) -> bool:
        """Return whether this parser handles the given email sender/subject."""
        ...

    async def parse(
        self,
        html_content: str,
        subject: str,
        received_at: datetime,
    ) -> Bill | None:
        """Extract a structured Bill from email HTML, or None if not a bill."""
        ...


PARSER_REGISTRY: dict[str, EmailParserProtocol] = {}


def register_parser(
    parser_or_service: EmailParserProtocol | str,
    parser: EmailParserProtocol | None = None,
) -> None:
    """Register an email parser instance by service slug (supports 1-arg or 2-arg call)."""
    if isinstance(parser_or_service, str):
        if parser is None:
            raise ValueError("Parser instance must be provided when registering by service name.")
        service_key = parser_or_service.strip().lower()
        target_parser = parser
    else:
        target_parser = parser_or_service
        service_key = str(target_parser.service_name).strip().lower()

    if not service_key:
        raise ValueError("Parser service_name cannot be blank.")
    PARSER_REGISTRY[service_key] = target_parser


def unregister_parser(service: str) -> None:
    """Remove a registered parser by service slug (primarily for isolated tests)."""
    PARSER_REGISTRY.pop(service.strip().lower(), None)


def get_parser(service: str) -> EmailParserProtocol | None:
    """Return the registered HTML email parser for a service slug, if present."""
    return PARSER_REGISTRY.get(service.strip().lower())


def list_registered_services() -> list[str]:
    """Return sorted service slugs that currently have a registered email parser."""
    return sorted(PARSER_REGISTRY.keys())


def get_active_catalog_services() -> list[ServiceDefinition]:
    """Return active catalog services that define one or more known email senders."""
    return [
        definition
        for definition in SERVICE_CATALOG.values()
        if definition.status == ServiceStatus.ACTIVE and bool(definition.known_senders)
    ]


def get_known_senders(*, active_only: bool = True) -> dict[str, ServiceDefinition]:
    """Map normalized known sender addresses to their canonical ServiceDefinition."""
    mapping: dict[str, ServiceDefinition] = {}
    for definition in SERVICE_CATALOG.values():
        if active_only and definition.status != ServiceStatus.ACTIVE:
            continue
        for addr in definition.known_senders:
            cleaned = addr.strip().lower()
            if cleaned:
                mapping[cleaned] = definition
    return mapping


def get_known_sender_domains(*, active_only: bool = True) -> dict[str, ServiceDefinition]:
    """Map sender domains from SERVICE_CATALOG to their ServiceDefinition."""
    domains: dict[str, ServiceDefinition] = {}
    for addr, definition in get_known_senders(active_only=active_only).items():
        if "@" not in addr:
            continue
        domain = addr.rsplit("@", 1)[1].strip().lower()
        if domain:
            domains.setdefault(domain, definition)
    return domains


def _decode_rfc2047(raw_value: str) -> str:
    """Decode RFC 2047 MIME-encoded header text safely."""
    return decode_rfc2047(raw_value)


def _subject_indicates_receipt(subject: str) -> bool:
    """Return True if an email subject contains common receipt/order keywords."""
    lowered = decode_rfc2047(subject).lower()
    return any(keyword in lowered for keyword in RECEIPT_SUBJECT_KEYWORDS)


def classify_email(
    sender: str,
    subject: str = "",
    *,
    active_only: bool = True,
    has_pdf: bool = False,
) -> SenderClassification | None:
    """Classify an email sender/subject against active (or all) SERVICE_CATALOG entries."""
    sender_email = extract_sender_email(sender)
    if not sender_email:
        return None

    known_senders = get_known_senders(active_only=active_only)
    exact_match = known_senders.get(sender_email)
    if exact_match is not None:
        return SenderClassification(
            service=exact_match.id.value,
            vertical=exact_match.vertical.value,
            matched_sender=sender_email,
            match_reason="exact_sender",
            is_active=exact_match.is_active,
        )

    domain = sender_email.rsplit("@", 1)[1] if "@" in sender_email else ""
    if not domain:
        return None

    domain_match = get_known_sender_domains(active_only=active_only).get(domain)
    if domain_match is not None and (has_pdf or _subject_indicates_receipt(subject)):
        return SenderClassification(
            service=domain_match.id.value,
            vertical=domain_match.vertical.value,
            matched_sender=sender_email,
            match_reason="domain_receipt",
            is_active=domain_match.is_active,
        )

    return None


def build_gmail_sender_query(
    *,
    active_only: bool = True,
    days_back: int | None = None,
    custom_query: str | None = None,
) -> str:
    """Build a Gmail search query covering active catalog senders and optional date window."""
    if custom_query is not None and custom_query.strip():
        return custom_query.strip()

    senders = sorted(get_known_senders(active_only=active_only).keys())
    if not senders:
        raise ValueError("No known senders configured in active SERVICE_CATALOG.")

    sender_clause = f"from:({' OR '.join(senders)})"
    if days_back is not None:
        if days_back < 1:
            raise ValueError("days_back must be >= 1")
        return f"{sender_clause} newer_than:{days_back}d"
    return sender_clause


def resolve_parser_for_email(
    service: str,
) -> Any | None:
    """Return the registered parser for a classified service slug, if available."""
    return get_parser(service)


async def find_parser_for_email(
    sender: str,
    subject: str = "",
    *,
    active_only: bool = True,
    has_pdf: bool = False,
) -> EmailParserProtocol | None:
    """Classify an email by sender/subject and return a matching parser if it accepts the email."""
    classification = classify_email(
        sender,
        subject,
        active_only=active_only,
        has_pdf=has_pdf,
    )
    if classification is None:
        return None
    parser = get_parser(classification.service)
    if parser is None:
        return None
    if not await parser.can_parse(sender, subject):
        return None
    return parser


def register_default_parsers() -> list[str]:
    """Register all active Wave 1 HTML email parsers idempotently."""
    from app.parsers.blinkit import BlinkitEmailParser
    from app.parsers.district import DistrictEmailParser
    from app.parsers.uber import UberEmailParser
    from app.parsers.zomato import ZomatoEmailParser

    for parser_cls in (
        ZomatoEmailParser,
        UberEmailParser,
        BlinkitEmailParser,
        DistrictEmailParser,
    ):
        parser_instance = parser_cls()
        if parser_instance.service_name not in PARSER_REGISTRY:
            register_parser(parser_instance)
    return list_registered_services()
