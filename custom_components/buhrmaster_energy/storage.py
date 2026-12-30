"""Per-entry verified archive and separate local balance-inference state."""
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .history import PageStatus, Transaction, merge_records
from .inference import Tracker, Observation, observe


def history_store(hass, entry_id):
    return Store(hass, 1, f"{DOMAIN}.{entry_id}.history", private=True)


class TransactionArchive:
    def __init__(self, hass, entry_id):
        self.store = history_store(hass, entry_id)

    async def async_update(self, result):
        # Never persist unknown/failed pages, raw HTML, or credentials.
        if result.status not in (PageStatus.EMPTY, PageStatus.AVAILABLE):
            return
        raw = await self.store.async_load()
        existing = tuple(Transaction.from_dict(row) for row in (raw or {}).get("records", []))
        merged = merge_records(existing, result.records)
        data = {"records": [record.to_dict() for record in merged]}
        if raw != data:
            await self.store.async_save(data)
        return merged
