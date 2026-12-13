"""Check-in tab: daily check-in and monthly questionnaire."""
from __future__ import annotations

from datetime import date, timedelta

import flet as ft

import theme_kairos as K
from kairos_data import last_event, patient_profile, read_records, save_event
from kairos_flows import save_day
from kairos_service import SYMPTOMS, SYMPTOM_LABELS
from patient_page.voice_checkin import VoiceCheckIn
from weather_service import today_tomorrow_tmax

QUESTIONS = [
    ("cansancio", "Quant cansament has tingut avui?", ["Poc, amb energia", "Una mica", "Força", "Moltíssim, esgotament"], [2, 4, 6, 9]),
    ("horas_sueno", "Quant has dormit aquesta nit?", ["Menys de 5 h", "5-6 h", "6-7 h", "7-8 h", "Més de 8 h"], [4.5, 5.5, 6.5, 7.5, 8.5]),
    ("nivel_estres", "I l'estrès d'avui?", ["Tranquil", "Normal", "Força", "Molt"], [0, 1, 2, 3]),
]
EMERGENCIES = ["Pèrdua sobtada de visió", "No puc moure un costat del cos", "Em costa parlar o empassar", "Febre alta i empitjorament"]
MFIS5 = ["He estat menys alerta", "He hagut de limitar el que faig fora de casa", "M'ha costat mantenir l'esforç físic molt de temps",
         "He pogut fer menys tasques que requereixen esforç físic", "M'ha costat concentrar-me"]
FREQUENCY = ["Mai", "Poques vegades", "De vegades", "Sovint", "Gairebé sempre"]
UNIT_PHONE = "932 483 000"


def _season(d: date) -> str:
    # Dataset values: keep them untranslated (they are stored in `estacion`).
    return ["Invierno", "Primavera", "Verano", "Otono"][(d.month % 12) // 3]


class CheckInPatient:
    def __init__(self, app) -> None:
        self.app = app
        self.root = ft.Container(expand=True)
        self.screen = K.screen()
        self.root.content = self.screen
        self.scroll = self.screen.content
        self.voice = VoiceCheckIn(app.page, self._from_voice)
        self._reset()

    def _from_voice(self, fields: dict, _text: str) -> None:
        """Voice fills the answers and jumps to the first question that is still missing."""
        self.symptoms |= set(fields.pop("sintomas", []))
        self.urgency |= set(fields.pop("urgencias", []))
        self.answers.update(fields)
        missing = [i for i, q in enumerate(QUESTIONS) if q[0] not in self.answers]
        self.step = missing[0] if missing else len(QUESTIONS)
        self._render()

    def _reset(self) -> None:
        self.step, self.answers, self.symptoms, self.urgency = 0, {}, set(), set()
        self.result: dict | None = None
        self.mfis: dict[int, int] = {}
        self.eq = 70
        self.mode = "day"  # day | questionnaire | thanks

    # ---------- logic ----------
    def _answer(self, field: str, value: float) -> None:
        self.answers[field] = value
        self.step += 1
        self._render()

    def _toggle(self, chosen: set, item: str) -> None:
        chosen ^= {item}
        self._render()

    def _save(self, _=None) -> None:
        db, uuid = self.app.db, self.app.profile.get("UUID", "")
        try:
            rows = read_records(db, uuid)
            last = rows[-1] if rows else {}
            province = (patient_profile(db, uuid) or {}).get("provincia", "Barcelona")
            today_temp, _ = today_tomorrow_tmax(province)
            today_temp = today_temp if today_temp is not None else float(last.get("temperatura_c") or 20)
            today = date.today()
            data = {"estacion": _season(today), **self.answers,
                    "indice_sueno": round(min(100, max(0, 10 * float(self.answers.get("horas_sueno", 7))))),
                    "pasos_diarios": last.get("pasos_diarios", 6000), "variacion_pasos_pct": 0.0,
                    "temperatura_c": round(today_temp, 1),
                    "variacion_temperatura_c": round(today_temp - float(last.get("temperatura_c") or today_temp), 1),
                    **{s: int(s in self.symptoms) for s in SYMPTOMS}, "urgencia": sorted(self.urgency)}
            self.result = save_day(db, uuid, data)
        except Exception as e:  # noqa: BLE001 - never break the UI
            print(f"Error saving the check-in: {e}")
            self.result = {"ok": False}
        self.step = len(QUESTIONS) + 1
        self._render()

    def _needs_questionnaire(self) -> bool:
        u = last_event(self.app.db, self.app.profile.get("UUID", ""), "cuestionario")
        return not u or u.get("fecha", "") < (date.today() - timedelta(days=28)).isoformat()

    def _save_questionnaire(self, _=None) -> None:
        if len(self.mfis) < len(MFIS5):
            return
        ok = save_event(self.app.db, self.app.profile.get("UUID", ""), "cuestionario",
                        {"fecha": date.today().isoformat(), "mfis5": sum(self.mfis.values()), "eq5d_vas": int(self.eq)})
        self.mode = "thanks" if ok else "day"
        self._render()

    # ---------- UI ----------
    def _progress(self) -> ft.Control:
        total = len(QUESTIONS) + 1
        return ft.Column([ft.Text(f"Pregunta {min(self.step + 1, total)} de {total}", size=14, color=K.GRAY),
                          ft.ProgressBar(value=min(self.step + 1, total) / total, color=K.ORANGE, bgcolor="#ECEAE6", height=8, border_radius=8)], spacing=4)

    def _question_view(self) -> list[ft.Control]:
        field, question, options, values = QUESTIONS[self.step]
        buttons = [ft.Row([K.big_button(option, lambda e, v=v: self._answer(field, v), self.answers.get(field) == v)])
                   for option, v in zip(options, values)]
        back = [ft.TextButton("Enrere", icon=ft.Icons.ARROW_BACK_ROUNDED, on_click=lambda e: self._back())] if self.step else []
        voice = [self.voice.build()] if self.step == 0 else []
        return [self._progress(), *voice, K.title(question), *buttons, *back]

    def _back(self) -> None:
        self.step = max(0, self.step - 1)
        self._render()

    def _symptoms_view(self) -> list[ft.Control]:
        chips = [K.chip(SYMPTOM_LABELS[s], s in self.symptoms, lambda e, s=s: self._toggle(self.symptoms, s)) for s in SYMPTOMS]
        urgency = [K.chip(u, u in self.urgency, lambda e, u=u: self._toggle(self.urgency, u), 16) for u in EMERGENCIES]
        label = "Res de nou, desa" if not (self.symptoms or self.urgency) else "A punt, desa"
        return [self._progress(), K.title("Has notat algun d'aquests símptomes?"),
                K.text("Marca'ls tots els que notis avui.", color=K.GRAY),
                ft.Row(chips, wrap=True, spacing=10, run_spacing=10),
                K.card(K.section("Senyals d'urgència (si et passa, truca al 112)"), ft.Row(urgency, wrap=True, spacing=8, run_spacing=8), bg="#FFF5F4"),
                ft.Row([K.big_button(label, self._save, True)]),
                ft.TextButton("Enrere", icon=ft.Icons.ARROW_BACK_ROUNDED, on_click=lambda e: self._back())]

    def _done_view(self) -> list[ft.Control]:
        r = self.result or {}
        if not r.get("ok"):
            return [K.title("No s'ha pogut desar"), K.text("Comprova la connexió i torna-ho a provar.", color=K.GRAY),
                    ft.Row([K.big_button("Torna-ho a provar", lambda e: self._save())])]
        children: list[ft.Control] = []
        if r.get("urgente"):
            children.append(K.notice("Truca al 112 o ves a urgències", "El que ens expliques pot ser una urgència. No esperis a demà.", K.RED,
                                     K.action_button("Truca al 112", ft.Icons.CALL_ROUNDED, None, K.RED, True, url="tel:112")))
        elif r.get("aviso_24h"):
            children.append(K.notice("Fa més de 24 h que tens símptomes", "Pot ser un brot. Truca avui a la teva infermera de referència d'EM. "
                                     "La teva unitat ho veurà marcat en vermell i la teva família rebrà l'avís.", K.RED,
                                     K.action_button(f"Truca a la meva unitat · {UNIT_PHONE}", ft.Icons.CALL_ROUNDED, None, K.RED, True,
                                                     url="tel:" + UNIT_PHONE.replace(" ", ""))))
        prediction = r.get("pred") or {}
        children += [ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, color=K.GREEN, size=48), K.title("S'ha desat!")]),
                     K.card(K.section("Demà"), K.text(prediction.get("titulo", ""), K.TEXT_LARGE, bold=True), K.text(prediction.get("frase", "")), bg=K.ORANGE_LIGHT),
                     ft.Row([K.big_button("Veure el meu pla per a demà", lambda e: self.app.go_to("Demà"), True)])]
        if self._needs_questionnaire():
            children.append(K.card(K.section("Qüestionari del mes (2 minuts)"),
                                   K.text("Ajuda la teva unitat a comparar la teva fatiga amb la d'altres visites."),
                                   ft.Row([K.big_button("Fer-ho ara", lambda e: self._go_questionnaire())])))
        return children

    def _go_questionnaire(self) -> None:
        self.mode = "questionnaire"
        self._render()

    def _questionnaire_view(self) -> list[ft.Control]:
        children: list[ft.Control] = [K.title("En les últimes 4 setmanes, per la fatiga…", 24)]
        for i, item in enumerate(MFIS5):
            children.append(K.card(K.text(f"{i + 1}. {item}", bold=True),
                                   ft.Row([K.chip(f, self.mfis.get(i) == j, lambda e, i=i, j=j: self._mark(i, j), 15) for j, f in enumerate(FREQUENCY)],
                                          wrap=True, spacing=6, run_spacing=6)))
        label = ft.Text(f"{int(self.eq)}", size=K.TEXT_LARGE, weight=ft.FontWeight.BOLD, color=K.ORANGE_DARK)

        def move(e) -> None:
            self.eq = e.control.value
            label.value = f"{int(self.eq)}"
            K.refresh(label)
        children.append(K.card(K.text("Com de bona és la teva salut avui? (0 = la pitjor, 100 = la millor)", bold=True),
                               ft.Row([ft.Slider(min=0, max=100, divisions=20, value=self.eq, active_color=K.ORANGE, on_change=move, expand=True), label])))
        ready = len(self.mfis) == len(MFIS5)
        children.append(ft.Row([K.big_button("Desa el qüestionari" if ready else f"Falten {len(MFIS5) - len(self.mfis)} respostes",
                                             self._save_questionnaire, ready)]))
        return children

    def _mark(self, i: int, j: int) -> None:
        self.mfis[i] = j
        self._render()

    def _render(self) -> None:
        if self.mode == "questionnaire":
            children = self._questionnaire_view()
        elif self.mode == "thanks":
            children = [ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, color=K.GREEN, size=48), K.title("Gràcies!")]),
                        K.text("La teva unitat ho veurà en el teu pròxim informe de visita."),
                        ft.Row([K.big_button("Veure el meu pla per a demà", lambda e: self.app.go_to("Demà"), True)])]
        elif self.step < len(QUESTIONS):
            children = self._question_view()
        elif self.step == len(QUESTIONS):
            children = self._symptoms_view()
        else:
            children = self._done_view()
        self.scroll.controls = children
        K.refresh(self.scroll)

    def build(self) -> ft.Control:
        rows = read_records(self.app.db, self.app.profile.get("UUID", ""))
        if self.result is None and rows and rows[-1].get("fecha") == date.today().isoformat() and self.step == 0 and self.mode == "day":
            self.scroll.controls = [ft.Row([ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, color=K.GREEN, size=40), K.title("Avui ja està registrat")]),
                                    K.text("Si alguna cosa ha canviat (per exemple, un símptoma nou), pots tornar a registrar."),
                                    ft.Row([K.big_button("Torna a registrar", lambda e: self._render())]),
                                    ft.Row([K.big_button("Veure el meu pla per a demà", lambda e: self.app.go_to("Demà"), True)])]
            K.refresh(self.scroll)
            return self.root
        if self.mode == "thanks" or self.result is not None:
            self._reset()
        self._render()
        return self.root
