"""
Propósito:
    Pestaña "Semáforo" del médico: todos sus pacientes por color (rojo = síntomas > 24 h o urgencia: llamar;
    ámbar = riesgo alto mañana; verde = estable), con cifras del panel, cansancio de 14 días, adherencia y desencadenante.
    Desde aquí se abre la ficha o el informe de visita, y se añaden o dan de baja pacientes.

Dependencias / Tablas: flet, theme_kairos, doctor_page.kairos_pacientes, kairos_data (Doc-Patient, Users), kairos_service.

Contrato de Entrada/Salida:
    SemaforoDoctor(app) -> build() -> ft.Control     app: GeneralManagerDoctor (page, db, perfil, abrir_ficha, abrir_informe)
"""
from __future__ import annotations

from datetime import date, timedelta

import flet as ft

import theme_kairos as K
from doctor_page.kairos_pacientes import pacientes_con_registros
from kairos_data import desvincular_paciente, vincular_paciente
from kairos_service import informe_visita, prediccion_manana

COL = {"r": K.ROJO, "a": K.AMBAR, "g": K.VERDE}
TXT_SEM = {"r": "Síntomas > 24 h: llamar", "a": "Riesgo alto mañana", "g": "Estable"}
ORDEN = {"r": 0, "a": 1, "g": 2}


def _barras(valores: list[float]) -> ft.Control:
    return ft.Row([ft.Container(width=7, height=max(3, v * 3), bgcolor=K.ROJO if v >= 7 else K.NARANJA if v >= 4 else K.VERDE, border_radius=2,
                                tooltip=f"{v:.0f}/10") for v in valores], spacing=2, vertical_alignment=ft.CrossAxisAlignment.END, height=32)


def resumen_paciente(p: dict) -> dict:
    filas = p["filas"]
    pred = prediccion_manana(filas) if filas else {"riesgo": None}
    ult = filas[-1] if filas else {}
    reciente = ult.get("fecha", "") >= (date.today() - timedelta(days=2)).isoformat()
    urg = any(a.get("tipo") == "urgencia" and a.get("fecha", "") >= (date.today() - timedelta(days=1)).isoformat() for a in p.get("avisos", []))
    sem = "r" if urg or (reciente and int(ult.get("sintomas_persisten_24h") or 0)) else "a" if pred.get("riesgo") == "alto" else "g"
    inf = informe_visita(filas, period_days=30) if filas else {"kpis": {}}
    return {**p, "sem": sem, "riesgo": pred.get("riesgo"), "fat14": [float(f.get("cansancio") or 0) for f in filas[-14:]],
            "adh": inf["kpis"].get("adherencia_pct"), "trig": (inf["kpis"].get("disparador_principal") or {}).get("label", "—"),
            "ultimo": ult.get("fecha")}


class SemaforoDoctor:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid: str = app.perfil.get("UUID", "")
        self.raiz = ft.Container(expand=True)
        self.estado = ""
        self.baja_pendiente: str | None = None
        self.email = ft.TextField(label="Correo del paciente (ya registrado en Kairos)", text_size=16, border_radius=12, bgcolor="white", width=380,
                                  keyboard_type=ft.KeyboardType.EMAIL, on_submit=self._anadir)
        self._cache: list[dict] | None = None

    def _anadir(self, _=None) -> None:
        ok, txt = vincular_paciente(self.db, self.uuid, self.email.value or "")
        self.estado = txt
        if ok:
            self.email.value = ""
            self._cache = None
        self._pintar()

    def _pedir_baja(self, pid: str | None) -> None:
        self.baja_pendiente = pid
        self._pintar()

    def _baja(self, pid: str, nombre: str) -> None:
        ok = desvincular_paciente(self.db, self.uuid, pid)
        self.estado = f"{nombre} ya no está en tu panel. Sus datos se conservan." if ok else "No se ha podido dar de baja."
        self.baja_pendiente, self._cache = None, None
        self._pintar()

    def _fila(self, r: dict) -> ft.Control:
        acciones: list[ft.Control]
        if self.baja_pendiente == r["id"]:
            acciones = [ft.Text(f"¿Dar de baja a {r['nombre']}?", size=13, color=K.ROJO),
                        ft.TextButton("Sí, dar de baja", on_click=lambda e, r=r: self._baja(r["id"], r["nombre"])),
                        ft.TextButton("Cancelar", on_click=lambda e: self._pedir_baja(None))]
        else:
            acciones = [ft.OutlinedButton("Ficha", icon=ft.Icons.BADGE_ROUNDED, on_click=lambda e, r=r: self.app.abrir_ficha(r["id"])),
                        ft.Button("Informe de visita", icon=ft.Icons.DESCRIPTION_ROUNDED, on_click=lambda e, r=r: self.app.abrir_informe(r["id"]),
                                  bgcolor=K.NARANJA, color="white"),
                        ft.IconButton(ft.Icons.PERSON_REMOVE_ROUNDED, icon_color=K.GRIS, tooltip="Dar de baja del seguimiento",
                                      on_click=lambda e, r=r: self._pedir_baja(r["id"]))]
        return ft.Container(bgcolor="white", border_radius=14, padding=14, content=ft.Row([
            ft.Container(width=18, height=18, border_radius=9, bgcolor=COL[r["sem"]], tooltip=TXT_SEM[r["sem"]]),
            ft.Column([ft.Text(r["nombre"], size=16, weight=ft.FontWeight.BOLD, color=K.TINTA),
                       ft.Text(TXT_SEM[r["sem"]], size=12, color=COL[r["sem"]] if r["sem"] == "r" else K.GRIS)], spacing=2, width=190),
            ft.Column([ft.Text("Mañana", size=11, color=K.GRIS), K.chip_riesgo(r["riesgo"])], spacing=2, width=130),
            ft.Column([ft.Text("Cansancio 14 días", size=11, color=K.GRIS), _barras(r["fat14"])], spacing=2, width=140),
            ft.Column([ft.Text("Registro 30 d", size=11, color=K.GRIS), ft.Text(f"{r['adh']:.0f} %" if r["adh"] is not None else "—", size=15, weight=ft.FontWeight.BOLD)],
                      spacing=2, width=100),
            ft.Column([ft.Text("Desencadenante principal", size=11, color=K.GRIS), ft.Text(r["trig"], size=13, color=K.TINTA)], spacing=2, expand=True),
            *acciones], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER))

    def _contenido(self) -> list[ft.Control]:
        if self._cache is None:
            self._cache = sorted((resumen_paciente(p) for p in pacientes_con_registros(self.db, self.uuid)), key=lambda r: (ORDEN[r["sem"]], r["nombre"]))
        filas = self._cache
        hoy = (date.today() - timedelta(days=1)).isoformat()
        n = {s: sum(r["sem"] == s for r in filas) for s in "rag"}
        cifras = [("Pacientes", len(filas)), ("Avisos abiertos", n["r"]), ("Riesgo alto mañana", n["a"]),
                  ("Registraron ayer u hoy", sum((r.get("ultimo") or "") >= hoy for r in filas))]
        hijos: list[ft.Control] = [
            K.titulo("Unidad de EM · Semáforo de pacientes", 24),
            ft.Row([ft.Container(expand=True, bgcolor="white", border_radius=14, padding=14, border=ft.Border(top=ft.BorderSide(4, K.NARANJA)),
                                 content=ft.Column([ft.Text(t, size=12, color=K.GRIS), ft.Text(str(v), size=26, weight=ft.FontWeight.BOLD)], spacing=2, tight=True))
                    for t, v in cifras], spacing=10)]
        if self.estado:
            hijos.append(K.tarjeta(K.texto(self.estado, 16, K.NARANJA_OSCURO, True), bg=K.NARANJA_CLARO, padding=12))
        hijos += [self._fila(r) for r in filas] or [K.vacio("Aún no tienes pacientes. Añádelos con su correo.")]
        hijos.append(K.tarjeta(K.seccion("Añadir paciente"), ft.Row([self.email, ft.Button("Añadir", icon=ft.Icons.PERSON_ADD_ROUNDED, bgcolor=K.NARANJA,
                                                                                          color="white", on_click=self._anadir)], wrap=True),
                               K.texto("El paciente se registra en Kairos con su correo; después lo añades aquí.", 13, K.GRIS)))
        return hijos

    def _pintar(self) -> None:
        try:
            hijos = self._contenido()
        except Exception as e:  # noqa: BLE001 - nunca romper la UI
            print(f"Error en el semáforo: {e}")
            hijos = [K.titulo("Semáforo"), K.texto(f"No se ha podido cargar: {e}", color=K.ROJO)]
        self.raiz.content = K.pantalla(*hijos, spacing=10)
        K.refrescar(self.raiz)

    def build(self) -> ft.Control:
        self._cache, self.estado = None, ""
        self._pintar()
        return self.raiz
