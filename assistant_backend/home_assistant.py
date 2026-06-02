import json
from pathlib import Path

import requests


def require_home_assistant(config) -> None:
    if not config.ha_url or not config.ha_token:
        raise RuntimeError("Заполните HA_URL и HA_TOKEN в .env.local")


def home_assistant_headers(config) -> dict:
    return {"Authorization": f"Bearer {config.ha_token}"}


def load_device_catalog(config) -> list:
    path = Path(config.devices_catalog_file)
    if not path.exists():
        return []

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []

    if not isinstance(raw, list):
        return []

    catalog = []
    for item in raw:
        if not isinstance(item, dict):
            continue

        entity_id = str(item.get("entity_id", "")).strip()
        friendly_name = str(item.get("friendly_name", "")).strip()
        if not entity_id:
            continue

        catalog.append(
            {
                "entity_id": entity_id,
                "friendly_name": friendly_name or entity_id,
            }
        )

    return catalog


def build_device_catalog_map(catalog: list) -> dict:
    return {
        str(item.get("entity_id", "")).strip(): str(item.get("friendly_name", "")).strip()
        for item in catalog
        if isinstance(item, dict) and str(item.get("entity_id", "")).strip()
    }


def get_devices(config, cached_devices: list, allow_cached: bool = False, catalog_map: dict | None = None) -> list:
    try:
        response = requests.get(
            f"{config.ha_url}/api/states",
            headers=home_assistant_headers(config),
            timeout=15,
        )
        response.raise_for_status()
        states = response.json()

        devices = []
        for item in states:
            entity_id = item.get("entity_id", "")
            if not entity_id.startswith(
                ("light.", "switch.", "cover.", "climate.", "script.", "media_player.")
            ):
                continue

            attributes = item.get("attributes", {})
            devices.append(
                {
                    "entity_id": entity_id,
                    "name": (catalog_map or {}).get(entity_id) or attributes.get("friendly_name", entity_id),
                    "state": item.get("state", ""),
                    "area": attributes.get("room") or attributes.get("area_id") or "",
                }
            )

            if len(devices) >= 48:
                break

        cached_devices[:] = devices
        return devices
    except Exception:
        if allow_cached and cached_devices:
            return cached_devices
        raise


def normalize_action(domain: str, service: str, payload: dict) -> tuple[str, str, dict]:
    entity_id = str((payload or {}).get("entity_id", ""))
    entity_domain = entity_id.split(".", 1)[0] if "." in entity_id else ""

    if service in {"turn_on", "turn_off", "toggle"} and entity_domain in {
        "light",
        "switch",
        "script",
        "cover",
        "climate",
        "media_player",
    }:
        return entity_domain, service, payload

    return domain, service, payload


def call_service(config, domain: str, service: str, payload: dict) -> list:
    if not domain or not service:
        raise RuntimeError("Нужны domain и service.")

    domain, service, payload = normalize_action(domain, service, payload)

    response = requests.post(
        f"{config.ha_url}/api/services/{domain}/{service}",
        headers={**home_assistant_headers(config), "Content-Type": "application/json"},
        json=payload,
        timeout=20,
    )
    response.raise_for_status()
    return response.json()
