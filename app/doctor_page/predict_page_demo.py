"""Lab view to test the predictive model for fatigue and flares."""

import json
import random
import flet as ft
from data_base import DatabaseManager
from predict_service import predict_from_records

RISK_LABELS = {"ALTO": "ALT", "MODERADO": "MODERAT", "BAJO": "BAIX"}


class PredictDemoDoctor:
    def __init__(self, page: ft.Page, db: DatabaseManager, profile: dict):
        self.page = page
        self.db = db
        self.profile = profile

        self.dd_season = ft.Dropdown(
            label="Estació",
            value="Verano",
            width=160,
            options=[
                ft.dropdown.Option("Primavera", "Primavera"),
                ft.dropdown.Option("Verano", "Estiu"),
                ft.dropdown.Option("Otoño", "Tardor"),
                ft.dropdown.Option("Invierno", "Hivern"),
            ],
        )
        self.tf_sleep_hours = ft.TextField(label="Hores de son", value="7.2", width=130)
        self.tf_sleep_index = ft.TextField(label="Índex de son (0-100)", value="72", width=160)
        self.tf_stress = ft.TextField(label="Nivell d'estrès (1-10)", value="4", width=150)
        self.tf_steps = ft.TextField(label="Passos diaris", value="6200", width=140)
        self.tf_steps_var = ft.TextField(label="Var. passos (%)", value="0.0", width=140)
        self.tf_temp = ft.TextField(label="Temperatura (°C)", value="22.0", width=145)
        self.tf_temp_var = ft.TextField(label="Var. temp. (°C)", value="0.5", width=140)

        self.sw_brain_fog = ft.Switch(label="Boira mental", value=False)
        self.sw_blurred_vision = ft.Switch(label="Visió borrosa", value=False)
        self.sw_paresthesia = ft.Switch(label="Parestèsies", value=False)
        self.sw_weakness = ft.Switch(label="Debilitat motora", value=False)
        self.sw_persist_24h = ft.Switch(
            label="⚠️ Símptomes persisteixen >24 h",
            value=False,
            active_color="#E11D48",
        )

        self.result_text = ft.Text(
            "Prem 'Executa la predicció' per avaluar les dades i veure la sortida aquí i al terminal.",
            size=13,
            font_family="monospace",
            color="#334155",
            selectable=True,
        )
        self.risk_badge = ft.Container(
            padding=ft.Padding.symmetric(horizontal=12, vertical=6),
            border_radius=8,
            bgcolor="#E2E8F0",
            content=ft.Text("SENSE AVALUAR", size=12, weight=ft.FontWeight.BOLD, color="#475569"),
        )

    def _randomize_data(self, e):
        """Generate a realistic random profile (stable day, heat/stress fatigue day or possible flare)."""
        scenario = random.choices(["stable", "high_fatigue", "flare_24h"], weights=[0.4, 0.45, 0.15])[0]

        self.dd_season.value = random.choice(["Primavera", "Verano", "Otoño", "Invierno"])

        if scenario == "stable":
            self.tf_sleep_hours.value = str(round(random.uniform(7.0, 8.8), 1))
            self.tf_sleep_index.value = str(random.randint(70, 92))
            self.tf_stress.value = str(random.randint(2, 5))
            self.tf_steps.value = str(random.randint(5500, 9500))
            self.tf_steps_var.value = str(round(random.uniform(-10.0, 15.0), 1))
            self.tf_temp.value = str(round(random.uniform(15.0, 24.0), 1))
            self.tf_temp_var.value = str(round(random.uniform(-1.5, 2.0), 1))
            self.sw_brain_fog.value = False
            self.sw_blurred_vision.value = False
            self.sw_paresthesia.value = False
            self.sw_weakness.value = False
            self.sw_persist_24h.value = False

        elif scenario == "high_fatigue":
            self.dd_season.value = "Verano"
            self.tf_sleep_hours.value = str(round(random.uniform(4.5, 6.0), 1))
            self.tf_sleep_index.value = str(random.randint(35, 55))
            self.tf_stress.value = str(random.randint(7, 10))
            self.tf_steps.value = str(random.randint(1800, 3800))
            self.tf_steps_var.value = str(round(random.uniform(-55.0, -25.0), 1))
            self.tf_temp.value = str(round(random.uniform(28.0, 35.0), 1))
            self.tf_temp_var.value = str(round(random.uniform(4.0, 7.5), 1))
            self.sw_brain_fog.value = random.choice([True, False])
            self.sw_blurred_vision.value = random.choice([True, False])
            self.sw_paresthesia.value = random.choice([True, False])
            self.sw_weakness.value = False
            self.sw_persist_24h.value = False

        else:  # flare_24h
            self.tf_sleep_hours.value = str(round(random.uniform(5.0, 6.8), 1))
            self.tf_sleep_index.value = str(random.randint(40, 62))
            self.tf_stress.value = str(random.randint(6, 9))
            self.tf_steps.value = str(random.randint(1500, 3200))
            self.tf_steps_var.value = str(round(random.uniform(-60.0, -30.0), 1))
            self.tf_temp.value = str(round(random.uniform(20.0, 30.0), 1))
            self.tf_temp_var.value = str(round(random.uniform(1.0, 5.0), 1))
            self.sw_brain_fog.value = True
            self.sw_blurred_vision.value = True
            self.sw_paresthesia.value = True
            self.sw_weakness.value = True
            self.sw_persist_24h.value = True

        if self.page:
            self.page.update()

    def _run_prediction(self, e):
        """Build the payload dict, call predict_service and print the prediction to the console and the UI."""
        try:
            today_record = {
                "paciente_id": self.profile.get("UUID", "DEV_BETA_01"),
                "dia": 3,
                "estacion": self.dd_season.value or "Primavera",
                "horas_sueno": float(self.tf_sleep_hours.value or 7.3),
                "indice_sueno": float(self.tf_sleep_index.value or 72.0),
                "nivel_estres": float(self.tf_stress.value or 4.0),
                "pasos_diarios": float(self.tf_steps.value or 6000.0),
                "variacion_pasos_pct": float(self.tf_steps_var.value or 0.0),
                "temperatura_c": float(self.tf_temp.value or 20.0),
                "variacion_temperatura_c": float(self.tf_temp_var.value or 0.0),
                "boira_mental": int(self.sw_brain_fog.value),
                "vision_borrosa": int(self.sw_blurred_vision.value),
                "parestesias": int(self.sw_paresthesia.value),
                "debilidad_motora": int(self.sw_weakness.value),
                "sintomas_persisten_24h": int(self.sw_persist_24h.value),
            }

            # Simulate 2 baseline previous days + today's record to contextualize rolling(3)
            history = [
                {"paciente_id": today_record["paciente_id"], "dia": 1, "estacion": today_record["estacion"]},
                {"paciente_id": today_record["paciente_id"], "dia": 2, "estacion": today_record["estacion"]},
                today_record,
            ]

            result = predict_from_records(history)

            print("\n=== [PREDICT DEMO - INFERENCE RESULT] ===")
            print(json.dumps(result, indent=2, ensure_ascii=False))
            print("=========================================\n")

            level = result["nivel_riesgo"]
            colors = {
                "ALTO": ("#FEE2E2", "#DC2626"),
                "MODERADO": ("#FEF3C7", "#D97706"),
                "BAJO": ("#DCFCE7", "#16A34A"),
            }
            badge_bg, badge_fg = colors.get(level, ("#E2E8F0", "#475569"))
            self.risk_badge.bgcolor = badge_bg
            self.risk_badge.content = ft.Text(
                f"RISC ESTIMAT {RISK_LABELS.get(level, level)} · {result['probabilidad_riesgo']:.0%}",
                size=12,
                weight=ft.FontWeight.BOLD,
                color=badge_fg,
            )
            self.result_text.value = json.dumps(result, indent=2, ensure_ascii=False)

        except Exception as ex:
            print(f"[PREDICT DEMO ERROR]: {ex}")
            self.result_text.value = f"Error en els paràmetres d'entrada: {ex}"

        if self.page:
            self.page.update()

    def build(self) -> ft.Container:
        return ft.Container(
            expand=True,
            bgcolor="white",
            border_radius=16,
            margin=ft.Margin(24, 24, 24, 0),
            padding=24,
            shadow=ft.BoxShadow(blur_radius=12, color="#0F172A10", offset=ft.Offset(0, 4)),
            content=ft.Column(
                scroll=ft.ScrollMode.AUTO,
                spacing=16,
                controls=[
                    ft.Row(
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        controls=[
                            ft.Column(
                                spacing=2,
                                controls=[
                                    ft.Text(
                                        "Predict Demo · Laboratori d'inferència",
                                        size=22,
                                        weight=ft.FontWeight.BOLD,
                                        color="#0F172A",
                                    ),
                                    ft.Text(
                                        "Introdueix variables clíniques o aleatoritza un escenari per provar el model (.pkl).",
                                        size=13,
                                        color="#64748B",
                                    ),
                                ],
                            ),
                            self.risk_badge,
                        ],
                    ),
                    ft.Divider(height=1, color="#E2E8F0"),
                    ft.Text("Aquesta és una estimació del model; no és un diagnòstic. El professional té l'última paraula.",
                            size=12, color="#64748B"),
                    ft.Text("1. Variables fisiològiques i ambientals", weight=ft.FontWeight.BOLD, color="#1E293B"),
                    ft.Row(
                        wrap=True,
                        spacing=12,
                        run_spacing=12,
                        controls=[
                            self.dd_season,
                            self.tf_sleep_hours,
                            self.tf_sleep_index,
                            self.tf_stress,
                            self.tf_steps,
                            self.tf_steps_var,
                            self.tf_temp,
                            self.tf_temp_var,
                        ],
                    ),
                    ft.Text("2. Simptomatologia reportada avui", weight=ft.FontWeight.BOLD, color="#1E293B"),
                    ft.Row(
                        wrap=True,
                        spacing=20,
                        controls=[
                            self.sw_brain_fog,
                            self.sw_blurred_vision,
                            self.sw_paresthesia,
                            self.sw_weakness,
                            self.sw_persist_24h,
                        ],
                    ),
                    ft.Row(
                        spacing=12,
                        controls=[
                            ft.Button(
                                "Aleatoritza l'escenari",
                                icon=ft.Icons.CASINO_ROUNDED,
                                bgcolor="#F1F5F9",
                                color="#0F172A",
                                on_click=self._randomize_data,
                            ),
                            ft.Button(
                                "Executa la predicció (print + JSON)",
                                icon=ft.Icons.PLAY_ARROW_ROUNDED,
                                bgcolor="#6366F1",
                                color="white",
                                on_click=self._run_prediction,
                            ),
                        ],
                    ),
                    ft.Container(
                        bgcolor="#F8FAFC",
                        border=ft.Border.all(1, "#E2E8F0"),
                        border_radius=12,
                        padding=16,
                        content=self.result_text,
                    ),
                ],
            ),
        )
