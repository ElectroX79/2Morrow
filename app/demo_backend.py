"""
Propósito:
    Modo demostración sin cuenta: un DatabaseManager que guarda todo en memoria con la misma interfaz que Supabase
    (table().select().eq().in_().is_().order().limit().insert().update().upsert().delete().execute()).
    Así toda la app (paciente, familiar y médico) funciona igual sin red, para probar y para la DemoFair.

Dependencias / Tablas:
    data_base.DatabaseManager, kairos_service (historial de ejemplo del dataset). Simula las tablas Users, Doctor,
    Patient, Doc-Patient, LogPatient, Family-Patient, Ficha y Mensaje. No toca Supabase.

Contrato de Entrada/Salida:
    DemoDatabase() -> DatabaseManager en memoria, ya sembrado (2 profesionales, 8 pacientes con 90 días, 1 familiar).
    DemoDatabase.perfil(rol: str) -> dict   perfil {"UUID", "name", "email", "role"} para entrar como ese rol.
    Los datos se pierden al cerrar la app.
"""
from __future__ import annotations

import copy
import itertools
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any

from data_base import DatabaseManager

DOCTORA = "00000000-0000-4000-8000-000000000d01"
DOCTOR2 = "00000000-0000-4000-8000-000000000d02"  # segundo profesional: sirve para probar que el paciente lo añade
FAMILIAR = "00000000-0000-4000-8000-000000000f01"
COHORTE = [  # (paciente del dataset, nombre, sexo, provincia)
    ("PAC_006", "Marta García", "Femenino", "Barcelona"), ("PAC_018", "Jordi Puig", "Masculino", "Girona"),
    ("PAC_010", "Laura Serra", "Femenino", "Tarragona"), ("PAC_061", "Núria Vidal", "Femenino", "Barcelona"),
    ("PAC_007", "Pere Mas", "Masculino", "Lleida"), ("PAC_042", "Anna Roca", "Femenino", "Barcelona"),
    ("PAC_090", "Carles Ferrer", "Masculino", "Girona"), ("PAC_029", "Sílvia Torres", "Femenino", "Tarragona"),
]


class _Query:
    def __init__(self, store: dict[str, list[dict]], tabla: str) -> None:
        self.store, self.tabla = store, tabla
        self.filtros: list = []
        self.orden: tuple[str, bool] | None = None
        self.lim: int | None = None
        self.op, self.payload, self.cols = "select", None, "*"

    # --- construcción ---
    def select(self, cols: str = "*") -> "_Query":
        self.op, self.cols = "select", cols
        return self

    def insert(self, rows: Any) -> "_Query":
        self.op, self.payload = "insert", rows
        return self

    def upsert(self, rows: Any, on_conflict: str | None = None) -> "_Query":
        self.op, self.payload, self.conflicto = "upsert", rows, on_conflict
        return self

    def update(self, data: dict) -> "_Query":
        self.op, self.payload = "update", data
        return self

    def delete(self) -> "_Query":
        self.op = "delete"
        return self

    def eq(self, c: str, v: Any) -> "_Query":
        self.filtros.append(lambda r: r.get(c) == v)
        return self

    def neq(self, c: str, v: Any) -> "_Query":
        self.filtros.append(lambda r: r.get(c) != v)
        return self

    def in_(self, c: str, vs: list) -> "_Query":
        self.filtros.append(lambda r: r.get(c) in vs)
        return self

    def is_(self, c: str, v: str) -> "_Query":
        self.filtros.append(lambda r: (r.get(c) is None) == (str(v).lower() == "null"))
        return self

    def gte(self, c: str, v: Any) -> "_Query":
        self.filtros.append(lambda r: r.get(c) is not None and r.get(c) >= v)
        return self

    def order(self, c: str, desc: bool = False) -> "_Query":
        self.orden = (c, desc)
        return self

    def limit(self, n: int) -> "_Query":
        self.lim = n
        return self

    # --- ejecución ---
    def _ok(self, r: dict) -> bool:
        return all(f(r) for f in self.filtros)

    def execute(self) -> SimpleNamespace:
        filas = self.store.setdefault(self.tabla, [])
        if self.op == "insert":
            nuevas = [dict(x) for x in (self.payload if isinstance(self.payload, list) else [self.payload])]
            for n in nuevas:
                if self.tabla == "Mensaje" and "id" not in n:
                    n["id"] = len(filas) + 1
                    n.setdefault("creado", datetime.now().astimezone().isoformat())
                    n.setdefault("leido", False)
            filas.extend(nuevas)
            return SimpleNamespace(data=copy.deepcopy(nuevas))
        if self.op == "upsert":
            nuevas = self.payload if isinstance(self.payload, list) else [self.payload]
            claves = [k.strip() for k in (self.conflicto or "").split(",") if k.strip()] or [next(iter(nuevas[0]))]
            for n in nuevas:
                previa = next((r for r in filas if all(r.get(k) == n.get(k) for k in claves)), None)
                if previa:
                    previa.update(copy.deepcopy(n))
                else:
                    filas.append(copy.deepcopy(n))
            return SimpleNamespace(data=copy.deepcopy(nuevas))
        sel = [r for r in filas if self._ok(r)]
        if self.op == "update":
            for r in sel:
                r.update(copy.deepcopy(self.payload))
            return SimpleNamespace(data=copy.deepcopy(sel))
        if self.op == "delete":
            self.store[self.tabla] = [r for r in filas if not self._ok(r)]
            return SimpleNamespace(data=copy.deepcopy(sel))
        if self.orden:
            c, desc = self.orden
            sel = sorted(sel, key=lambda r: (r.get(c) is None, r.get(c)), reverse=desc)
        if self.lim is not None:
            sel = sel[: self.lim]
        if self.cols.strip() != "*":
            cs = [c.strip() for c in self.cols.split(",")]
            sel = [{c: r.get(c) for c in cs} for r in sel]
        return SimpleNamespace(data=copy.deepcopy(sel))


class _MemoryClient:
    def __init__(self) -> None:
        self.store: dict[str, list[dict]] = {}

    def table(self, nombre: str) -> _Query:
        return _Query(self.store, nombre)


class DemoDatabase(DatabaseManager):
    """DatabaseManager en memoria (modo demostración)."""

    demo = True

    def __init__(self) -> None:
        super().__init__()
        self._client = _MemoryClient()  # type: ignore[assignment]
        self._sembrar()
        self._publicar_previsiones()

    def connect_database(self) -> bool:
        return True

    def logged(self) -> bool:
        return True

    def insert_rows_database(self, table_name: str, rows: dict | list[dict]) -> list[dict]:
        return self._client.table(table_name).insert(rows).execute().data

    def perfil(self, rol: str) -> dict:
        uuid = {"Doctor": DOCTORA, "Familiar": FAMILIAR}.get(rol, _uuid_paciente(0))
        return next(u for u in self._client.store["Users"] if u["UUID"] == uuid)

    def _publicar_previsiones(self) -> None:
        from kairos_data import leer_registros
        from kairos_flujos import publicar_prevision
        from kairos_service import prediccion_manana
        for i in range(len(COHORTE)):
            u = _uuid_paciente(i)
            publicar_prevision(self, u, prediccion_manana(leer_registros(self, u)))

    # --- datos de ejemplo ---
    def _sembrar(self) -> None:
        from kairos_service import filas_demo

        s = self._client.store
        s["Users"] = [{"UUID": DOCTORA, "name": "Dra. Laura Ruiz", "email": "dra.ruiz@demo.kairos", "role": "Doctor"},
                      {"UUID": DOCTOR2, "name": "Dr. Marc Soler", "email": "marc.soler@demo.kairos", "role": "Doctor"},
                      {"UUID": FAMILIAR, "name": "Jordi García", "email": "jordi@demo.kairos", "role": "Familiar"}]
        s["Doctor"], s["Patient"], s["Doc-Patient"], s["LogPatient"] = [{"UUID": DOCTORA}, {"UUID": DOCTOR2}], [], [], []
        s["Family-Patient"], s["Ficha"], s["Mensaje"] = [], [], []
        hoy = datetime.now().astimezone().replace(hour=20, minute=0, second=0, microsecond=0)
        reloj = itertools.count()
        for i, (pid, nombre, sexo, prov) in enumerate(COHORTE):
            u = _uuid_paciente(i)
            s["Users"].append({"UUID": u, "name": nombre, "email": f"{nombre.split()[0].lower()}@demo.kairos", "role": "Paciente"})
            s["Patient"].append({"UUID": u})
            s["Doc-Patient"].append({"UUID_DOC": DOCTORA, "UUID_Patient": u, "starttime": (hoy - timedelta(days=200)).isoformat(), "endtime": None})
            filas = filas_demo(pid)
            if i == 1 and len(filas) >= 2:  # un paciente con síntomas > 24 h para ver el rojo del semáforo
                for f in filas[-2:]:
                    f["parestesias"] = 1
                filas[-1]["sintomas_persisten_24h"] = 1
            for f in filas:
                dt = datetime.fromisoformat(f["fecha"]).replace(hour=20, tzinfo=hoy.tzinfo)
                datos = {k: v for k, v in f.items() if k not in ("paciente_id",)}
                s["LogPatient"].append({"UUID": u, "datetime": dt.isoformat(), "event_type": "registro_diario", "data": datos})
            s["LogPatient"].append({"UUID": u, "datetime": (hoy - timedelta(days=95, microseconds=next(reloj))).isoformat(), "event_type": "perfil",
                                    "data": {"provincia": prov, "sexo": sexo, "anio_nacimiento": 1975 + i * 2,
                                             "actividades": ["Caminar por la mañana", "Leer", "Cocinar"],
                                             "permisos": {"meteo": True, "unidad": True, "familia": True}, "hora_aviso": "21:00"}})
            s["Ficha"].append({"UUID_Patient": u, "updated_by": DOCTORA, "updated_at": (hoy - timedelta(days=60)).isoformat(),
                               "data": {"tipo_em": "Remitente-recurrente" if i % 3 else "Secundaria progresiva", "anio_dx": 2012 + i,
                                        "tratamiento": ["Ocrelizumab", "Dimetilfumarato", "Natalizumab"][i % 3], "edss": [2.0, 3.5, 1.5, 4.0][i % 4],
                                        "comorbilidades": ["Depresión"] if i % 2 == 0 else [], "notas": "", "episodios": []}})
        marta = _uuid_paciente(0)
        s["Family-Patient"].append({"UUID_FAM": FAMILIAR, "UUID_Patient": marta, "relacion": "Pareja", "comparte_prevision": True,
                                    "comparte_notas": True, "starttime": (hoy - timedelta(days=30)).isoformat(), "endtime": None})
        # Gastos e impacto de ejemplo para Marta (para ver el coste oculto en el informe)
        cats = [("Taxi o transporte", 18, "Taxi a la consulta", False),
                ("Fisioterapia", 45, "Sesión de fisioterapia", True),
                ("Farmacia", 12, "Medicación", True),
                ("Ayuda en casa", 60, "Ayuda para la limpieza", True),
                ("Aire acondicionado", 35, "Factura de la luz", True)]
        for d in range(0, 88, 3):
            c, imp, concepto, factura = cats[d % len(cats)]
            dt = hoy - timedelta(days=d, hours=2, microseconds=next(reloj))
            s["LogPatient"].append({"UUID": marta, "datetime": dt.isoformat(), "event_type": "gasto",
                                    "data": {"fecha": dt.date().isoformat(), "categoria": c, "importe_eur": imp + (d % 7) * 3,
                                             "concepto": concepto, "factura": factura}})
            if d % 9 == 0:
                s["LogPatient"].append({"UUID": marta, "datetime": (dt - timedelta(minutes=5)).isoformat(), "event_type": "impacto",
                                        "data": {"fecha": dt.date().isoformat(), "trabajo_perdido": int(d % 2 == 0), "planes_cancelados": int(d % 2 == 1)}})
        for d, (m, e) in enumerate([(14, 62), (12, 68), (15, 55)]):
            dt = hoy - timedelta(days=75 - d * 30, hours=3)
            s["LogPatient"].append({"UUID": marta, "datetime": dt.isoformat(), "event_type": "cuestionario",
                                    "data": {"fecha": dt.date().isoformat(), "mfis5": m, "eq5d_vas": e}})
        s["Mensaje"].append({"id": 1, "de": FAMILIAR, "para": marta, "texto": "¡Ánimo! Mañana te llevo yo a fisio.",
                             "creado": (hoy - timedelta(hours=3)).isoformat(), "leido": False})


def _uuid_paciente(i: int) -> str:
    return f"00000000-0000-4000-8000-0000000000{i + 1:02d}"
