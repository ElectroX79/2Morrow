"""Magatzem de dades.

Per defecte guarda JSON a ./data (perfecte per a la demo, sense configurar res).
Amb STORAGE=supabase fa servir les taules de supabase/schema.sql.
Totes les files són diccionaris amb, com a mínim, `patient_id`.
"""
from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import settings

COLLECTIONS = (
    "profiles",        # fitxa del pacient (1 fila per pacient)
    "checkins",        # registre diari
    "messages",        # converses (app / WhatsApp)
    "expenses",        # costos ocults
    "notifications",   # notificacions enviades (per no repetir)
    "family_tasks",    # "com podeu ajudar" del cercle familiar
    "pending",         # accions que esperen confirmació del pacient
)


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


class LocalStore:
    def __init__(self, folder: Path):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _path(self, collection: str) -> Path:
        return self.folder / f"{collection}.json"

    def _read(self, collection: str) -> list[dict]:
        p = self._path(collection)
        if not p.exists():
            return []
        with p.open(encoding="utf-8") as f:
            return json.load(f)

    def _write(self, collection: str, rows: list[dict]) -> None:
        tmp = self._path(collection).with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self._path(collection))

    # --- API genèrica -------------------------------------------------
    def list(self, collection: str, **filters: Any) -> list[dict]:
        with self._lock:
            rows = self._read(collection)
        return [r for r in rows if all(r.get(k) == v for k, v in filters.items())]

    def add(self, collection: str, row: dict) -> dict:
        row = {"id": new_id(), "created_at": now_iso(), **row}
        with self._lock:
            rows = self._read(collection)
            rows.append(row)
            self._write(collection, rows)
        return row

    def upsert(self, collection: str, row: dict, key: str = "id") -> dict:
        with self._lock:
            rows = self._read(collection)
            for i, r in enumerate(rows):
                if r.get(key) == row.get(key):
                    rows[i] = {**r, **row}
                    self._write(collection, rows)
                    return rows[i]
            row = {"id": row.get("id") or new_id(), "created_at": now_iso(), **row}
            rows.append(row)
            self._write(collection, rows)
            return row

    def delete(self, collection: str, **filters: Any) -> int:
        with self._lock:
            rows = self._read(collection)
            keep = [r for r in rows if not all(r.get(k) == v for k, v in filters.items())]
            self._write(collection, keep)
        return len(rows) - len(keep)


class SupabaseStore:
    """Mateixa API que LocalStore però contra Supabase.

    Cada taula té les columnes `id`, `patient_id`, `created_at` i una columna
    JSONB `data` amb la resta de camps (així no cal migrar l'esquema cada cop
    que afegim un camp durant la hackató).
    """

    def __init__(self):
        from supabase import create_client

        url = os.getenv("SUPABASE_URL")
        key = os.getenv("SUPABASE_SERVICE_KEY") or os.getenv("SUPABASE_ANON_KEY")
        if not url or not key:
            raise RuntimeError("Falten SUPABASE_URL i SUPABASE_SERVICE_KEY/ANON_KEY al .env")
        self.client = create_client(url, key)

    @staticmethod
    def _pack(row: dict) -> dict:
        base = {k: row[k] for k in ("id", "patient_id", "created_at") if k in row}
        base["data"] = {k: v for k, v in row.items() if k not in base}
        return base

    @staticmethod
    def _unpack(rec: dict) -> dict:
        return {**(rec.get("data") or {}), **{k: rec[k] for k in ("id", "patient_id", "created_at") if k in rec}}

    def list(self, collection: str, **filters: Any) -> list[dict]:
        q = self.client.table(collection).select("*")
        for k, v in filters.items():
            q = q.eq(k, v) if k in ("id", "patient_id") else q.eq(f"data->>{k}", str(v))
        return [self._unpack(r) for r in q.order("created_at").execute().data]

    def add(self, collection: str, row: dict) -> dict:
        row = {"id": new_id(), "created_at": now_iso(), **row}
        self.client.table(collection).insert(self._pack(row)).execute()
        return row

    def upsert(self, collection: str, row: dict, key: str = "id") -> dict:
        existing = self.list(collection, **{key: row[key]}) if row.get(key) else []
        if existing:
            merged = {**existing[0], **row}
            self.client.table(collection).update(self._pack(merged)).eq("id", merged["id"]).execute()
            return merged
        return self.add(collection, row)

    def delete(self, collection: str, **filters: Any) -> int:
        rows = self.list(collection, **filters)
        for r in rows:
            self.client.table(collection).delete().eq("id", r["id"]).execute()
        return len(rows)


_store = None


def get_store():
    global _store
    if _store is None:
        _store = SupabaseStore() if settings.storage == "supabase" else LocalStore(settings.data_dir)
    return _store
