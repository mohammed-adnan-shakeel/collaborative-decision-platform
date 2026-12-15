import re

CONSUMER_EMAIL_DOMAINS = frozenset({
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.uk", "yahoo.co.in",
    "hotmail.com", "outlook.com", "live.com", "msn.com",
    "icloud.com", "me.com", "mac.com",
    "proton.me", "protonmail.com", "pm.me",
    "aol.com", "zoho.com", "yandex.com", "yandex.ru",
    "gmx.com", "gmx.net", "mail.com", "web.de",
    "tutanota.com", "tuta.io", "fastmail.com", "hey.com",
})

DOMAIN_RE = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)(\.(?!-)[a-z0-9-]{1,63}(?<!-))+$")


def normalize_domain(raw: str) -> str:
    return raw.strip().lower().rstrip(".")


def is_consumer_domain(domain: str) -> bool:
    return normalize_domain(domain) in CONSUMER_EMAIL_DOMAINS


def is_valid_domain(domain: str) -> bool:
    d = normalize_domain(domain)
    return bool(DOMAIN_RE.match(d)) and len(d) <= 255


def email_domain(email: str) -> str | None:
    if "@" not in email:
        return None
    return normalize_domain(email.rsplit("@", 1)[1])


SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,98}[a-z0-9]$")


def is_valid_slug(slug: str) -> bool:
    return bool(SLUG_RE.match(slug)) and "--" not in slug