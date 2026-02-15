"""Manual registry persistence for MANTIS."""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Optional

from app.core.types import ManualRecord, ManualSettings, ManualStatus, utc_now_iso

logger = logging.getLogger(__name__)


class ManualRegistry:
    """Persist and manage manual metadata registry."""

    def __init__(self, meta_dir: Path):
        self.meta_dir = meta_dir
        self.meta_dir.mkdir(parents=True, exist_ok=True)
        self.registry_path = self.meta_dir / "manuals.json"
        if not self.registry_path.exists():
            self._save_records([])

    def _load_records(self) -> list[ManualRecord]:
        if not self.registry_path.exists():
            return []
        with self.registry_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return [ManualRecord.model_validate(item) for item in data]

    def _save_records(self, records: list[ManualRecord]) -> None:
        payload = [r.model_dump() for r in records]
        with self.registry_path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

    def list_manuals(self) -> list[ManualRecord]:
        return self._load_records()

    def get_manual(self, manual_id: str) -> Optional[ManualRecord]:
        for manual in self._load_records():
            if manual.manual_id == manual_id:
                return manual
        return None

    def find_by_hash(self, file_hash: str) -> Optional[ManualRecord]:
        for manual in self._load_records():
            if manual.file_hash == file_hash:
                return manual
        return None

    def upsert_manual(self, manual: ManualRecord) -> None:
        records = self._load_records()
        updated = False
        for idx, existing in enumerate(records):
            if existing.manual_id == manual.manual_id:
                records[idx] = manual
                updated = True
                break
        if not updated:
            records.append(manual)
        self._save_records(records)

    def remove_manual(self, manual_id: str) -> None:
        records = [r for r in self._load_records() if r.manual_id != manual_id]
        self._save_records(records)

    def update_status(
        self,
        manual_id: str,
        status: ManualStatus,
        error: Optional[str] = None,
    ) -> None:
        manual = self.get_manual(manual_id)
        if not manual:
            logger.warning("Cannot update status for missing manual_id=%s", manual_id)
            return
        manual.status = status
        manual.last_error = error
        if status == ManualStatus.READY:
            manual.last_indexed_at = utc_now_iso()
            manual.last_error = None
        self.upsert_manual(manual)

    @staticmethod
    def compute_sha256(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    def build_manual_record(
        self,
        manual_id: str,
        filename: str,
        original_name: str,
        file_hash: str,
        settings: Optional[ManualSettings] = None,
    ) -> ManualRecord:
        return ManualRecord(
            manual_id=manual_id,
            filename=filename,
            original_name=original_name,
            file_hash=file_hash,
            status=ManualStatus.NEW,
            settings=settings or ManualSettings(),
        )
