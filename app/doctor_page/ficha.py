"""
Propósito:
    Pestaña "Ficha" del médico: datos que da el paciente (provincia, sexo, edad, actividades), ficha clínica que edita
    la unidad (tipo de EM, diagnóstico, tratamiento, EDSS, comorbilidades con recuento, escalas Barthel y HADS),
    episodios para confirmar (posible brote -> brote / pseudobrote / descartado), últimos síntomas y mensaje al paciente.
    Kairos no diagnostica (Calabrese 2019): solo para EM ya diagnosticada; la unidad confirma los brotes.

Dependencias / Tablas: flet, theme_kairos, kairos_data (Ficha, LogPatient "perfil"/"aviso"/"registro_diario", Mensaje),
    doctor_page.kairos_pacientes, kairos_service (nombres de síntomas).

Contrato de Entrada/Salida:
    FichaDoctor(app) -> build() -> ft.Control ; seleccionar(uuid_paciente: str) -> None
    app: GeneralManagerDoctor (page, db, perfil, abrir_informe)
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import flet as ft

import theme_kairos as K
from kairos_data import enviar_mensaje, guardar_ficha, leer_eventos, leer_ficha, leer_registros, pacientes_del_medico, perfil_paciente
from kairos_service import SINTOMAS, SINTOMAS_ES

TIPOS_EM = ["Remitente-recurrente", "Secundaria progresiva", "Primaria progresiva", "Síndrome clínico aislado"]
COMORBILIDADES = ["Depresión", "Ansiedad", "Hipertensión", "Diabetes", "Colesterol alto", "Enfermedad del corazón", "Epilepsia",
                  "Enfermedad pulmonar", "Tiroides", "Migraña", "Dolor crónico", "Apnea del sueño"]
EDSS = [f"{x / 2:.1f}" for x in range(0, 21)]


class FichaDoctor:
    def __init__(self, app) -> None:
        self.app, self.db = app, app.db
        self.uuid_doc: str = app.perfil.get("UUID", "")
        self.paciente: str | None = None
        self.raiz = ft.Container(expand=True)
        self.estado = ""
        self.ficha: dict = {}

    def seleccionar(self, uuid_paciente: str) -> None:
        self.paciente = uuid_paciente
        self.ficha = {}

    # ---------- acciones ----------
    def _cambiar_paciente(self, e) -> None:
        self.seleccionar(e.control.value)
        self._pintar()

    def _set(self, k: str, v) -> None:
        self.ficha[k] = v

    def _sync(self) -> None:
        """Guarda en memoria lo escrito en los campos antes de repintar (para no perderlo)."""
        for k, campo in (("tratamiento", "campo_tto"), ("anio_dx", "campo_dx"), ("notas", "campo_notas")):
            if hasattr(self, campo):
                self.ficha[k] = getattr(self, campo).value or ""

    def _toggle_com(self, c: str) -> None:
        self._sync()
        com = set(self.ficha.get("comorbilidades") or []) ^ {c}
        self.ficha["comorbilidades"] = [x for x in COMORBILIDADES if x in com]
        self._pintar(recargar=False)

    def _guardar(self, _=None) -> None:
        f = dict(self.ficha)
        b, h = self.campo_barthel.value, self.campo_hads.value
        try:
            if b or h:
                f.setdefault("escalas", []).append({"fecha": date.today().isoformat(), **({"barthel": int(b)} if b else {}), **({"hads_d": int(h)} if h else {})})
        except ValueError:
            self.estado = "Barthel y HADS deben ser números."
            self._pintar(recargar=False)
            return
        f["notas"] = self.campo_notas.value or ""
        f["tratamiento"] = self.campo_tto.value or ""
        f["anio_dx"] = self.campo_dx.value or ""
        ok = guardar_ficha(self.db, self.paciente or "", f, self.uuid_doc)
        self.estado = "Ficha guardada." if ok else "No se ha podido guardar la ficha (¿vínculo activo?)."
        self._pintar()

    def _episodio(self, fecha: str, estado: str) -> None:
        self._sync()
        eps = [e for e in (self.ficha.get("episodios") or []) if e.get("fecha") != fecha]
        eps.append({"fecha": fecha, "estado": estado, "confirmado": datetime.now().astimezone().isoformat()})
        self.ficha["episodios"] = sorted(eps, key=lambda e: e["fecha"])
        ok = guardar_ficha(self.db, self.paciente or "", self.ficha, self.uuid_doc)
        self.estado = f"Episodio del {fecha} marcado como {estado}." if ok else "No se ha podido guardar."
        self._pintar()

    def _mensaje(self, _=None) -> None:
        ok = enviar_mensaje(self.db, self.uuid_doc, self.paciente or "", self.campo_msg.value or "")
        self.estado = "Mensaje enviado al paciente." if ok else "Escribe un mensaje."
        self._pintar(recargar=False)

    # ---------- UI ----------
    def _contenido(self, recargar: bool) -> list[ft.Control]:
        pacs = pacientes_del_medico(self.db, self.uuid_doc)
        if not pacs:
            return [K.titulo("Ficha", 24), K.vacio("Aún no tienes pacientes.")]
        if self.paciente not in [p["UUID"] for p in pacs]:
            self.seleccionar(pacs[0]["UUID"])
        if recargar or not self.ficha:
            self.ficha = leer_ficha(self.db, self.paciente or "")
        f = self.ficha
        nombre = next(p["name"] for p in pacs if p["UUID"] == self.paciente)
        perfil = perfil_paciente(self.db, self.paciente or "") or {}
        edad = date.today().year - int(perfil["anio_nacimiento"]) if perfil.get("anio_nacimiento") else None

        cab = ft.Row([K.titulo(f"Ficha · {nombre}", 24),
                      ft.Dropdown(label="Paciente", width=240, value=self.paciente, options=[ft.dropdown.Option(p["UUID"], p["name"]) for p in pacs],
                                  on_select=self._cambiar_paciente),
                      ft.Button("Informe de visita", icon=ft.Icons.DESCRIPTION_ROUNDED, bgcolor=K.NARANJA, color="white",
                                on_click=lambda e: self.app.abrir_informe(self.paciente))], wrap=True, spacing=12)
        cab = ft.Container(cab, padding=ft.Padding.only(top=8))
        fila = lambda a, b: ft.Row([ft.Text(a, size=13, color=K.GRIS, width=150), ft.Text(str(b) if b not in (None, "", []) else "—", size=15, expand=True)])  # noqa: E731
        datos_pac = K.tarjeta(K.seccion("Lo que cuenta el paciente"), fila("Provincia", perfil.get("provincia")), fila("Sexo", perfil.get("sexo")),
                              fila("Edad", f"{edad} años" if edad else None), fila("Actividades", ", ".join(perfil.get("actividades") or [])),
                              fila("Aviso diario", perfil.get("hora_aviso")))

        self.campo_dx = ft.TextField(label="Año del diagnóstico", value=str(f.get("anio_dx") or ""), width=170, text_size=15)
        self.campo_tto = ft.TextField(label="Tratamiento modificador", value=f.get("tratamiento") or "", width=300, text_size=15)
        self.campo_notas = ft.TextField(label="Notas de la unidad", value=f.get("notas") or "", multiline=True, min_lines=2, text_size=15)
        esc = (f.get("escalas") or [{}])[-1]
        self.campo_barthel = ft.TextField(label=f"Barthel 0-100 (último: {esc.get('barthel', '—')})", width=230, text_size=15, keyboard_type=ft.KeyboardType.NUMBER)
        self.campo_hads = ft.TextField(label=f"HADS-D 0-21 (último: {esc.get('hads_d', '—')})", width=230, text_size=15, keyboard_type=ft.KeyboardType.NUMBER)
        com = f.get("comorbilidades") or []
        clinica = K.tarjeta(
            K.seccion("Ficha clínica (la edita la unidad; el paciente la ve en su perfil)"),
            ft.Row([ft.Dropdown(label="Tipo de EM", width=260, value=f.get("tipo_em"), options=[ft.dropdown.Option(t) for t in TIPOS_EM],
                                on_select=lambda e: self._set("tipo_em", e.control.value)),
                    self.campo_dx,
                    ft.Dropdown(label="EDSS", width=120, value=f"{float(f['edss']):.1f}" if f.get("edss") not in (None, "") else None,
                                options=[ft.dropdown.Option(x) for x in EDSS], on_select=lambda e: self._set("edss", float(e.control.value)))], wrap=True, spacing=10),
            self.campo_tto,
            ft.Text(f"Comorbilidades ({len(com)}) · cada una suma ≈ +0,18 de EDSS (Zhang 2018); la depresión es el factor más ligado a la fatiga (Berrigan 2016)",
                    size=13, color=K.GRIS),
            ft.Row([K.chip(c, c in com, lambda e, c=c: self._toggle_com(c), 14) for c in COMORBILIDADES], wrap=True, spacing=6, run_spacing=6),
            ft.Row([self.campo_barthel, self.campo_hads], wrap=True, spacing=10), self.campo_notas,
            ft.Row([ft.Button("Guardar ficha", icon=ft.Icons.SAVE_ROUNDED, bgcolor=K.NARANJA, color="white", on_click=self._guardar)]))

        # Episodios: avisos de síntomas > 24 h / urgencia para que la unidad los confirme
        avisos = leer_eventos(self.db, self.paciente or "", "aviso")
        registros = leer_registros(self.db, self.paciente or "")
        posibles = {a["fecha"]: a.get("tipo", "sintomas_24h") for a in avisos}
        posibles.update({r["fecha"]: "sintomas_24h" for r in registros if int(r.get("sintomas_persisten_24h") or 0)})
        estados = {e["fecha"]: e["estado"] for e in (f.get("episodios") or [])}
        lineas = []
        for fe in sorted(posibles, reverse=True)[:6]:
            est = estados.get(fe)
            botones = [ft.TextButton(t, on_click=lambda e, fe=fe, t=t: self._episodio(fe, t.lower()),
                                     style=ft.ButtonStyle(padding=ft.Padding.symmetric(horizontal=8, vertical=0)))
                       for t in ("Brote", "Pseudobrote", "Descartado")]
            lineas.append(ft.Row([ft.Text(f"{fe}", size=15, width=95), ft.Text("Urgencia" if posibles[fe] == "urgencia" else "> 24 h", size=14, width=70),
                                  ft.Text(est.capitalize() if est else "Pendiente", size=14, weight=ft.FontWeight.BOLD, color=K.TINTA if est else K.ROJO, width=90),
                                  *botones], spacing=4))
        episodios = K.tarjeta(K.seccion("Episodios para confirmar (síntomas > 24 h: la app avisa, la unidad decide)"),
                              *(lineas or [K.texto("Sin avisos de síntomas > 24 h.", 15, K.GRIS)]))

        ult7 = [r for r in registros if r["fecha"] >= (date.today() - timedelta(days=7)).isoformat()]
        sint = sorted({SINTOMAS_ES[s] for r in ult7 for s in SINTOMAS if int(r.get(s) or 0)})
        self.campo_msg = ft.TextField(label=f"Mensaje para {nombre.split(' ')[0]}", text_size=15, expand=True, on_submit=self._mensaje)
        otros = K.tarjeta(K.seccion("Últimos 7 días"), K.texto(", ".join(sint) if sint else "Sin síntomas registrados.", 15),
                          K.seccion("Mensaje al paciente (extra: el contacto habitual es la enfermera por teléfono)"),
                          ft.Row([self.campo_msg, ft.IconButton(ft.Icons.SEND_ROUNDED, icon_color=K.NARANJA, on_click=self._mensaje)]))
        hijos: list[ft.Control] = [cab]
        if self.estado:
            hijos.append(K.tarjeta(K.texto(self.estado, 16, K.NARANJA_OSCURO, True), bg=K.NARANJA_CLARO, padding=12))
        hijos += [ft.Row([ft.Container(datos_pac, expand=1), ft.Container(episodios, expand=1)], vertical_alignment=ft.CrossAxisAlignment.START),
                  clinica, otros]
        return hijos

    def _pintar(self, recargar: bool = True) -> None:
        try:
            hijos = self._contenido(recargar)
        except Exception as e:  # noqa: BLE001 - nunca romper la UI
            print(f"Error en la ficha: {e}")
            hijos = [K.titulo("Ficha", 24), K.texto(f"No se ha podido cargar: {e}", color=K.ROJO)]
        self.raiz.content = K.pantalla(*hijos, spacing=12)
        K.refrescar(self.raiz)

    def build(self) -> ft.Control:
        self.estado = ""
        self._pintar()
        return self.raiz
