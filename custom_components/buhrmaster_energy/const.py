from datetime import timedelta
DOMAIN = "buhrmaster_energy"
BASE_URL = "https://buhrmaster.com"
UPDATE_INTERVAL = timedelta(hours=6)
PLATFORMS = ["sensor", "binary_sensor"]
VERSION = "0.3.2"
CONF_LOCAL_TAX_RATE = "local_tax_rate_percent"
