"""In-memory DatabaseManager for demo mode, with the same interface as Supabase."""
from __future__ import annotations

import copy
import itertools
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any

from data_base import DatabaseManager

DOCTOR_1 = "00000000-0000-4000-8000-000000000d01"
DOCTOR_2 = "00000000-0000-4000-8000-000000000d02"  # second professional: used to test that the patient adds them
FAMILY_MEMBER = "00000000-0000-4000-8000-000000000f01"
COHORT = [  # (dataset patient, name, sex, province)
    ("PAC_006", "Marta García", "Femení", "Barcelona"), ("PAC_018", "Jordi Puig", "Masculí", "Girona"),
    ("PAC_010", "Laura Serra", "Femení", "Tarragona"), ("PAC_061", "Núria Vidal", "Femení", "Barcelona"),
    ("PAC_007", "Pere Mas", "Masculí", "Lleida"), ("PAC_042", "Anna Roca", "Femení", "Barcelona"),
    ("PAC_090", "Carles Ferrer", "Masculí", "Girona"), ("PAC_029", "Sílvia Torres", "Femení", "Tarragona"),
]


class _Query:
    def __init__(self, store: dict[str, list[dict]], table: str) -> None:
        self.store, self.table = store, table
        self.filters: list = []
        self.ordering: tuple[str, bool] | None = None
        self.limit_value: int | None = None
        self.op, self.payload, self.cols = "select", None, "*"

    # --- construction ---
    def select(self, cols: str = "*") -> "_Query":
        self.op, self.cols = "select", cols
        return self

    def insert(self, rows: Any) -> "_Query":
        self.op, self.payload = "insert", rows
        return self

    def upsert(self, rows: Any, on_conflict: str | None = None) -> "_Query":
        self.op, self.payload, self.conflict = "upsert", rows, on_conflict
        return self

    def update(self, data: dict) -> "_Query":
        self.op, self.payload = "update", data
        return self

    def delete(self) -> "_Query":
        self.op = "delete"
        return self

    def eq(self, c: str, v: Any) -> "_Query":
        self.filters.append(lambda r: r.get(c) == v)
        return self

    def neq(self, c: str, v: Any) -> "_Query":
        self.filters.append(lambda r: r.get(c) != v)
        return self

    def in_(self, c: str, vs: list) -> "_Query":
        self.filters.append(lambda r: r.get(c) in vs)
        return self

    def is_(self, c: str, v: str) -> "_Query":
        self.filters.append(lambda r: (r.get(c) is None) == (str(v).lower() == "null"))
        return self

    def gte(self, c: str, v: Any) -> "_Query":
        self.filters.append(lambda r: r.get(c) is not None and r.get(c) >= v)
        return self

    def order(self, c: str, desc: bool = False) -> "_Query":
        self.ordering = (c, desc)
        return self

    def limit(self, n: int) -> "_Query":
        self.limit_value = n
        return self

    # --- execution ---
    def _ok(self, row: dict) -> bool:
        return all(f(row) for f in self.filters)

    def execute(self) -> SimpleNamespace:
        rows = self.store.setdefault(self.table, [])
        if self.op == "insert":
            new_rows = [dict(x) for x in (self.payload if isinstance(self.payload, list) else [self.payload])]
            for n in new_rows:
                if self.table == "Mensaje" and "id" not in n:
                    n["id"] = len(rows) + 1
                    n.setdefault("creado", datetime.now().astimezone().isoformat())
                    n.setdefault("leido", False)
            rows.extend(new_rows)
            return SimpleNamespace(data=copy.deepcopy(new_rows))
        if self.op == "upsert":
            new_rows = self.payload if isinstance(self.payload, list) else [self.payload]
            keys = [k.strip() for k in (self.conflict or "").split(",") if k.strip()] or [next(iter(new_rows[0]))]
            for n in new_rows:
                existing = next((r for r in rows if all(r.get(k) == n.get(k) for k in keys)), None)
                if existing:
                    existing.update(copy.deepcopy(n))
                else:
                    rows.append(copy.deepcopy(n))
            return SimpleNamespace(data=copy.deepcopy(new_rows))
        selected = [r for r in rows if self._ok(r)]
        if self.op == "update":
            for r in selected:
                r.update(copy.deepcopy(self.payload))
            return SimpleNamespace(data=copy.deepcopy(selected))
        if self.op == "delete":
            self.store[self.table] = [r for r in rows if not self._ok(r)]
            return SimpleNamespace(data=copy.deepcopy(selected))
        if self.ordering:
            c, desc = self.ordering
            selected = sorted(selected, key=lambda r: (r.get(c) is None, r.get(c)), reverse=desc)
        if self.limit_value is not None:
            selected = selected[: self.limit_value]
        if self.cols.strip() != "*":
            cs = [c.strip() for c in self.cols.split(",")]
            selected = [{c: r.get(c) for c in cs} for r in selected]
        return SimpleNamespace(data=copy.deepcopy(selected))


class _MemoryClient:
    def __init__(self) -> None:
        self.store: dict[str, list[dict]] = {}

    def table(self, name: str) -> _Query:
        return _Query(self.store, name)


class DemoDatabase(DatabaseManager):
    """In-memory DatabaseManager (demo mode)."""

    demo = True

    def __init__(self) -> None:
        super().__init__()
        self._client = _MemoryClient()  # type: ignore[assignment]
        self._seed()
        self._publish_predictions()

    def connect_database(self) -> bool:
        return True

    def logged(self) -> bool:
        return True

    def insert_rows_database(self, table_name: str, rows: dict | list[dict]) -> list[dict]:
        return self._client.table(table_name).insert(rows).execute().data

    def profile(self, role: str) -> dict:
        uuid = {"Doctor": DOCTOR_1, "Familiar": FAMILY_MEMBER}.get(role, _patient_uuid(0))
        return next(u for u in self._client.store["Users"] if u["UUID"] == uuid)

    def _publish_predictions(self) -> None:
        from kairos_data import read_records
        from kairos_flows import publish_prediction
        from kairos_service import tomorrow_prediction
        for i in range(len(COHORT)):
            uuid = _patient_uuid(i)
            publish_prediction(self, uuid, tomorrow_prediction(read_records(self, uuid)))

    # --- sample data ---
    def _seed(self) -> None:
        from kairos_service import demo_rows

        s = self._client.store
        s["Users"] = [{"UUID": DOCTOR_1, "name": "Dra. Laura Ruiz", "email": "dra.ruiz@demo.kairos", "role": "Doctor"},
                      {"UUID": DOCTOR_2, "name": "Dr. Marc Soler", "email": "marc.soler@demo.kairos", "role": "Doctor"},
                      {"UUID": FAMILY_MEMBER, "name": "Jordi García", "email": "jordi@demo.kairos", "role": "Familiar"}]
        s["Doctor"], s["Patient"], s["Doc-Patient"], s["LogPatient"] = [{"UUID": DOCTOR_1}, {"UUID": DOCTOR_2}], [], [], []
        s["Family-Patient"], s["Ficha"], s["Mensaje"] = [], [], []
        today = datetime.now().astimezone().replace(hour=20, minute=0, second=0, microsecond=0)
        clock = itertools.count()
        for i, (pid, name, sex, province) in enumerate(COHORT):
            uuid = _patient_uuid(i)
            s["Users"].append({"UUID": uuid, "name": name, "email": f"{name.split()[0].lower()}@demo.kairos", "role": "Paciente"})
            s["Patient"].append({"UUID": uuid})
            s["Doc-Patient"].append({"UUID_DOC": DOCTOR_1, "UUID_Patient": uuid, "starttime": (today - timedelta(days=200)).isoformat(), "endtime": None})
            rows = demo_rows(pid)
            if i == 1 and len(rows) >= 2:  # a patient with symptoms > 24 h so the traffic light shows red
                for row in rows[-2:]:
                    row["parestesias"] = 1
                rows[-1]["sintomas_persisten_24h"] = 1
            for day_index, row in enumerate(rows):
                # Realistic adherence: most patients skip some days; the red patient keeps the last two.
                skip_every = 12 if i == 0 else 6 + (i % 5)
                skipped = day_index % skip_every == (i * 3) % skip_every
                if i == 1 and day_index >= len(rows) - 2:
                    skipped = False
                if i in (2, 4, 6, 7) and day_index >= len(rows) - (1 + i % 2):
                    skipped = True
                if skipped:
                    continue
                dt = datetime.fromisoformat(row["fecha"]).replace(hour=20, tzinfo=today.tzinfo)
                data = {k: v for k, v in row.items() if k not in ("paciente_id",)}
                s["LogPatient"].append({"UUID": uuid, "datetime": dt.isoformat(), "event_type": "registro_diario", "data": data})
            s["LogPatient"].append({"UUID": uuid, "datetime": (today - timedelta(days=95, microseconds=next(clock))).isoformat(), "event_type": "perfil",
                                    "data": {"provincia": province, "sexo": sex, "anio_nacimiento": 1975 + i * 2,
                                             "actividades": ["Caminar pel matí", "Llegir", "Cuinar"],
                                             "permisos": {"meteo": True, "unidad": True, "familia": True}, "hora_aviso": "21:00"}})
            s["Ficha"].append({"UUID_Patient": uuid, "updated_by": DOCTOR_1, "updated_at": (today - timedelta(days=60)).isoformat(),
                               "data": {"tipo_em": "Remitente-recurrente" if i % 3 else "Secundaria progresiva", "anio_dx": 2012 + i,
                                        "tratamiento": ["Ocrelizumab", "Dimetilfumarato", "Natalizumab"][i % 3], "edss": [2.0, 3.5, 1.5, 4.0][i % 4],
                                        "comorbilidades": ["Depresión"] if i % 2 == 0 else [], "notas": "", "episodios": []}})
        marta = _patient_uuid(0)
        s["Family-Patient"].append({"UUID_FAM": FAMILY_MEMBER, "UUID_Patient": marta, "relacion": "Parella", "comparte_prevision": True,
                                    "comparte_notas": True, "starttime": (today - timedelta(days=30)).isoformat(), "endtime": None})
        # Sample expenses and impact for Marta (to see the hidden cost in the report)
        cats = [("Taxi o transport", 18, "Taxi a la consulta", False),
                ("Fisioteràpia", 45, "Sessió de fisioteràpia", True),
                ("Farmàcia", 12, "Medicació", True),
                ("Ajuda a casa", 60, "Ajuda per a la neteja", True),
                ("Aire condicionat", 35, "Factura de la llum", True),
                ("Psicologia", 55, "Sessió de psicologia", True),
                ("Adaptar la casa", 120, "Adaptació del bany", True)]
        for d in range(0, 180, 2):
            month_index = d // 30
            if (d + month_index * 4) % 9 == 0:
                continue
            c, amount, concept, invoice = cats[(d // 2 + month_index) % len(cats)]
            amount = amount + (d % 9) * 4 + month_index * 7
            dt = today - timedelta(days=d, hours=2, microseconds=next(clock))
            s["LogPatient"].append({"UUID": marta, "datetime": dt.isoformat(), "event_type": "gasto",
                                    "data": {"fecha": dt.date().isoformat(), "categoria": c, "importe_eur": amount,
                                             "concepto": concept, "factura": invoice}})
            if d % 9 == 0:
                s["LogPatient"].append({"UUID": marta, "datetime": (dt - timedelta(minutes=5)).isoformat(), "event_type": "impacto",
                                        "data": {"fecha": dt.date().isoformat(), "trabajo_perdido": int(d % 2 == 0), "planes_cancelados": int(d % 2 == 1)}})
        for d, (m, e) in enumerate([(14, 62), (12, 68), (15, 55)]):
            dt = today - timedelta(days=75 - d * 30, hours=3)
            s["LogPatient"].append({"UUID": marta, "datetime": dt.isoformat(), "event_type": "cuestionario",
                                    "data": {"fecha": dt.date().isoformat(), "mfis5": m, "eq5d_vas": e}})
        s["Mensaje"].append({"id": 1, "de": FAMILY_MEMBER, "para": marta, "texto": "Ànims! Demà et porto jo a fisio.",
                             "creado": (today - timedelta(hours=3)).isoformat(), "leido": False})


def _patient_uuid(i: int) -> str:
    return f"00000000-0000-4000-8000-0000000000{i + 1:02d}"
