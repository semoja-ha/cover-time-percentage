"""Porcentaje por tiempo para persianas Tuya que no informan de su altura."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, VERSION

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

TARJETA = "persiana-tiempo-card.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Ofrece la tarjeta al panel: no hay que anadir ningun recurso a mano."""
    url = f"/{DOMAIN}/{TARJETA}"
    ruta = str(Path(__file__).parent / "www" / TARJETA)
    await hass.http.async_register_static_paths([StaticPathConfig(url, ruta, False)])
    add_extra_js_url(hass, f"{url}?v={VERSION}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Carga una persiana."""
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.COVER])
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Descarga una persiana."""
    return await hass.config_entries.async_unload_platforms(entry, [Platform.COVER])
