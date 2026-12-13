from datetime import timedelta
DOMAIN = "buhrmaster_energy"
BASE_URL = "https://buhrmaster.com"
UPDATE_INTERVAL = timedelta(hours=6)
PLATFORMS = ["sensor", "binary_sensor"]
VERSION = "0.1.6"
