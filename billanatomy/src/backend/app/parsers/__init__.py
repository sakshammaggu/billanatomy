"""Email and PDF receipt parsers and sender/parser registry."""

from app.parsers.registry import (
    PARSER_REGISTRY,
    EmailParserProtocol,
    SenderClassification,
    build_gmail_sender_query,
    classify_email,
    extract_sender_email,
    get_active_catalog_services,
    get_known_sender_domains,
    get_known_senders,
    get_parser,
    list_registered_services,
    register_parser,
    unregister_parser,
)

__all__ = [
    "EmailParserProtocol",
    "PARSER_REGISTRY",
    "SenderClassification",
    "build_gmail_sender_query",
    "classify_email",
    "extract_sender_email",
    "get_active_catalog_services",
    "get_known_sender_domains",
    "get_known_senders",
    "get_parser",
    "list_registered_services",
    "register_parser",
    "unregister_parser",
]
