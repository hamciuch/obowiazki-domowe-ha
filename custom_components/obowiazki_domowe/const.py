"""Stałe integracji Obowiązki domowe."""

DOMAIN = "obowiazki_domowe"
SIGNAL_UPDATE = f"{DOMAIN}_update"
EVENT = f"{DOMAIN}_event"

PANEL_URL = "obowiazki-domowe"
STATIC_URL = f"/{DOMAIN}_static"

PENDING = "pending"
APPROVED = "approved"
MISSED = "missed"

# Okres zadania jednorazowego bez terminu.
NO_DUE = "once"
