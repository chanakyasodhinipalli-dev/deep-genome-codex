"""Security utilities for encryption, input sanitization, and ABAC.

Provides AES-256-GCM encryption for sensitive fields, input sanitization
for MCP tool parameters, and Attribute-Based Access Control (ABAC) for
fine-grained authorization beyond simple roles.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import logging
import os
import re
import secrets
import socket
import string
import unicodedata
from typing import Any
from urllib.parse import urlparse

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from services.core.config import BaseServiceSettings

# ── AES-256 Encryption ──────────────────────────────────────────────


class FieldEncryptor:
    """AES-256-GCM encryption for sensitive database fields.

    Uses a 256-bit key derived from the application secret. Each
    encryption produces a unique nonce so identical plaintexts yield
    different ciphertexts.
    """

    def __init__(self, secret_key: str) -> None:
        key_bytes = hashlib.sha256(secret_key.encode()).digest()
        self._aesgcm = AESGCM(key_bytes)

    def encrypt(self, plaintext: str) -> str:
        """Encrypt a string and return a base64-encoded nonce+ciphertext."""
        nonce = os.urandom(12)
        ct = self._aesgcm.encrypt(nonce, plaintext.encode(), None)
        return base64.urlsafe_b64encode(nonce + ct).decode()

    def decrypt(self, token: str) -> str:
        """Decrypt a base64-encoded nonce+ciphertext back to plaintext."""
        raw = base64.urlsafe_b64decode(token.encode())
        nonce, ct = raw[:12], raw[12:]
        return self._aesgcm.decrypt(nonce, ct, None).decode()


_encryptor: FieldEncryptor | None = None


def get_encryptor(settings: BaseServiceSettings) -> FieldEncryptor:
    """Return a module-level encryptor, initialised lazily."""
    global _encryptor  # noqa: PLW0603
    if _encryptor is None:
        key = getattr(settings, "encryption_key", "") or "default-dev-key-change-in-production"
        _encryptor = FieldEncryptor(key)
    return _encryptor


# ── API Key Generation ──────────────────────────────────────────────

API_KEY_PREFIX = "dgr_"
API_KEY_LENGTH = 48


def generate_api_key() -> tuple[str, str, str]:
    """Generate an API key and return (full_key, key_prefix, key_hash).

    The full key is shown to the user once. The prefix (first 8 chars)
    is stored for identification. The SHA-256 hash is stored for lookup.
    """
    alphabet = string.ascii_letters + string.digits
    random_part = "".join(secrets.choice(alphabet) for _ in range(API_KEY_LENGTH))
    full_key = f"{API_KEY_PREFIX}{random_part}"
    key_prefix = full_key[:12]
    key_hash = hashlib.sha256(full_key.encode()).hexdigest()
    return full_key, key_prefix, key_hash


def hash_api_key(key: str) -> str:
    """Hash an API key for lookup."""
    return hashlib.sha256(key.encode()).hexdigest()


def hash_token(token: str) -> str:
    """Hash a session/refresh token for storage."""
    return hashlib.sha256(token.encode()).hexdigest()


# ── Input Sanitization ──────────────────────────────────────────────

# Patterns that indicate path traversal attempts
_PATH_TRAVERSAL_PATTERNS = [
    re.compile(r"\.\./"),
    re.compile(r"\.\.\\"),
    re.compile(r"%2e%2e[/\\]", re.IGNORECASE),
    re.compile(r"%252e%252e", re.IGNORECASE),
    re.compile(r"~[/\\]"),
]

# Patterns that indicate code injection attempts
_CODE_INJECTION_PATTERNS = [
    re.compile(r";\s*(?:import|from|exec|eval|__import__)\b"),
    re.compile(r"\b(?:exec|eval|compile|getattr|setattr|delattr)\s*\("),
    re.compile(r"__(?:builtins|import|class|subclasses|globals|locals)__"),
    re.compile(r"\bos\.(?:system|popen|exec|spawn)"),
    re.compile(r"\bsubprocess\b"),
    re.compile(r"\bsocket\b"),
    re.compile(r"\bopen\s*\(.+['\"]w"),
    re.compile(r"(?:rm|del|drop|truncate)\s+(?:-rf?|--force)", re.IGNORECASE),
]

# SQL injection patterns
_SQL_INJECTION_PATTERNS = [
    re.compile(r"(?:--|;)\s*(?:DROP|ALTER|DELETE|UPDATE|INSERT|UNION|SELECT)\b", re.IGNORECASE),
    re.compile(r"'\s*(?:OR|AND)\s+\d+\s*=\s*\d+", re.IGNORECASE),
    re.compile(r"UNION\s+(?:ALL\s+)?SELECT", re.IGNORECASE),
    re.compile(r";\s*(?:DROP|ALTER|TRUNCATE)\s+TABLE", re.IGNORECASE),
]

# Valid biological sequence characters
_VALID_PROTEIN_CHARS = set("ACDEFGHIKLMNPQRSTVWXY*-")
_VALID_DNA_CHARS = set("ACGTNRYSWKMBDHV-")
_VALID_RNA_CHARS = set("ACGURNRYSWKMBDHV-")


class SanitizationError(ValueError):
    """Raised when input fails sanitization checks."""


def sanitize_string(value: str, max_length: int = 10000, field_name: str = "input") -> str:
    """Sanitize a general string input.

    - Strips leading/trailing whitespace
    - Normalizes Unicode (NFC)
    - Rejects null bytes
    - Enforces max length
    """
    if "\x00" in value:
        raise SanitizationError(f"{field_name} contains null bytes")
    value = unicodedata.normalize("NFC", value.strip())
    if len(value) > max_length:
        raise SanitizationError(f"{field_name} exceeds maximum length of {max_length}")
    return value


def sanitize_path(value: str, field_name: str = "path") -> str:
    """Sanitize a file path parameter to prevent path traversal."""
    value = sanitize_string(value, max_length=1024, field_name=field_name)
    for pattern in _PATH_TRAVERSAL_PATTERNS:
        if pattern.search(value):
            raise SanitizationError(f"{field_name} contains path traversal sequence")
    # Reject absolute paths
    if value.startswith("/") or (len(value) > 1 and value[1] == ":"):
        raise SanitizationError(f"{field_name} must be a relative path")
    return value


def sanitize_code_input(value: str, field_name: str = "input") -> str:
    """Sanitize input that could be used for code injection."""
    value = sanitize_string(value, field_name=field_name)
    for pattern in _CODE_INJECTION_PATTERNS:
        if pattern.search(value):
            raise SanitizationError(f"{field_name} contains potentially dangerous code pattern")
    for pattern in _SQL_INJECTION_PATTERNS:
        if pattern.search(value):
            raise SanitizationError(f"{field_name} contains SQL injection pattern")
    return value


def sanitize_sequence(value: str, seq_type: str = "protein", field_name: str = "sequence") -> str:
    """Sanitize a biological sequence (protein, DNA, or RNA).

    Strips whitespace and FASTA headers, normalizes to uppercase,
    and validates against the allowed character set.
    """
    # Remove FASTA header lines
    lines = value.strip().split("\n")
    sequence_lines = [line.strip() for line in lines if not line.startswith(">")]
    sequence = "".join(sequence_lines).upper()

    # Remove spaces and digits
    sequence = re.sub(r"[\s\d]", "", sequence)

    if not sequence:
        raise SanitizationError(f"{field_name} is empty after cleaning")

    valid_chars = {
        "protein": _VALID_PROTEIN_CHARS,
        "dna": _VALID_DNA_CHARS,
        "rna": _VALID_RNA_CHARS,
    }.get(seq_type, _VALID_PROTEIN_CHARS)

    invalid = set(sequence) - valid_chars
    if invalid:
        raise SanitizationError(
            f"{field_name} contains invalid {seq_type} characters: {', '.join(sorted(invalid))}"
        )

    if len(sequence) > 100000:
        raise SanitizationError(f"{field_name} exceeds maximum sequence length of 100,000")

    return sequence


def sanitize_mcp_arguments(arguments: dict[str, Any], tool_name: str) -> dict[str, Any]:
    """Sanitize all arguments for an MCP tool call.

    Applies appropriate sanitization based on argument names and values.
    """
    sanitized: dict[str, Any] = {}
    for key, value in arguments.items():
        if isinstance(value, str):
            # Apply path sanitization to path-like fields
            if any(p in key.lower() for p in ("path", "file", "dir", "folder")):
                sanitized[key] = sanitize_path(value, field_name=f"{tool_name}.{key}")
            # Apply sequence sanitization to sequence fields
            elif any(p in key.lower() for p in ("sequence", "seq", "fasta")):
                seq_type = "dna" if "dna" in key.lower() else "protein"
                sanitized[key] = sanitize_sequence(value, seq_type=seq_type, field_name=f"{tool_name}.{key}")
            # Apply code sanitization to query/command fields
            elif any(p in key.lower() for p in ("query", "command", "script", "code")):
                sanitized[key] = sanitize_code_input(value, field_name=f"{tool_name}.{key}")
            else:
                sanitized[key] = sanitize_string(value, field_name=f"{tool_name}.{key}")
        elif isinstance(value, dict):
            sanitized[key] = sanitize_mcp_arguments(value, tool_name=f"{tool_name}.{key}")
        elif isinstance(value, list):
            sanitized[key] = [
                sanitize_string(v, field_name=f"{tool_name}.{key}[{i}]") if isinstance(v, str) else v
                for i, v in enumerate(value)
            ]
        else:
            sanitized[key] = value
    return sanitized


# ── SSRF Prevention ───────────────────────────────────────────────────

_logger = logging.getLogger(__name__)

# Private and reserved IP ranges that must never be accessed
_BLOCKED_NETWORKS = [
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),  # Link-local (includes AWS metadata 169.254.169.254)
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),  # Carrier-grade NAT
    ipaddress.ip_network("192.0.0.0/24"),  # IETF protocol assignments
    ipaddress.ip_network("192.0.2.0/24"),  # TEST-NET-1
    ipaddress.ip_network("198.51.100.0/24"),  # TEST-NET-2
    ipaddress.ip_network("203.0.113.0/24"),  # TEST-NET-3
    ipaddress.ip_network("224.0.0.0/4"),  # Multicast
    ipaddress.ip_network("240.0.0.0/4"),  # Reserved
    # IPv6 private/reserved
    ipaddress.ip_network("::1/128"),  # Loopback
    ipaddress.ip_network("fc00::/7"),  # Unique local (includes fd00::/8)
    ipaddress.ip_network("fe80::/10"),  # Link-local
    ipaddress.ip_network("ff00::/8"),  # Multicast
]

_BLOCKED_HOSTNAMES = {"localhost", "0.0.0.0", "[::]", "[::1]"}

_MAX_URL_LENGTH = 2048


def _is_ip_blocked(ip_str: str) -> bool:
    """Check whether an IP address falls within any blocked network range."""
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return True  # Unparseable IPs are blocked by default
    return any(addr in network for network in _BLOCKED_NETWORKS)


def sanitize_url(url: str, field_name: str = "url") -> str:
    """Sanitize a URL to prevent Server-Side Request Forgery (SSRF).

    Validates the URL scheme, rejects private/internal IP addresses,
    resolves the hostname to verify the target is not an internal host,
    and rejects URLs containing embedded credentials.

    Parameters
    ----------
    url:
        The URL string to validate.
    field_name:
        Name of the field (for error messages).

    Returns
    -------
    str
        The validated URL string.

    Raises
    ------
    SanitizationError
        If the URL is invalid or targets a blocked destination.
    """
    # Length check
    if len(url) > _MAX_URL_LENGTH:
        raise SanitizationError(
            f"{field_name} exceeds maximum URL length of {_MAX_URL_LENGTH}"
        )

    # Strip whitespace and null bytes
    url = url.strip()
    if "\x00" in url:
        raise SanitizationError(f"{field_name} contains null bytes")

    # Parse the URL
    try:
        parsed = urlparse(url)
    except Exception:
        raise SanitizationError(f"{field_name} is not a valid URL")

    # Scheme validation — only HTTP and HTTPS are allowed
    if parsed.scheme not in ("http", "https"):
        raise SanitizationError(
            f"{field_name} has disallowed scheme '{parsed.scheme}'; only http and https are permitted"
        )

    # Reject URLs with embedded credentials (user:pass@host)
    if parsed.username or parsed.password:
        raise SanitizationError(
            f"{field_name} must not contain embedded credentials"
        )

    # Extract hostname
    hostname = parsed.hostname
    if not hostname:
        raise SanitizationError(f"{field_name} has no hostname")

    # Reject known localhost variants
    if hostname.lower() in _BLOCKED_HOSTNAMES:
        raise SanitizationError(
            f"{field_name} targets a blocked host: {hostname}"
        )

    # Check if hostname is already an IP address
    try:
        addr = ipaddress.ip_address(hostname)
        if _is_ip_blocked(str(addr)):
            raise SanitizationError(
                f"{field_name} targets a blocked IP address"
            )
        return url
    except ValueError:
        pass  # Not an IP literal — proceed to DNS resolution

    # Resolve hostname and check all resolved IPs
    try:
        addrinfos = socket.getaddrinfo(hostname, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
    except socket.gaierror:
        raise SanitizationError(
            f"{field_name} hostname '{hostname}' could not be resolved"
        )

    if not addrinfos:
        raise SanitizationError(
            f"{field_name} hostname '{hostname}' resolved to no addresses"
        )

    for addrinfo in addrinfos:
        resolved_ip = addrinfo[4][0]
        if _is_ip_blocked(resolved_ip):
            _logger.warning(
                "SSRF blocked: %s resolved %s to blocked IP %s",
                field_name,
                hostname,
                resolved_ip,
            )
            raise SanitizationError(
                f"{field_name} hostname resolves to a blocked IP address"
            )

    return url


# ── ABAC (Attribute-Based Access Control) ────────────────────────────


class ABACPolicy:
    """Attribute-Based Access Control policy evaluation.

    Combines role-based checks with attribute conditions (org plan,
    resource ownership, time-of-day, IP range, etc.) for fine-grained
    authorization decisions.
    """

    def __init__(self) -> None:
        self._rules: list[dict[str, Any]] = []

    def add_rule(
        self,
        resource: str,
        action: str,
        conditions: dict[str, Any],
        effect: str = "allow",
    ) -> None:
        """Register an access control rule.

        Parameters
        ----------
        resource:
            Resource type (e.g., "dataset", "structure_prediction").
        action:
            Action type (e.g., "read", "write", "delete", "execute").
        conditions:
            Dictionary of attribute conditions that must all be true.
            Supported condition keys:
            - roles: list of allowed roles
            - plans: list of allowed plan tiers
            - org_owner: bool (must be resource owner's org)
            - max_daily_calls: int (rate limit check)
            - ip_allowlist: list of CIDR ranges
        effect:
            "allow" or "deny"
        """
        self._rules.append({
            "resource": resource,
            "action": action,
            "conditions": conditions,
            "effect": effect,
        })

    def evaluate(
        self,
        resource: str,
        action: str,
        user_attrs: dict[str, Any],
        resource_attrs: dict[str, Any] | None = None,
    ) -> bool:
        """Evaluate whether the user can perform the action on the resource.

        Returns True if access is allowed, False otherwise.
        Deny rules take precedence over allow rules.
        """
        resource_attrs = resource_attrs or {}
        matching_rules = [
            r for r in self._rules
            if r["resource"] == resource and r["action"] == action
        ]

        if not matching_rules:
            return False  # Default deny

        for rule in matching_rules:
            if rule["effect"] == "deny" and self._check_conditions(rule["conditions"], user_attrs, resource_attrs):
                return False

        for rule in matching_rules:
            if rule["effect"] == "allow" and self._check_conditions(rule["conditions"], user_attrs, resource_attrs):
                return True

        return False

    def _check_conditions(
        self,
        conditions: dict[str, Any],
        user_attrs: dict[str, Any],
        resource_attrs: dict[str, Any],
    ) -> bool:
        """Check if all conditions are satisfied."""
        for key, expected in conditions.items():
            if key == "roles":
                if user_attrs.get("role") not in expected:
                    return False
            elif key == "plans":
                if user_attrs.get("plan") not in expected:
                    return False
            elif key == "org_owner":
                if expected and user_attrs.get("org_id") != resource_attrs.get("org_id"):
                    return False
            elif key == "max_daily_calls":
                if user_attrs.get("daily_call_count", 0) >= expected:
                    return False
            elif key == "ip_allowlist":
                user_ip = user_attrs.get("ip_address", "")
                if user_ip and expected and not self._ip_in_allowlist(user_ip, expected):
                    return False
        return True

    @staticmethod
    def _ip_in_allowlist(ip: str, allowlist: list[str]) -> bool:
        """Check if an IP is in the allowlist (supports exact match and CIDR)."""
        import ipaddress

        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            return False

        for entry in allowlist:
            try:
                if "/" in entry:
                    network = ipaddress.ip_network(entry, strict=False)
                    if addr in network:
                        return True
                else:
                    if addr == ipaddress.ip_address(entry):
                        return True
            except ValueError:
                continue
        return False


# ── Default ABAC policies ────────────────────────────────────────────

def create_default_abac_policy() -> ABACPolicy:
    """Create the default ABAC policy for the Deep Genome Research platform."""
    policy = ABACPolicy()

    # Dataset access: all authenticated users in the same org can read
    policy.add_rule("dataset", "read", {"org_owner": True, "roles": ["owner", "admin", "member", "viewer"]})
    policy.add_rule("dataset", "write", {"org_owner": True, "roles": ["owner", "admin", "member"]})
    policy.add_rule("dataset", "delete", {"org_owner": True, "roles": ["owner", "admin"]})

    # Structure predictions: tier-gated
    policy.add_rule("structure_prediction", "execute", {
        "org_owner": True,
        "roles": ["owner", "admin", "member"],
        "plans": ["starter", "professional", "enterprise"],
    })

    # Pathway analysis
    policy.add_rule("pathway_analysis", "execute", {
        "org_owner": True,
        "roles": ["owner", "admin", "member"],
    })

    # Report generation
    policy.add_rule("report", "read", {"org_owner": True, "roles": ["owner", "admin", "member", "viewer"]})
    policy.add_rule("report", "write", {"org_owner": True, "roles": ["owner", "admin", "member"]})
    policy.add_rule("report", "delete", {"org_owner": True, "roles": ["owner", "admin"]})

    # Admin actions
    policy.add_rule("organization", "manage", {"roles": ["owner", "admin"]})
    policy.add_rule("sso_connection", "manage", {"roles": ["owner", "admin"]})
    policy.add_rule("security_policy", "manage", {"roles": ["owner"]})
    policy.add_rule("api_key", "manage", {"org_owner": True, "roles": ["owner", "admin", "member"]})

    # MCP tool invocation
    policy.add_rule("mcp_tool", "execute", {
        "org_owner": True,
        "roles": ["owner", "admin", "member"],
    })

    # Audit log viewing
    policy.add_rule("audit_log", "read", {"org_owner": True, "roles": ["owner", "admin"]})

    # Breach incidents
    policy.add_rule("breach_incident", "read", {"roles": ["owner", "admin"]})
    policy.add_rule("breach_incident", "manage", {"roles": ["owner"]})

    return policy


# ── Security Headers ─────────────────────────────────────────────────

SECURITY_HEADERS = {
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains; preload",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-XSS-Protection": "1; mode=block",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), interest-cohort=()",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-eval' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; "
        "font-src 'self' data:; "
        "connect-src 'self' https: wss:; "
        "frame-ancestors 'none'"
    ),
}


# ── CSRF Protection ──────────────────────────────────────────────────

def generate_csrf_token() -> str:
    """Generate a cryptographically secure CSRF token."""
    return secrets.token_urlsafe(32)


def verify_csrf_token(token: str, expected: str) -> bool:
    """Constant-time comparison of CSRF tokens."""
    return hmac.compare_digest(token, expected)
