"""Email and PDF receipt parsers and sender/parser registry."""

from app.parsers.base import BaseEmailParser
from app.parsers.blinkit import BlinkitEmailParser
from app.parsers.district import DistrictEmailParser
from app.parsers.registry import (
    PARSER_REGISTRY,
    EmailParserProtocol,
    SenderClassification,
    build_gmail_sender_query,
    classify_email,
    extract_sender_email,
    find_parser_for_email,
    get_active_catalog_services,
    get_known_sender_domains,
    get_known_senders,
    get_parser,
    list_registered_services,
    register_default_parsers,
    register_parser,
    resolve_parser_for_email,
    unregister_parser,
)
from app.parsers.uber import UberEmailParser
from app.parsers.zomato import ZomatoEmailParser

register_default_parsers()

__all__ = [
    "BaseEmailParser",
    "BlinkitEmailParser",
    "DistrictEmailParser",
    "EmailParserProtocol",
    "PARSER_REGISTRY",
    "SenderClassification",
    "UberEmailParser",
    "ZomatoEmailParser",
    "build_gmail_sender_query",
    "classify_email",
    "extract_sender_email",
    "find_parser_for_email",
    "get_active_catalog_services",
    "get_known_sender_domains",
    "get_known_senders",
    "get_parser",
    "list_registered_services",
    "register_default_parsers",
    "register_parser",
    "resolve_parser_for_email",
    "unregister_parser",
]
