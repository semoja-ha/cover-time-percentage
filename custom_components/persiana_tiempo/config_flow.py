"""Alta y opciones desde Ajustes > Dispositivos y servicios."""

from __future__ import annotations

from typing import Any

try:  # Home Assistant cambio de biblioteca a finales de 2026.
    import probatio as vol
except ImportError:
    import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
)

from .const import (
    ANTICIPO,
    CONF_ANTICIPO,
    CONF_BAJADA,
    CONF_COVER,
    CONF_CURVA,
    CONF_LAMAS,
    CONF_RECALIBRAR,
    CONF_RETRASO,
    CONF_SENSOR,
    CONF_SUBIDA,
    DOMAIN,
    RETRASO,
)

SENSOR = EntitySelector(EntitySelectorConfig(filter={"domain": "binary_sensor"}))


def _numero(minimo: float, maximo: float, paso: float, unidad: str = "s") -> Any:
    return NumberSelector(
        NumberSelectorConfig(
            min=minimo,
            max=maximo,
            step=paso,
            mode=NumberSelectorMode.BOX,
            unit_of_measurement=unidad,
        )
    )


class Alta(ConfigFlow, domain=DOMAIN):
    """Elige la persiana."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Nombre, persiana de Tuya y sensor opcional."""
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_COVER])
            self._abort_if_unique_id_configured()
            opciones = {}
            if sensor := user_input.get(CONF_SENSOR):
                opciones[CONF_SENSOR] = sensor
            return self.async_create_entry(
                title=user_input[CONF_NAME],
                data={CONF_COVER: user_input[CONF_COVER]},
                options=opciones,
            )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME): TextSelector(),
                    vol.Required(CONF_COVER): EntitySelector(
                        EntitySelectorConfig(
                            filter={"integration": "tuya", "domain": "cover"}
                        )
                    ),
                    vol.Optional(CONF_SENSOR): SENSOR,
                }
            ),
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> Opciones:
        """Pantalla de opciones."""
        return Opciones()


class Opciones(OptionsFlowWithReload):
    """Ajustes finos. La calibracion normal se hace desde la tarjeta."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Muestra y guarda los ajustes."""
        actuales = dict(self.config_entry.options)
        if user_input is not None:
            actuales.pop(CONF_SENSOR, None)  # Si se deja vacio, se quita.
            return self.async_create_entry(data={**actuales, **user_input})

        campos: dict[Any, Any] = {
            vol.Optional(CONF_SENSOR): SENSOR,
            vol.Required(CONF_RECALIBRAR, default=0): _numero(0, 20, 1, "mov."),
        }
        if CONF_SUBIDA in actuales:
            campos |= {
                vol.Required(CONF_LAMAS): _numero(0.1, 20, 0.1),
                vol.Required(CONF_SUBIDA): _numero(3, 120, 0.1),
                vol.Required(CONF_BAJADA): _numero(3, 120, 0.1),
                vol.Required(CONF_CURVA): _numero(-0.5, 0.8, 0.01, ""),
                vol.Required(CONF_ANTICIPO, default=ANTICIPO): _numero(0, 3, 0.1),
                vol.Required(CONF_RETRASO, default=RETRASO): _numero(0, 6, 0.1),
            }
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(campos), actuales
            ),
        )
