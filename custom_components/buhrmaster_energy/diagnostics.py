from .const import VERSION, UPDATE_INTERVAL

async def async_get_config_entry_diagnostics(hass,entry):
    """Do not include any account data, identifiers, credentials or HTML."""
    c = entry.runtime_data
    return {'version': VERSION, 'last_update_success': c.last_update_success,
            'data_loaded': c.data is not None, 'poll_interval_seconds': int(UPDATE_INTERVAL.total_seconds()),
            'single_account_only': True,
            'history_status': c.data.optional.history.status.value if c.data else 'not_checked',
            'billing_status': c.data.optional.billing.value if c.data else 'not_checked'}
