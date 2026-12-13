# Kairos data in `LogPatient`

A single dataset: **`dataset_kairos.csv`** = the team's synthetic dataset (`dataset_sintetico_brotes_em.csv`)
+ 3 columns added by `database_scripts/add_fatigue.py`: `cansancio` (0-10), `cansancio_manana` and `dia_malo_manana` (≥ 7).

In Supabase, each day of each patient is **one row** of `LogPatient`:

| Field | Value |
| --- | --- |
| `UUID` | patient |
| `datetime` | `YYYY-MM-DDT20:00:00+01:00` (the time of the daily record) |
| `event_type` | `registro_diario` |
| `data` | `horas_sueno`, `indice_sueno`, `nivel_estres` (0-3), `pasos_diarios`, `variacion_pasos_pct`, `temperatura_c`, `variacion_temperatura_c`, `estacion`, the 8 symptoms 0/1 (`vision_borrosa`, `dolor_ocular`, `diplopia`, `parestesias`, `debilidad_motora`, `mareo_inestabilidad`, `problemas_vejiga`, `boira_mental`), `sintomas_persisten_24h`, **`cansancio`** (0-10) |

Who fills in what in the real app:
- **Patient** (app or WhatsApp): `cansancio` (4 buttons with words: Little/Some/Quite a lot/A lot → 2/4/6/9), `nivel_estres`, `horas_sueno` if there is no watch, symptoms.
- **Watch/mobile** (Apple Health / Health Connect): `pasos_diarios`, `horas_sueno`, `indice_sueno`.
- **Backend** (Open-Meteo by province): `temperatura_c`, `variacion_temperatura_c`.
- `sintomas_persisten_24h` is computed by the app when saving (`kairos_service.sintomas_24h`): same symptom today and yesterday → the patient sees «call your nurse» and it shows in red in the doctor's traffic light.

The labels (`cansancio_manana`, `brote_proximos_7d/14d`, `dias_hasta_brote`) are **not** stored: they are computed at training time.

## Other events the app stores (MVP)

Each event carries the time with microseconds (the PK is UUID + datetime) and a `fecha` field (YYYY-MM-DD).

| `event_type` | Who writes it | `data` |
| --- | --- | --- |
| `perfil` | Patient (signup and «Change my details») | `provincia`, `sexo` (Femení/Masculí), `anio_nacimiento`, `actividades` [], `hora_aviso`, `telefono`, `permisos` {meteo, unidad, familia} |
| `registro_diario` | Patient (Register) | the above + `urgencia` [] (urgency signs marked) |
| `aviso` | App when saving the day | `tipo` (`sintomas_24h` or `urgencia`), `sintomas` [] |
| `prevision` | App when saving the day | `riesgo` (bajo/medio/alto), `titulo`, `aviso_24h`, `ayuda` [] (tips for the family). It is the only thing the family sees from the record. |
| `nota` | Patient (My people) | `texto` (≤ 500), `compartir` (bool), `tema` (what Kairos learns: «being with your people», «going out for a walk»…) |
| `cuestionario` | Patient (monthly) | `mfis5` (0-20), `eq5d_vas` (0-100) |
| `gasto` | Patient (Expenses) | `categoria`, `importe_eur`, `concepto` (optional), `factura` (bool, optional) |
| `impacto` | Patient (Expenses) | `trabajo_perdido` 0/1, `planes_cancelados` 0/1 |
| `dependencia` | Patient (Expenses) | `fase` 0-4 |

What does **not** go in `LogPatient` (own tables, see `CHANGES_ARCHITECTURE.md`):
- `Ficha.data`: `tipo_em`, `anio_dx`, `tratamiento`, `edss`, `comorbilidades` [], `escalas` [{`fecha`, `barthel`, `hads_d`}], `episodios` [{`fecha`, `estado`: brote/pseudobrote/descartado}], `notas`. It is edited by the unit.
- `Family-Patient`: link with `relacion`, `comparte_prevision`, `comparte_notas`.
- `Mensaje`: `de`, `para`, `texto`.

## Models
- `prediction_models/fatigue_model.py`: input = today's record + tomorrow's temperature; output = tomorrow's fatigue, risk and 3 reasons.
  With the team dataset: mean error ~0.7 points (copying today's: ~0.8), detects ~80 % of bad days (precision ~0.7), AUC ~0.94. Made-up data: useful for testing the pipeline.
- `prediction_models/kpis.py`: KPIs and doctor's visit report.
- Kairos does not predict flares: it **detects** them with the > 24 h symptom rule and the unit confirms them. The team's 7-day flare model (`ment_phys_fatigue.py`) remains in the Predict Demo tab; if it uses `sintomas_persisten_24h` as input, it is worth checking that there is no information leakage.
