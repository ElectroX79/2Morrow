"""
Propósito:
    Acceso a datos de Kairos reutilizando el DatabaseManager inyectado (Supabase real o DemoDatabase en memoria).
    Es la única capa de las vistas que habla con las tablas; todo va en try/except y nunca rompe la UI.

Dependencias / Tablas:
    DatabaseManager. Lee/escribe "LogPatient" (event_type: registro_diario, perfil, prevision, aviso, nota, gasto,
    impacto, dependencia, cuestionario; ver prediction_models/EVENTS.md), "Doc-Patient", "Users",
    "Family-Patient", "Ficha" y "Mensaje" (tablas nuevas en database_scripts/create_table.sql).

Contrato de Entrada/Salida (ante error de red/RLS devuelven [], None o False y lo imprimen):
    leer_eventos(db, uuid, tipo) -> list[dict]                data + paciente_id + fecha (+ _dt), más antiguos primero
    ultimo_evento(db, uuid, tipo) -> dict | None
    guardar_evento(db, uuid, tipo, data, cuando=None) -> bool
    leer_registros(db, uuid) -> list[dict]                    un registro por día (el último si hay varios)
    perfil_paciente(db, uuid) -> dict | None
    pacientes_del_medico / vincular_medico / desvincular_paciente
    familiares_del_paciente / vincular_familiar / actualizar_familiar / pacientes_del_familiar
    leer_ficha(db, uuid_pat) -> dict;  guardar_ficha(db, uuid_pat, data, uuid_doc) -> bool
    mensajes(db, uuid) -> list[dict];  enviar_mensaje(db, de, para, texto) -> bool;  nombres(db, uuids) -> dict
    cargar_ejemplo(db, uuid) -> int                           sube 90 días de ejemplo a la cuenta del paciente
"""
from __future__ import annotations

from datetime import datetime, timedelta

from data_base import DatabaseManager

REGISTRO = "registro_diario"


def _ahora() -> datetime:
    return datetime.now().astimezone()


def _plano(r: dict) -> dict:
    return {**(r.get("data") or {}), "paciente_id": r["UUID"], "fecha": (r.get("data") or {}).get("fecha") or str(r["datetime"])[:10],
            "_dt": str(r["datetime"])}


# ---------------------------------------------------------------- eventos (LogPatient)
def leer_eventos(db: DatabaseManager, uuid: str, tipo: str) -> list[dict]:
    if not uuid:
        return []
    try:
        res = db._client.table("LogPatient").select("*").eq("UUID", uuid).eq("event_type", tipo).order("datetime").execute()
        return [_plano(r) for r in res.data]
    except Exception as e:  # noqa: BLE001
        print(f"Error leyendo LogPatient ({tipo}): {e}")
        return []


def ultimo_evento(db: DatabaseManager, uuid: str, tipo: str) -> dict | None:
    if not uuid:
        return None
    try:
        res = (db._client.table("LogPatient").select("*").eq("UUID", uuid).eq("event_type", tipo)
               .order("datetime", desc=True).limit(1).execute())
        return _plano(res.data[0]) if res.data else None
    except Exception as e:  # noqa: BLE001
        print(f"Error leyendo LogPatient ({tipo}): {e}")
        return None


def guardar_evento(db: DatabaseManager, uuid: str, tipo: str, data: dict, cuando: datetime | None = None) -> bool:
    """La PK es (UUID, datetime): se guarda con microsegundos para que dos eventos seguidos no choquen."""
    try:
        fila = {"UUID": uuid, "datetime": (cuando or _ahora()).isoformat(timespec="microseconds"), "event_type": tipo, "data": data}
        return bool(db.insert_rows_database("LogPatient", fila))
    except Exception as e:  # noqa: BLE001
        print(f"Error guardando LogPatient ({tipo}): {e}")
        return False


def leer_registros(db: DatabaseManager, uuid: str) -> list[dict]:
    por_dia: dict[str, dict] = {}
    for r in leer_eventos(db, uuid, REGISTRO):
        por_dia[r["fecha"]] = r
    return [por_dia[k] for k in sorted(por_dia)]


def perfil_paciente(db: DatabaseManager, uuid: str) -> dict | None:
    return ultimo_evento(db, uuid, "perfil")


# ---------------------------------------------------------------- usuarios
def nombres(db: DatabaseManager, uuids: list[str]) -> dict[str, dict]:
    if not uuids:
        return {}
    try:
        res = db._client.table("Users").select("UUID, name, email, role").in_("UUID", list(set(uuids))).execute()
        return {u["UUID"]: u for u in res.data}
    except Exception as e:  # noqa: BLE001
        print(f"Error leyendo Users: {e}")
        return {}


def _usuario_por_email(db: DatabaseManager, email: str, rol: str) -> dict | None:
    try:
        res = db._client.table("Users").select("UUID, name, email, role").eq("email", email.strip().lower()).eq("role", rol).execute()
        return res.data[0] if res.data else None
    except Exception as e:  # noqa: BLE001
        print(f"Error buscando usuario: {e}")
        return None


# ---------------------------------------------------------------- médico <-> paciente
def pacientes_del_medico(db: DatabaseManager, uuid_doc: str) -> list[dict]:
    try:
        rel = db._client.table("Doc-Patient").select("*").eq("UUID_DOC", uuid_doc).is_("endtime", "null").execute()
        ids = [r["UUID_Patient"] for r in rel.data]
        return sorted(nombres(db, ids).values(), key=lambda u: u.get("name") or "")
    except Exception as e:  # noqa: BLE001
        print(f"Error leyendo pacientes del médico: {e}")
        return []


def vincular_medico(db: DatabaseManager, uuid_pat: str, email: str) -> tuple[bool, str]:
    """El paciente añade a su profesional: busca el correo en Users (rol Doctor) y crea el vínculo.

    En Supabase real requiere dos políticas RLS: INSERT en Doc-Patient para el paciente y SELECT
    en Users para que pueda encontrar al profesional antes de vincularse (ver CHANGES_ARCHITECTURE.md).
    """
    u = _usuario_por_email(db, email, "Doctor")
    if not u:
        return False, "No hay ningún profesional con ese correo. Comprueba que esté registrado como «Profesional de la unidad de EM»."
    if any(m["UUID"] == u["UUID"] for m in unidad_del_paciente(db, uuid_pat)):
        return False, f"{u['name']} ya está en tu unidad."
    ok = bool(db.insert_rows_database("Doc-Patient", {"UUID_DOC": u["UUID"], "UUID_Patient": uuid_pat}))
    return ok, (f"{u['name']} ya forma parte de tu unidad." if ok else "No se ha podido añadir. Inténtalo otra vez.")


def desvincular_paciente(db: DatabaseManager, uuid_doc: str, uuid_pat: str) -> bool:
    try:
        db._client.table("Doc-Patient").update({"endtime": _ahora().isoformat()}).eq("UUID_DOC", uuid_doc) \
            .eq("UUID_Patient", uuid_pat).is_("endtime", "null").execute()
        return True
    except Exception as e:  # noqa: BLE001
        print(f"Error dando de baja: {e}")
        return False


def unidad_del_paciente(db: DatabaseManager, uuid_pat: str) -> list[dict]:
    try:
        rel = db._client.table("Doc-Patient").select("*").eq("UUID_Patient", uuid_pat).is_("endtime", "null").execute()
        return list(nombres(db, [r["UUID_DOC"] for r in rel.data]).values())
    except Exception as e:  # noqa: BLE001
        print(f"Error leyendo la unidad: {e}")
        return []


# ---------------------------------------------------------------- familia <-> paciente
def familiares_del_paciente(db: DatabaseManager, uuid_pat: str) -> list[dict]:
    try:
        rel = db._client.table("Family-Patient").select("*").eq("UUID_Patient", uuid_pat).is_("endtime", "null").execute()
        info = nombres(db, [r["UUID_FAM"] for r in rel.data])
        return [{**r, "name": info.get(r["UUID_FAM"], {}).get("name", "Familiar"), "email": info.get(r["UUID_FAM"], {}).get("email", "")}
                for r in rel.data]
    except Exception as e:  # noqa: BLE001
        print(f"Error leyendo familiares: {e}")
        return []


def vincular_familiar(db: DatabaseManager, uuid_pat: str, email: str, relacion: str) -> tuple[bool, str]:
    u = _usuario_por_email(db, email, "Familiar")
    if not u:
        return False, "No hay ninguna cuenta de familiar con ese correo. Pídele que se registre en Kairos como «Familiar»."
    if any(f["UUID_FAM"] == u["UUID"] for f in familiares_del_paciente(db, uuid_pat)):
        return False, f"{u['name']} ya está en tu lista."
    ok = bool(db.insert_rows_database("Family-Patient", {"UUID_FAM": u["UUID"], "UUID_Patient": uuid_pat, "relacion": relacion,
                                                         "comparte_prevision": True, "comparte_notas": True}))
    return ok, (f"{u['name']} ya puede ver lo que compartes." if ok else "No se ha podido añadir.")


def actualizar_familiar(db: DatabaseManager, uuid_pat: str, uuid_fam: str, cambios: dict) -> bool:
    try:
        db._client.table("Family-Patient").update(cambios).eq("UUID_Patient", uuid_pat).eq("UUID_FAM", uuid_fam) \
            .is_("endtime", "null").execute()
        return True
    except Exception as e:  # noqa: BLE001
        print(f"Error actualizando familiar: {e}")
        return False


def pacientes_del_familiar(db: DatabaseManager, uuid_fam: str) -> list[dict]:
    try:
        rel = db._client.table("Family-Patient").select("*").eq("UUID_FAM", uuid_fam).is_("endtime", "null").execute()
        info = nombres(db, [r["UUID_Patient"] for r in rel.data])
        return [{**r, "name": info.get(r["UUID_Patient"], {}).get("name", "Paciente")} for r in rel.data]
    except Exception as e:  # noqa: BLE001
        print(f"Error leyendo pacientes del familiar: {e}")
        return []


# ---------------------------------------------------------------- ficha clínica (la edita la unidad)
def leer_ficha(db: DatabaseManager, uuid_pat: str) -> dict:
    try:
        res = db._client.table("Ficha").select("*").eq("UUID_Patient", uuid_pat).execute()
        return (res.data[0].get("data") or {}) if res.data else {}
    except Exception as e:  # noqa: BLE001
        print(f"Error leyendo ficha: {e}")
        return {}


def guardar_ficha(db: DatabaseManager, uuid_pat: str, data: dict, uuid_doc: str) -> bool:
    try:
        db._client.table("Ficha").upsert({"UUID_Patient": uuid_pat, "data": data, "updated_by": uuid_doc,
                                          "updated_at": _ahora().isoformat()}, on_conflict="UUID_Patient").execute()
        return True
    except Exception as e:  # noqa: BLE001
        print(f"Error guardando ficha: {e}")
        return False


# ---------------------------------------------------------------- mensajes
def mensajes(db: DatabaseManager, uuid: str) -> list[dict]:
    try:
        a = db._client.table("Mensaje").select("*").eq("para", uuid).execute().data
        b = db._client.table("Mensaje").select("*").eq("de", uuid).execute().data
        return sorted({m["id"]: m for m in a + b}.values(), key=lambda m: m.get("creado") or "")
    except Exception as e:  # noqa: BLE001
        print(f"Error leyendo mensajes: {e}")
        return []


def enviar_mensaje(db: DatabaseManager, de: str, para: str, texto: str) -> bool:
    if not texto.strip():
        return False
    return bool(db.insert_rows_database("Mensaje", {"de": de, "para": para, "texto": texto.strip()[:500]}))


# ---------------------------------------------------------------- historial de ejemplo
def cargar_ejemplo(db: DatabaseManager, uuid: str, paciente_demo: str = "PAC_006") -> int:
    """Sube 90 días del dataset a la cuenta del propio paciente (la RLS lo permite: inserta sus filas)."""
    from kairos_service import filas_demo
    ya = {r["fecha"] for r in leer_registros(db, uuid)}
    filas = [f for f in filas_demo(paciente_demo) if f["fecha"] not in ya]
    tz = _ahora().tzinfo
    lote = [{"UUID": uuid, "datetime": datetime.fromisoformat(f["fecha"]).replace(hour=20, tzinfo=tz).isoformat(),
             "event_type": REGISTRO, "data": {k: v for k, v in f.items() if k != "paciente_id"}} for f in filas]
    try:
        for i in range(0, len(lote), 50):
            db.insert_rows_database("LogPatient", lote[i:i + 50])
        return len(lote)
    except Exception as e:  # noqa: BLE001
        print(f"Error cargando ejemplo: {e}")
        return 0


def hace(dt_iso: str) -> str:
    """'hace 3 h', 'ayer'... para mostrar cuándo llegó algo."""
    try:
        d = _ahora() - datetime.fromisoformat(dt_iso)
    except ValueError:
        return ""
    if d < timedelta(hours=1):
        return f"hace {max(1, int(d.total_seconds() // 60))} min"
    if d < timedelta(days=1):
        return f"hace {int(d.total_seconds() // 3600)} h"
    return "ayer" if d < timedelta(days=2) else f"hace {d.days} días"
