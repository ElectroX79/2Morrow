"""Kairos data-access layer (Supabase or DemoDatabase), tolerant to errors."""
from __future__ import annotations

from datetime import datetime, timedelta

from data_base import DatabaseManager

DAILY_RECORD = "registro_diario"


def _now() -> datetime:
    return datetime.now().astimezone()


def _flat(row: dict) -> dict:
    return {**(row.get("data") or {}), "paciente_id": row["UUID"], "fecha": (row.get("data") or {}).get("fecha") or str(row["datetime"])[:10],
            "_dt": str(row["datetime"])}


# ---------------------------------------------------------------- events (LogPatient)
def read_events(db: DatabaseManager, uuid: str, event_type: str) -> list[dict]:
    if not uuid:
        return []
    try:
        res = db._client.table("LogPatient").select("*").eq("UUID", uuid).eq("event_type", event_type).order("datetime").execute()
        return [_flat(row) for row in res.data]
    except Exception as e:  # noqa: BLE001
        print(f"Error reading LogPatient ({event_type}): {e}")
        return []


def last_event(db: DatabaseManager, uuid: str, event_type: str) -> dict | None:
    if not uuid:
        return None
    try:
        res = (db._client.table("LogPatient").select("*").eq("UUID", uuid).eq("event_type", event_type)
               .order("datetime", desc=True).limit(1).execute())
        return _flat(res.data[0]) if res.data else None
    except Exception as e:  # noqa: BLE001
        print(f"Error reading LogPatient ({event_type}): {e}")
        return None


def save_event(db: DatabaseManager, uuid: str, event_type: str, data: dict, when: datetime | None = None) -> bool:
    """The PK is (UUID, datetime): stored with microseconds so two consecutive events do not collide."""
    try:
        row = {"UUID": uuid, "datetime": (when or _now()).isoformat(timespec="microseconds"), "event_type": event_type, "data": data}
        return bool(db.insert_rows_database("LogPatient", row))
    except Exception as e:  # noqa: BLE001
        print(f"Error saving LogPatient ({event_type}): {e}")
        return False


def read_records(db: DatabaseManager, uuid: str) -> list[dict]:
    by_day: dict[str, dict] = {}
    for row in read_events(db, uuid, DAILY_RECORD):
        by_day[row["fecha"]] = row
    return [by_day[k] for k in sorted(by_day)]


def patient_profile(db: DatabaseManager, uuid: str) -> dict | None:
    return last_event(db, uuid, "perfil")


# ---------------------------------------------------------------- users
def names(db: DatabaseManager, uuids: list[str]) -> dict[str, dict]:
    if not uuids:
        return {}
    try:
        res = db._client.table("Users").select("UUID, name, email, role").in_("UUID", list(set(uuids))).execute()
        return {u["UUID"]: u for u in res.data}
    except Exception as e:  # noqa: BLE001
        print(f"Error reading Users: {e}")
        return {}


def _user_by_email(db: DatabaseManager, email: str, role: str) -> dict | None:
    try:
        res = db._client.table("Users").select("UUID, name, email, role").eq("email", email.strip().lower()).eq("role", role).execute()
        return res.data[0] if res.data else None
    except Exception as e:  # noqa: BLE001
        print(f"Error looking up user: {e}")
        return None


# ---------------------------------------------------------------- doctor <-> patient
def doctor_patients(db: DatabaseManager, doctor_id: str) -> list[dict]:
    try:
        rel = db._client.table("Doc-Patient").select("*").eq("UUID_DOC", doctor_id).is_("endtime", "null").execute()
        ids = [row["UUID_Patient"] for row in rel.data]
        return sorted(names(db, ids).values(), key=lambda u: u.get("name") or "")
    except Exception as e:  # noqa: BLE001
        print(f"Error reading the doctor's patients: {e}")
        return []


def link_doctor(db: DatabaseManager, patient_id: str, email: str) -> tuple[bool, str]:
    """The patient adds their professional: looks up the email in Users (Doctor role) and creates the link.

    In real Supabase this needs two RLS policies: INSERT on Doc-Patient for the patient and SELECT
    on Users so they can find the professional before linking (see CHANGES_ARCHITECTURE.md).
    """
    user = _user_by_email(db, email, "Doctor")
    if not user:
        return False, "No hi ha cap professional amb aquest correu. Comprova que estigui registrat com a «Professional de la unitat d'EM»."
    if any(m["UUID"] == user["UUID"] for m in patient_unit(db, patient_id)):
        return False, f"{user['name']} ja és a la teva unitat."
    ok = bool(db.insert_rows_database("Doc-Patient", {"UUID_DOC": user["UUID"], "UUID_Patient": patient_id}))
    return ok, (f"{user['name']} ja forma part de la teva unitat." if ok else "No s'ha pogut afegir. Torna-ho a provar.")


def unlink_patient(db: DatabaseManager, doctor_id: str, patient_id: str) -> bool:
    try:
        db._client.table("Doc-Patient").update({"endtime": _now().isoformat()}).eq("UUID_DOC", doctor_id) \
            .eq("UUID_Patient", patient_id).is_("endtime", "null").execute()
        return True
    except Exception as e:  # noqa: BLE001
        print(f"Error unlinking patient: {e}")
        return False


def patient_unit(db: DatabaseManager, patient_id: str) -> list[dict]:
    try:
        rel = db._client.table("Doc-Patient").select("*").eq("UUID_Patient", patient_id).is_("endtime", "null").execute()
        return list(names(db, [row["UUID_DOC"] for row in rel.data]).values())
    except Exception as e:  # noqa: BLE001
        print(f"Error reading the unit: {e}")
        return []


# ---------------------------------------------------------------- family <-> patient
def patient_family(db: DatabaseManager, patient_id: str) -> list[dict]:
    try:
        rel = db._client.table("Family-Patient").select("*").eq("UUID_Patient", patient_id).is_("endtime", "null").execute()
        info = names(db, [row["UUID_FAM"] for row in rel.data])
        return [{**row, "name": info.get(row["UUID_FAM"], {}).get("name", "Familiar"), "email": info.get(row["UUID_FAM"], {}).get("email", "")}
                for row in rel.data]
    except Exception as e:  # noqa: BLE001
        print(f"Error reading family members: {e}")
        return []


def link_family_member(db: DatabaseManager, patient_id: str, email: str, relationship: str) -> tuple[bool, str]:
    user = _user_by_email(db, email, "Familiar")
    if not user:
        return False, "No hi ha cap compte de familiar amb aquest correu. Demana-li que es registri a Kairos com a «Familiar»."
    if any(f["UUID_FAM"] == user["UUID"] for f in patient_family(db, patient_id)):
        return False, f"{user['name']} ja és a la teva llista."
    ok = bool(db.insert_rows_database("Family-Patient", {"UUID_FAM": user["UUID"], "UUID_Patient": patient_id, "relacion": relationship,
                                                         "comparte_prevision": True, "comparte_notas": True}))
    return ok, (f"{user['name']} ja pot veure el que comparteixes." if ok else "No s'ha pogut afegir.")


def update_family_member(db: DatabaseManager, patient_id: str, family_id: str, changes: dict) -> bool:
    try:
        db._client.table("Family-Patient").update(changes).eq("UUID_Patient", patient_id).eq("UUID_FAM", family_id) \
            .is_("endtime", "null").execute()
        return True
    except Exception as e:  # noqa: BLE001
        print(f"Error updating family member: {e}")
        return False


def family_patients(db: DatabaseManager, family_id: str) -> list[dict]:
    try:
        rel = db._client.table("Family-Patient").select("*").eq("UUID_FAM", family_id).is_("endtime", "null").execute()
        info = names(db, [row["UUID_Patient"] for row in rel.data])
        return [{**row, "name": info.get(row["UUID_Patient"], {}).get("name", "Pacient")} for row in rel.data]
    except Exception as e:  # noqa: BLE001
        print(f"Error reading the family member's patients: {e}")
        return []


# ---------------------------------------------------------------- clinical record (edited by the unit)
def read_clinical_record(db: DatabaseManager, patient_id: str) -> dict:
    try:
        res = db._client.table("Ficha").select("*").eq("UUID_Patient", patient_id).execute()
        return (res.data[0].get("data") or {}) if res.data else {}
    except Exception as e:  # noqa: BLE001
        print(f"Error reading clinical record: {e}")
        return {}


def save_clinical_record(db: DatabaseManager, patient_id: str, data: dict, doctor_id: str) -> bool:
    try:
        db._client.table("Ficha").upsert({"UUID_Patient": patient_id, "data": data, "updated_by": doctor_id,
                                          "updated_at": _now().isoformat()}, on_conflict="UUID_Patient").execute()
        return True
    except Exception as e:  # noqa: BLE001
        print(f"Error saving clinical record: {e}")
        return False


def save_prediction_review(db: DatabaseManager, patient_id: str, review: dict, doctor_id: str) -> bool:
    """Store a professional review of a model suggestion inside Ficha.data (jsonb, no migration)."""
    record = read_clinical_record(db, patient_id)
    reviews = list(record.get("prediction_reviews") or [])
    reviews.append(review)
    record["prediction_reviews"] = reviews[-30:]
    return save_clinical_record(db, patient_id, record, doctor_id)


# ---------------------------------------------------------------- messages
def messages(db: DatabaseManager, uuid: str) -> list[dict]:
    try:
        received = db._client.table("Mensaje").select("*").eq("para", uuid).execute().data
        sent = db._client.table("Mensaje").select("*").eq("de", uuid).execute().data
        return sorted({m["id"]: m for m in received + sent}.values(), key=lambda m: m.get("creado") or "")
    except Exception as e:  # noqa: BLE001
        print(f"Error reading messages: {e}")
        return []


def send_message(db: DatabaseManager, sender_id: str, recipient_id: str, text: str) -> bool:
    if not text.strip():
        return False
    return bool(db.insert_rows_database("Mensaje", {"de": sender_id, "para": recipient_id, "texto": text.strip()[:500]}))


# ---------------------------------------------------------------- sample history
def load_sample(db: DatabaseManager, uuid: str, demo_patient: str = "PAC_006") -> int:
    """Uploads 90 days of the dataset to the patient's own account (RLS allows it: it inserts their rows)."""
    from kairos_service import demo_rows
    existing = {row["fecha"] for row in read_records(db, uuid)}
    rows = [row for row in demo_rows(demo_patient) if row["fecha"] not in existing]
    tz = _now().tzinfo
    batch = [{"UUID": uuid, "datetime": datetime.fromisoformat(row["fecha"]).replace(hour=20, tzinfo=tz).isoformat(),
              "event_type": DAILY_RECORD, "data": {k: v for k, v in row.items() if k != "paciente_id"}} for row in rows]
    try:
        for i in range(0, len(batch), 50):
            db.insert_rows_database("LogPatient", batch[i:i + 50])
        return len(batch)
    except Exception as e:  # noqa: BLE001
        print(f"Error loading sample: {e}")
        return 0


def time_ago(dt_iso: str) -> str:
    """'fa 3 h', 'ahir'... to show when something arrived."""
    try:
        delta = _now() - datetime.fromisoformat(dt_iso)
    except ValueError:
        return ""
    if delta < timedelta(hours=1):
        return f"fa {max(1, int(delta.total_seconds() // 60))} min"
    if delta < timedelta(days=1):
        return f"fa {int(delta.total_seconds() // 3600)} h"
    return "ahir" if delta < timedelta(days=2) else f"fa {delta.days} dies"
