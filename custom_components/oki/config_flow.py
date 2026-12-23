"""Config flow for the oki integration."""

from collections.abc import Mapping
from typing import Any, override

import probatio
from yarl import URL

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_TOKEN, CONF_URL
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .api import OkiAuthError, OkiClient, OkiError
from .const import DEFAULT_URL, DOMAIN, LOGGER


class OkiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Asks for the address of oki and the access key."""

    VERSION = 1

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the setup by the user."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {
                CONF_URL: user_input[CONF_URL].strip().rstrip("/"),
                CONF_API_TOKEN: user_input[CONF_API_TOKEN].strip(),
            }
            user_id = await self._check(data, errors)
            if user_id:
                await self.async_set_unique_id(user_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="oki", data=data)

        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_URL, default=(user_input or {}).get(CONF_URL, DEFAULT_URL)
                    ): str,
                    probatio.Required(probatio.Secret(CONF_API_TOKEN)): str,
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Ask for a new key when the old one was revoked."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the new key."""
        errors: dict[str, str] = {}
        if user_input is not None:
            entry = self._get_reauth_entry()
            key = user_input[CONF_API_TOKEN].strip()
            user_id = await self._check({**entry.data, CONF_API_TOKEN: key}, errors)
            if user_id:
                await self.async_set_unique_id(user_id)
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_TOKEN: key}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=probatio.Schema(
                {probatio.Required(probatio.Secret(CONF_API_TOKEN)): str}
            ),
            errors=errors,
        )

    async def _check(
        self, data: Mapping[str, Any], errors: dict[str, str]
    ) -> str | None:
        """Return the ID of the user the key belongs to, or fill `errors`."""
        try:
            url = URL(data[CONF_URL])
            valid = url.scheme in ("http", "https") and bool(url.host)
        except ValueError:
            valid = False
        if not valid:
            errors[CONF_URL] = "invalid_url"
            return None

        client = OkiClient(
            async_get_clientsession(self.hass), data[CONF_URL], data[CONF_API_TOKEN]
        )
        try:
            return (await client.get_state(dt_util.now().date())).user_id
        except OkiAuthError:
            errors["base"] = "invalid_auth"
        except OkiError as err:
            LOGGER.debug("Connection to oki failed: %s", err)
            errors["base"] = "cannot_connect"
        return None
