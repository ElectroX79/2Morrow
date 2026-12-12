"""
Propósito: Vista de laboratorio/demo para testear en tiempo real el modelo predictivo de fatiga y brotes (Predict Demo).
Dependencias / Tablas: flet, random, json, DatabaseManager, prediction_models.predict_service. No muta tablas de Supabase.
Contrato de Entrada/Salida: PredictDemoDoctor(page, db, perfil) -> build() -> ft.Container
"""

import json
import random
import flet as ft
from data_base import DatabaseManager
from predict_service import predecir_desde_registros


class PredictDemoDoctor:
    def __init__(self, page: ft.Page, db: DatabaseManager, perfil: dict):
        self.page = page
        self.db = db
        self.perfil = perfil

        # Controles de entrada para pruebas manuales o aleatorias
        self.dd_estacion = ft.Dropdown(
            label="Estación",
            value="Verano",
            width=160,
            options=[
                ft.dropdown.Option("Primavera"),
                ft.dropdown.Option("Verano"),
                ft.dropdown.Option("Otoño"),
                ft.dropdown.Option("Invierno"),
            ],
        )
        self.tf_horas_sueno = ft.TextField(label="Horas sueño", value="7.2", width=130)
        self.tf_indice_sueno = ft.TextField(label="Índice sueño (0-100)", value="72", width=160)
        self.tf_estres = ft.TextField(label="Nivel estrés (1-10)", value="4", width=150)
        self.tf_pasos = ft.TextField(label="Pasos diarios", value="6200", width=140)
        self.tf_var_pasos = ft.TextField(label="Var. pasos (%)", value="0.0", width=140)
        self.tf_temp = ft.TextField(label="Temperatura (°C)", value="22.0", width=145)
        self.tf_var_temp = ft.TextField(label="Var. temp (°C)", value="0.5", width=140)

        # Switches de síntomas neurológicos
        self.sw_boira = ft.Switch(label="Boira mental", value=False)
        self.sw_vision = ft.Switch(label="Visión borrosa", value=False)
        self.sw_parestesias = ft.Switch(label="Parestesias", value=False)
        self.sw_debilidad = ft.Switch(label="Debilidad motora", value=False)
        self.sw_persisten_24h = ft.Switch(
            label="⚠️ Síntomas persisten >24h",
            value=False,
            active_color="#E11D48",
        )

        # Contenedor visual de salida (además del print en terminal)
        self.texto_resultado = ft.Text(
            "Pulsa 'Ejecutar Predicción' para evaluar los datos y ver el output aquí y en terminal.",
            size=13,
            font_family="monospace",
            color="#334155",
            selectable=True,
        )
        self.badge_riesgo = ft.Container(
            padding=ft.Padding.symmetric(horizontal=12, vertical=6),
            border_radius=8,
            bgcolor="#E2E8F0",
            content=ft.Text("SIN EVALUAR", size=12, weight=ft.FontWeight.BOLD, color="#475569"),
        )

    def _aleatorizar_datos(self, e):
        """Genera un perfil aleatorio realista (día estable, día de fatiga por calor/estrés o posible brote)."""
        escenario = random.choices(["estable", "fatiga_alta", "brote_24h"], weights=[0.4, 0.45, 0.15])[0]

        self.dd_estacion.value = random.choice(["Primavera", "Verano", "Otoño", "Invierno"])

        if escenario == "estable":
            self.tf_horas_sueno.value = str(round(random.uniform(7.0, 8.8), 1))
            self.tf_indice_sueno.value = str(random.randint(70, 92))
            self.tf_estres.value = str(random.randint(2, 5))
            self.tf_pasos.value = str(random.randint(5500, 9500))
            self.tf_var_pasos.value = str(round(random.uniform(-10.0, 15.0), 1))
            self.tf_temp.value = str(round(random.uniform(15.0, 24.0), 1))
            self.tf_var_temp.value = str(round(random.uniform(-1.5, 2.0), 1))
            self.sw_boira.value = False
            self.sw_vision.value = False
            self.sw_parestesias.value = False
            self.sw_debilidad.value = False
            self.sw_persisten_24h.value = False

        elif escenario == "fatiga_alta":
            self.dd_estacion.value = "Verano"
            self.tf_horas_sueno.value = str(round(random.uniform(4.5, 6.0), 1))
            self.tf_indice_sueno.value = str(random.randint(35, 55))
            self.tf_estres.value = str(random.randint(7, 10))
            self.tf_pasos.value = str(random.randint(1800, 3800))
            self.tf_var_pasos.value = str(round(random.uniform(-55.0, -25.0), 1))
            self.tf_temp.value = str(round(random.uniform(28.0, 35.0), 1))
            self.tf_var_temp.value = str(round(random.uniform(4.0, 7.5), 1))
            self.sw_boira.value = random.choice([True, False])
            self.sw_vision.value = random.choice([True, False])
            self.sw_parestesias.value = random.choice([True, False])
            self.sw_debilidad.value = False
            self.sw_persisten_24h.value = False

        else:  # brote_24h
            self.tf_horas_sueno.value = str(round(random.uniform(5.0, 6.8), 1))
            self.tf_indice_sueno.value = str(random.randint(40, 62))
            self.tf_estres.value = str(random.randint(6, 9))
            self.tf_pasos.value = str(random.randint(1500, 3200))
            self.tf_var_pasos.value = str(round(random.uniform(-60.0, -30.0), 1))
            self.tf_temp.value = str(round(random.uniform(20.0, 30.0), 1))
            self.tf_var_temp.value = str(round(random.uniform(1.0, 5.0), 1))
            self.sw_boira.value = True
            self.sw_vision.value = True
            self.sw_parestesias.value = True
            self.sw_debilidad.value = True
            self.sw_persisten_24h.value = True

        if self.page:
            self.page.update()

    def _ejecutar_prediccion(self, e):
        """Construye el payload dict, invoca predict_service y saca la predicción por print y UI."""
        try:
            registro_hoy = {
                "paciente_id": self.perfil.get("UUID", "DEV_BETA_01"),
                "dia": 3,
                "estacion": self.dd_estacion.value or "Primavera",
                "horas_sueno": float(self.tf_horas_sueno.value or 7.3),
                "indice_sueno": float(self.tf_indice_sueno.value or 72.0),
                "nivel_estres": float(self.tf_estres.value or 4.0),
                "pasos_diarios": float(self.tf_pasos.value or 6000.0),
                "variacion_pasos_pct": float(self.tf_var_pasos.value or 0.0),
                "temperatura_c": float(self.tf_temp.value or 20.0),
                "variacion_temperatura_c": float(self.tf_var_temp.value or 0.0),
                "boira_mental": int(self.sw_boira.value),
                "vision_borrosa": int(self.sw_vision.value),
                "parestesias": int(self.sw_parestesias.value),
                "debilidad_motora": int(self.sw_debilidad.value),
                "sintomas_persisten_24h": int(self.sw_persisten_24h.value),
            }

            # Simulamos 2 días previos basales + el registro de hoy para contextualizar rolling(3)
            historial = [
                {"paciente_id": registro_hoy["paciente_id"], "dia": 1, "estacion": registro_hoy["estacion"]},
                {"paciente_id": registro_hoy["paciente_id"], "dia": 2, "estacion": registro_hoy["estacion"]},
                registro_hoy,
            ]

            resultado = predecir_desde_registros(historial)

            # Salida directa por terminal como solicitado
            print("\n=== [PREDICT DEMO - RESULTADO INFERENCIA] ===")
            print(json.dumps(resultado, indent=2, ensure_ascii=False))
            print("=============================================\n")

            # Actualización visual del badge y bloque JSON
            nivel = resultado["nivel_riesgo"]
            colores = {
                "ALTO": ("#FEE2E2", "#DC2626"),
                "MODERADO": ("#FEF3C7", "#D97706"),
                "BAJO": ("#DCFCE7", "#16A34A"),
            }
            bg_badge, fg_badge = colores.get(nivel, ("#E2E8F0", "#475569"))
            self.badge_riesgo.bgcolor = bg_badge
            self.badge_riesgo.content = ft.Text(
                f"RIESGO {nivel} ({resultado['probabilidad_riesgo']:.0%})",
                size=12,
                weight=ft.FontWeight.BOLD,
                color=fg_badge,
            )
            self.texto_resultado.value = json.dumps(resultado, indent=2, ensure_ascii=False)

        except Exception as ex:
            print(f"[ERROR PREDICT DEMO]: {ex}")
            self.texto_resultado.value = f"Error en parámetros de entrada: {ex}"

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
                                        "Predict Demo · Laboratorio de Inferencia",
                                        size=22,
                                        weight=ft.FontWeight.BOLD,
                                        color="#0F172A",
                                    ),
                                    ft.Text(
                                        "Introduce variables clínicas o aleatoriza un escenario para testear el modelo (.pkl).",
                                        size=13,
                                        color="#64748B",
                                    ),
                                ],
                            ),
                            self.badge_riesgo,
                        ],
                    ),
                    ft.Divider(height=1, color="#E2E8F0"),
                    ft.Text("1. Variables fisiológicas y ambientales", weight=ft.FontWeight.BOLD, color="#1E293B"),
                    ft.Row(
                        wrap=True,
                        spacing=12,
                        run_spacing=12,
                        controls=[
                            self.dd_estacion,
                            self.tf_horas_sueno,
                            self.tf_indice_sueno,
                            self.tf_estres,
                            self.tf_pasos,
                            self.tf_var_pasos,
                            self.tf_temp,
                            self.tf_var_temp,
                        ],
                    ),
                    ft.Text("2. Sintomatología reportada hoy", weight=ft.FontWeight.BOLD, color="#1E293B"),
                    ft.Row(
                        wrap=True,
                        spacing=20,
                        controls=[
                            self.sw_boira,
                            self.sw_vision,
                            self.sw_parestesias,
                            self.sw_debilidad,
                            self.sw_persisten_24h,
                        ],
                    ),
                    ft.Row(
                        spacing=12,
                        controls=[
                            ft.Button(
                                "Aleatorizar Escenario",
                                icon=ft.Icons.CASINO_ROUNDED,
                                bgcolor="#F1F5F9",
                                color="#0F172A",
                                on_click=self._aleatorizar_datos,
                            ),
                            ft.Button(
                                "Ejecutar Predicción (Print + JSON)",
                                icon=ft.Icons.PLAY_ARROW_ROUNDED,
                                bgcolor="#6366F1",
                                color="white",
                                on_click=self._ejecutar_prediccion,
                            ),
                        ],
                    ),
                    ft.Container(
                        bgcolor="#F8FAFC",
                        border=ft.Border.all(1, "#E2E8F0"),
                        border_radius=12,
                        padding=16,
                        content=self.texto_resultado,
                    ),
                ],
            ),
        )