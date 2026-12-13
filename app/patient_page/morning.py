"""Patient's Tomorrow tab: forecast in words, reasons and tips."""
from __future__ import annotations

from datetime import date, timedelta

import flet as ft

import theme_kairos as K
from kairos_data import last_event
from kairos_flows import prediction_for

DAYS = ["dilluns", "dimarts", "dimecres", "dijous", "divendres", "dissabte", "diumenge"]
MONTHS = ["gener", "febrer", "març", "abril", "maig", "juny", "juliol", "agost", "setembre", "octubre", "novembre", "desembre"]
UNIT_PHONE = "932 483 000"  # Hospital del Mar switchboard; in production, the patient's unit number
RISK_IMAGE = {"bajo": "kai/state_green.png", "medio": "kai/state_amber.png", "alto": "kai/state_red.png"}


def long_date(d: date) -> str:
    return f"{DAYS[d.weekday()]}, {d.day} de {MONTHS[d.month - 1]}"


class MorningPatient:
    def __init__(self, app) -> None:
        self.app = app

    def build(self) -> ft.Control:
        try:
            return self._build()
        except Exception as e:  # noqa: BLE001 - a broken forecast must not break the tab
            print(f"Error in morning view: {e}")
            return K.screen(
                K.title("Demà"),
                K.text("No hem pogut calcular la previsió ara mateix. Torna-ho a provar d'aquí a una estona."),
                ft.Row([K.big_button("Torna-ho a provar", lambda e: self.app.go_to("Demà"))]),
            )

    def _build(self) -> ft.Control:
        db, uuid = self.app.db, self.app.profile.get("UUID", "")
        info = prediction_for(db, uuid)
        prediction, rows, tomorrow_temp = info["pred"], info["filas"], info["t_man"]
        today = date.today().isoformat()
        children: list[ft.Control] = [K.text(f"Hola, {self.app.short_name}", K.TEXT_TITLE, bold=True)]

        alert = last_event(db, uuid, "aviso")
        if alert and alert.get("fecha") == today and alert.get("tipo") == "urgencia":
            children.append(K.notice("Truca al 112 o ves a urgències", "El que ens has explicat pot ser una urgència. No esperis a demà.", K.RED,
                                     K.action_button("Truca al 112", ft.Icons.CALL_ROUNDED, None, K.RED, True, url="tel:112")))
        elif prediction.get("aviso_24h"):
            children.append(K.notice("Podria ser un brot", "Fa més de 24 hores que tens símptomes. Truca avui a la teva infermera de referència d'EM. "
                                     "La teva unitat ja ho veu marcat en vermell.", K.RED,
                                     K.action_button(f"Truca a la meva unitat · {UNIT_PHONE}", ft.Icons.CALL_ROUNDED, None, K.RED, True,
                                                     url="tel:" + UNIT_PHONE.replace(" ", ""))))

        registered = bool(rows) and rows[-1].get("fecha") == today
        if not registered:
            children.append(K.card(ft.Row([ft.Icon(ft.Icons.EDIT_NOTE_ROUNDED, color=K.ORANGE, size=30),
                                          ft.Text("Encara no has explicat com ha anat avui.", size=K.TEXT_SIZE, color=K.INK, expand=True)]),
                                   ft.Row([K.big_button("Registra el meu dia (1 minut)", lambda e: self.app.go_to("Registre"), True)]),
                                   bg="white"))

        tomorrow = date.today() + timedelta(days=1)
        color = K.RISK_COLOR.get(prediction.get("riesgo") or "", K.GRAY)
        header = ft.Row([K.text(f"Demà · {long_date(tomorrow)}", 16, K.ORANGE_DARK, True)]
                        + ([K.text(f"{round(tomorrow_temp)}°", K.TEXT_LARGE, bold=True)] if tomorrow_temp is not None else []),
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN)
        energy = [ft.Row([ft.Icon(ft.Icons.BATTERY_CHARGING_FULL_ROUNDED, color=color, size=34),
                          ft.Text("La teva bateria per a demà", size=K.TEXT_SIZE, weight=ft.FontWeight.BOLD,
                                  color=K.RISK_INK.get(prediction.get("riesgo") or "", K.INK))]),
                  ft.ProgressBar(value=prediction["energia"] / 100, color=color, bgcolor="#ECEAE6", height=16, border_radius=8)] if prediction.get("energia") is not None else []
        risk = prediction.get("riesgo")
        state_image = RISK_IMAGE.get(risk or "")
        mascot = (ft.Image(src=state_image, width=120, height=218, fit=ft.BoxFit.CONTAIN, semantics_label="Kai")
                  if state_image else None)
        body = ft.Column([
            K.title(prediction["titulo"]),
            *energy,
            K.risk_chip(risk) if risk else ft.Container(),
            K.text(prediction.get("frase", ""), K.TEXT_LARGE),
        ], spacing=10, tight=True, expand=True)
        children.append(K.card(header, ft.Row([body, mascot], spacing=14, vertical_alignment=ft.CrossAxisAlignment.START) if mascot else body,
                               bg=K.ORANGE_LIGHT))
        if prediction.get("motivos"):
            children.append(K.card(K.section("Per què?"), *[
                ft.Row([ft.Icon(ft.Icons.ARROW_UPWARD_ROUNDED if reason["sube"] else ft.Icons.ARROW_DOWNWARD_ROUNDED,
                               color=K.RED if reason["sube"] else K.GREEN),
                        ft.Text(reason["texto"], size=K.TEXT_SIZE, color=K.INK, expand=True)]) for reason in prediction["motivos"]]))
        if prediction.get("consejos"):
            children.append(K.card(K.section("El teu pla per a demà"), *[
                ft.Row([ft.Icon(ft.Icons.CHECK_ROUNDED, color=K.ORANGE), ft.Text(tip, size=K.TEXT_SIZE, color=K.INK, expand=True)]) for tip in prediction["consejos"]]))
        confidence = {"baixa": "baixa", "mitjana": "mitjana", "alta": "alta"}.get(prediction.get("confianza") or "", "baixa")
        days = prediction.get("dias_base") or 0
        children.append(K.text(f"Kairos no diagnostica: t'ajuda a repartir la teva energia. Estimació basada en {days} dies · confiança {confidence}. Si tens dubtes, truca a la teva unitat.", 14, K.GRAY))
        return K.screen(*children)
