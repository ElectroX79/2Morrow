
# Technical Specification and System Architecture (`2Morrow` / Kairos)

> **Revision 2026-12-13.** This document has been updated to reflect the actual implementation of the Kairos MVP
> (patient, family member and MS unit). The revision and its rationale are recorded in
> [`CHANGES_ARCHITECTURE.md`](./CHANGES_ARCHITECTURE.md) and in the history in §10.

## 1. Topology and Infrastructure (Intra and Extra Repository)

The system operates under a decoupled, client-server, event-oriented architecture for clinical data, split into three external layers and one application layer contained in this repository:

- **Presentation and Web Server Layer (Render):** Reactive web application built in **Python 3.14 / Flet** (`ft.AppView.WEB_BROWSER`). It runs as a persistent process over WebSockets listening on `0.0.0.0:$PORT` (8550 by default) and serves the static assets from `app/assets/` (`assets_dir="assets"`). Deployment is continuous (CI/CD) from the `main` branch on GitHub.
- **Persistence, Auth and Security Layer (Supabase):**
  - **Authentication:** Identity management via JWT (`auth.users`).
  - **PostgreSQL + PostgREST:** Relational and document storage (`jsonb`) exposed via REST API.
  - **Row-Level Security (RLS):** Security resides in the database engine, not in the frontend. Every query from Python inherits the session context (`auth.uid()`) of the authenticated client.
- **Offline Analytics Layer:** Training and inference with `scikit-learn`, `pandas` and `joblib`. The `.pkl` artifacts are versioned in `models_artifacts/` and loaded into memory from the app.
- **Configuration and Secrets:** Strict injection via environment variables (`SUPABASE_URL`, `SUPABASE_ANON_KEY`, `PORT`). `SUPABASE_SERVICE_KEY` is used **only** in offline import scripts (`database_scripts/import_dataset.py`). Hardcoding credentials or including `.env` files in version control is forbidden (`.env` is in `.gitignore`).
- **Execution modes:** (a) **real**, against Supabase with the user's JWT; (b) **demo without an account**, with an in-memory `DemoDatabase` that mimics the Supabase API and writes nothing to the network.

---

## 2. Repository Structure

```text
.
├── app/                              # Executable core of the Flet application
│   ├── app.py                        # Entrypoint, role-based routing and page lifecycle
│   ├── data_base.py                  # DatabaseManager: encapsulated Supabase client
│   ├── login_page.py                 # Auth (login/signup) + demo mode buttons
│   ├── demo_backend.py               # DemoDatabase: in-memory Supabase for demos
│   ├── shell_kairos.py               # Header + bottom tabs shared by the 3 roles
│   ├── theme_kairos.py               # Colors, typography and reusable UI components
│   ├── kairos_data.py                # Single table access layer (LogPatient, Users, links...)
│   ├── kairos_service.py             # "Tomorrow" prediction, KPIs, summary and questions
│   ├── kairos_flows.py              # Data+model flows: prediction, save day, publish to family
│   ├── weather_service.py            # Open-Meteo by province (Barcelona, Girona, Lleida, Tarragona)
│   ├── predict_service.py            # Inference of the 7-day flare model (Predict Demo tab)
│   ├── assets/informes/              # Generated PDFs (ignored by git, served at /informes/...)
│   ├── assets/kai/                   # Kai mascot: login and risk-state cards (served at /kai/...)
│   ├── patient_page/
│   │   ├── general_manager.py        # Patient role navigation (5 tabs + Profile)
│   │   ├── onboarding.py             # Patient profile creation/editing
│   │   ├── morning.py                 # Tomorrow's prediction in words
│   │   ├── checkin.py              # Daily check-in + 24 h rule + monthly questionnaire
│   │   ├── voice_checkin.py        # Browser mic + local Vosk -> check-in fields
│   │   ├── patterns.py               # Own patterns and color calendar
│   │   ├── my_people.py               # Notes, messages, family members and permissions
│   │   ├── expenses.py                 # Expense/invoice log, functional impact and dependency
│   │   └── profile.py                 # Profile, record (read-only), unit and sample data
│   ├── familiar_page/
│   │   ├── general_manager.py        # Family member role navigation (2 tabs)
│   │   └── today.py                    # Shared prediction, alerts, notes and messages
│   └── doctor_page/
│       ├── general_manager.py        # Doctor role navigation (3 tabs + Predict Demo)
│       ├── traffic_light.py               # Patient traffic light, onboarding/removal and panel figures
│       ├── clinical_record.py                  # Clinical record editable by the unit
│       ├── visit.py                 # Visit report, summary, questions and PDF
│       ├── visit_charts.py        # PNG charts (matplotlib, Agg backend)
│       ├── report_pdf.py            # 1-page PDF record (PdfPages)
│       ├── kairos_patients.py       # Aggregates each patient's data for the traffic light/report
│       └── predict_page_demo.py      # 7-day flare model lab
├── database_scripts/
│   ├── create_table.sql              # Idempotent DDL from scratch + GRANT + RLS policies
│   ├── migracion_kairos.sql          # NON-destructive migration (Family-Patient, Ficha, Mensaje)
│   ├── add_fatigue.py                # Adds cansancio/cansancio_manana to the team dataset
│   └── import_dataset.py             # Uploads dataset_kairos.csv to LogPatient (offline)
├── datasets_void/
│   ├── dataset_sintetico_brotes_em.csv   # Team cohort (120 patients x 90 days)
│   └── dataset_kairos.csv                # Previous dataset + fatigue columns
├── models_artifacts/
│   ├── modelo_cansancio_manana.pkl       # HistGradientBoosting + threshold + metadata (Kairos)
│   └── modelo_fatiga_em.pkl              # 7-day flare RandomForest (team)
├── prediction_models/                    # Pure modules (no flet or supabase)
│   ├── fatigue_model.py                  # Tomorrow's fatigue model + explainability
│   ├── kpis.py                           # KPIs and doctor's visit report
│   ├── train_fatigue.py                  # Offline training -> .pkl
│   ├── ment_phys_fatigue.py              # 7-day flare model pipeline
│   └── EVENTS.md                         # Contract for the data stored in LogPatient
├── resources/                            # Auxiliary documentation and links
├── ARCHITECTURE.md                       # Master architecture document (versioned)
├── CHANGES_ARCHITECTURE.md               # Technical log of changes and deviations
├── requirements.txt                      # Pinned dependencies
└── README.md
```

---

## 3. Data Model and Database Contracts

The schema follows strict normalization in identities and a hybrid relational-document model for clinical telemetry (`database_scripts/create_table.sql` + `database_scripts/migracion_kairos.sql`):

| Table | Primary Key | Schema and Constraints | RLS Policy / Access Contract |
| --- | --- | --- | --- |
| 2026-12-13 | Catalan UI and English code | All user-visible texts were translated to Catalan. Identifiers, comments and docstrings were translated to English, and modules/functions were renamed accordingly (e.g. `kairos_flows.py`, `morning.py`, `checkin.py`, `patterns.py`, `my_people.py`, `expenses.py`, `profile.py`, `today.py`, `traffic_light.py`, `clinical_record.py`, `visit.py`, `visit_charts.py`, `report_pdf.py`, `kairos_patients.py`). The persisted data contract was not modified. |
| **`Users`** | `"UUID"` (`uuid` FK `auth.users`) | `name` (text), `email` (text UNIQUE), `role` (`'Doctor' \| 'Paciente' \| 'Familiar'`) | **Single source of truth** for personal data. Own read/write; cross-read between doctor and patient, and between patient/family member according to link. |
| **`Doctor`** | `"UUID"` (`uuid` FK `Users`) | No redundant attributes. | Own management. Its existence validates medical-role privileges in cross policies. |
| **`Patient`** | `"UUID"` (`uuid` FK `Users`) | No redundant attributes. | Own management; read enabled for users registered in `Doctor`. |
| **`Doc-Patient`** | `("UUID_DOC", "UUID_Patient", starttime)` | `starttime` (timestamptz), `endtime` (timestamptz NULL) | Temporal N:M relationship. An assignment is **active** strictly when `endtime IS NULL`. The **patient** creates the link by adding the professional's email from their Profile; the Doctor can close it. |
| **`LogPatient`** | `("UUID", datetime)` | `event_type` (text), `data` (**`jsonb`**) | The Patient only inserts and reads their own rows (`UUID = auth.uid()`). The Doctor only reads rows of patients with an active link. The Family member only reads what is shared (see below). |
| **`Family-Patient`** | `("UUID_FAM", "UUID_Patient", starttime)` | `relacion` (text), `comparte_prevision` (bool), `comparte_notas` (bool), `endtime` (timestamptz NULL) | The patient manages their links; the family member only sees their own. Active link when `endtime IS NULL`. |
| **`Ficha`** | `"UUID_Patient"` (`uuid` FK `Patient`) | `data` (**`jsonb`**), `updated_by` (FK `Doctor`), `updated_at` | Edited by the doctor with an active link in `Doc-Patient`; the patient only reads their own. |
| **`Mensaje`** | `id` (`bigint` identity) | `de`, `para` (FK `Users`), `texto` (text, `≤ 500`), `creado` (timestamptz), `leido` (bool) | Each person reads their own; writing is only allowed between active doctor-patient or family member-patient links. |

### 3.1 `LogPatient.data` Payload Contract (`jsonb`)

To avoid DDL migrations when new sensors or metrics are added, all variable telemetry is serialized in `data`. Every event includes `fecha` (`YYYY-MM-DD`) and is stored with microseconds, since the PK is `("UUID", datetime)`:

| `event_type` | Who writes it | `data` |
| --- | --- | --- |
| `registro_diario` | Patient (Register) | `horas_sueno`, `indice_sueno`, `nivel_estres` (0-3), `pasos_diarios`, `variacion_pasos_pct`, `temperatura_c`, `variacion_temperatura_c`, `estacion`, the 8 symptoms 0/1 (`vision_borrosa`, `dolor_ocular`, `diplopia`, `parestesias`, `debilidad_motora`, `mareo_inestabilidad`, `problemas_vejiga`, `boira_mental`), `sintomas_persisten_24h`, `cansancio` (0-10), `urgencia` [] |
| `perfil` | Patient (signup and editing) | `provincia`, `sexo`, `anio_nacimiento`, `actividades` [], `hora_aviso`, `telefono`, `permisos` {`meteo`, `unidad`, `familia`} |
| `prevision` | App when saving the day | `riesgo` (`bajo`/`medio`/`alto`), `titulo`, `aviso_24h`, `ayuda` [] |
| `aviso` | App when saving the day | `tipo` (`sintomas_24h`/`urgencia`), `sintomas` [] |
| `nota` | Patient (My people) | `texto` (≤ 500), `compartir` (bool), `tema` |
| `cuestionario` | Patient (monthly) | `mfis5` (0-20), `eq5d_vas` (0-100) |
| `gasto` | Patient (Expenses) | `categoria`, `importe_eur`, `concepto` (optional), `factura` (bool, optional) |
| `impacto` | Patient (Expenses) | `trabajo_perdido` 0/1, `planes_cancelados` 0/1 |
| `dependencia` | Patient (Expenses) | `fase` 0-4 |

*Every consumer of `LogPatient` must perform defensive reads (`.get("key", "--")`) on the `data` dictionary, assuming that records of different `event_type` may contain heterogeneous schemas.* The full detail lives in `prediction_models/EVENTS.md`.

`Ficha.data` contains `tipo_em`, `anio_dx`, `tratamiento`, `edss`, `comorbilidades` [], `escalas` [{`fecha`, `barthel`, `hads_d`}], `episodios` [{`fecha`, `estado`}], `notas`. The training labels (`cansancio_manana`, `dia_malo_manana`, `brote_proximos_7d/14d`, `dias_hasta_brote`) are **not** stored: they are computed at training time.

---

## 4. Module Interface Contracts (Python)

To keep routing, navigation and views decoupled, each component honors the following signatures:

1. **Entry Point (`app/app.py`):**
   * Controls exclusively `page.controls`, `page.padding` and routing by `profile["role"]` (`Paciente`, `Doctor`, `Familiar`).
   * Provides the `on_logout: Callable[[], None]` callback to the lower managers to clear state and return to `LoginPage`.

2. **Navigation Managers (`PatientManager` / `DoctorManager` / `FamilyManager`):**
   * Constructor signature: `__init__(self, page: ft.Page, db: DatabaseManager, profile: dict, on_logout=None, extra_views: dict = None)`.
   * They expose a single public rendering method: `build() -> ft.Control`.
   * **Sub-view injection contract:** any view injected into `extra_views` (by `title`) must implement `build() -> ft.Control` and receive the manager as `app`.

3. **Navigation Frame (`ShellKairos`):**
   * Signature: `ShellKairos(page, name, subtitle, sections, on_logout, extra_header=None)`.
   * `sections = [{"title", "icon", "icon_out", "view"}]`; `vista.build() -> ft.Control`.
   * Methods: `build() -> ft.Container`, `go_to(title: str)`, `refresh_current()`.

4. **Data Access Layer (`DatabaseManager`):**
   * No view instantiates Supabase clients on its own; it reuses the injected `db` instance after authentication to preserve the active JWT.
   * API: `connect_database()`, `signup()`, `login()`, `relogin_tokenized()`, `get_refresh_token()`, `logged()`, `get_select_database()`, `insert_rows_database()`, `delete_row_by_id()`, `update_row_by_id()` and controlled access to `db._client` from `kairos_data.py`.

5. **Kairos data layer (`app/kairos_data.py`):**
   * Single layer that talks to the tables. On network/RLS error it returns `[]`, `None` or `False` and prints it; it never breaks the UI.
   * Contract: `read_events`, `last_event`, `save_event`, `read_records`, `patient_profile`, `doctor_patients`, `link_doctor`, `unlink_patient`, `patient_family`, `link_family_member`, `update_family_member`, `family_patients`, `read_clinical_record`, `save_clinical_record`, `messages`, `send_message`, `names`, `load_sample`, `time_ago`.

6. **Pure services (`app/kairos_service.py`, `app/predict_service.py`, `prediction_models/`):**
   * They do not import `flet` or `supabase`. They receive standard `list[dict]` and return serializable dictionaries.
   * `kairos_service` may import `pandas`/`joblib`; `prediction_models` is the algorithmic layer without application state.

---

## 5. Development Standards and Clean Code (Mandatory)

Any contribution or code generation on this repository must comply with the following guidelines:

1. **Extreme Modularity (Single Responsibility Principle):**
   * Mixing business logic, Supabase calls and construction of complex UI components in the same method is forbidden.
   * Each new tab of `PatientManager` / `DoctorManager` / `FamilyManager` must live in its own independent file inside the corresponding package (`patient_page/`, `familiar_page/` or `doctor_page/`), and each model in `prediction_models/`.

2. **Module Header:**
   * Every new or modified `.py` file starts with a **one-line module docstring** stating its single responsibility.
   * Comments and docstrings are written in **English**; every user-visible string is written in **Catalan**.

3. **Typed and Defensive Contracts:**
   * Mandatory use of *Type Hints* in class, method and callback signatures (`page: ft.Page`, `db: DatabaseManager`, `profile: dict`, `-> ft.Control`).
   * Every network operation or query to `DatabaseManager` must be wrapped in `try / except` blocks with explicit error handling in the UI without breaking the Flet main thread.

4. **Isolation of Predictive Models (`prediction_models/`):**
   * Analysis or prediction algorithms must be pure functions or classes that receive standard Python data structures (`list[dict]` extracted from `LogPatient`) and return serializable results, without importing `flet` or `supabase` directly.

5. **Comments and Names:**
   * Identifiers, comments and docstrings are written in **English**; all user-visible texts are written in **Catalan**.
   * Persisted data keeps its own contract in the original language: table/column names, `event_type`, `data`/CSV keys,
     role values (`Paciente`, `Doctor`, `Familiar`), risk values (`bajo`, `medio`, `alto`) and model features are **not translated**.
   * Patient-facing texts avoid technicalities and unnecessary figures.

---

## 6. Governance, Schema Evolution and Change Control (Mandatory)

To guarantee the stability of the system during iterative development, any development agent or collaborator must abide by the following rules:

1. **Versioned master document:**
   * `ARCHITECTURE.md` is the **master specification** of the system and must always reflect the deployed code.
   * Any modification of this document is considered a **revision** and requires: (a) updating the content, (b) adding an entry in `CHANGES_ARCHITECTURE.md`, and (c) noting it in the history in §10.
   * No architecture, interface contract or schema change is accepted without its corresponding log entry.

2. **Log format in `CHANGES_ARCHITECTURE.md`:**
   * Each entry is documented chronologically as a structured technical record that includes:
     * **Date and affected module.**
     * **Technical justification:** why the specification requires an extension or change.
     * **Change detail:** new contracts, signatures, routes or flows introduced and their impact on the rest of the system.

3. **Controlled evolution of the database schema (`database_scripts/create_table.sql`):**
   * Modifying the relational schema is allowed only when a feature cannot be resolved through the flexible `LogPatient.data` field (`jsonb`).
   * **Mandatory DDL synchronization:** every change applied in Supabase must be reflected idempotently in `database_scripts/create_table.sql` (and, if applicable, in `migracion_kairos.sql`) and documented in `CHANGES_ARCHITECTURE.md`.
   * **Security integrity (RLS):** it is strictly forbidden to disable `ROW LEVEL SECURITY` or leave tables without explicit policies. Every new table or column must include:
     * Its corresponding `GRANT` permissions for `authenticated`.
     * `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`.
     * Granular `CREATE POLICY` policies bound to `auth.uid()` and to the role model (`Doctor`, `Paciente`, `Familiar`), ensuring that no user accesses or mutates records outside their authorized scope.

4. **Non-destructive migrations:**
   * Scripts applicable to an existing database (`migracion_kairos.sql`) must be **idempotent** (`IF NOT EXISTS`, `DROP POLICY IF EXISTS`) and must not delete users or data.

---

## 7. Roles and User Experience

The app routes by `Users.role` after login and shares the `ShellKairos` visual frame:

- **Patient** (`patient_page/`): first time, `OnboardingPatient` (province, sex, birth year, activities, alert time, permissions). Afterwards, 5 tabs: **Demà**, **Registre**, **Patrons**, **Els meus**, **Despeses**, plus **Perfil** from the header. Language in words, no clinical figures. The check-in can also be filled by voice and reviewed before saving.
- **Family member** (`familiar_page/`): **Demà** and **Missatges** tabs. Sees only the prediction/alerts and the notes the patient shares; **never** symptoms, daily records or expenses (enforced by RLS).
- **MS Unit / Doctor** (`doctor_page/`): **Semàfor**, **Fitxa**, **Informe de visita** and **Predict Demo** tabs. The traffic light summarizes risk and adherence; the record is edited by the unit; the report computes KPIs, charts, automatic summary, questions and a one-page PDF.
- **Demo mode** (`login_page.py` + `demo_backend.py`): «Try without an account» buttons for Patient, Family member and MS Unit. Uses `DemoDatabase` with 8 patients from the dataset and does not touch Supabase.

---

## 8. Services Layer and Data Flows

- **Daily record:** `CheckInPatient` collects fatigue, sleep, stress and symptoms → `kairos_flows.save_day()` computes the > 24 h symptom rule, saves `registro_diario`, emits `aviso` if applicable and publishes `prevision` for the family.
- **Voice check-in:** the browser streams PCM16 audio to the server, Vosk transcribes it locally (Catalan model), rule-based extraction fills fatigue, sleep, stress and symptoms, and the patient reviews and confirms before the normal `save_day` flow. Audio is never stored.
- **Tomorrow's prediction:** `kairos_flows.prediction_for()` reads the records, requests tomorrow's temperature from Open-Meteo (`weather_service.py`, 30 min cache) and calls `kairos_service.tomorrow_prediction()`.
- **Family:** reads only `prevision`, `aviso` and shared `nota` (RLS). Messages go through the `Mensaje` table.
- **Patient–unit link:** the patient adds their professional by email from `Perfil › La meva unitat d'EM` (`kairos_data.link_doctor`); the unit sees it in its traffic light without having to search for it.
- **Unit:** `doctor_page/kairos_patients.py` aggregates records, expenses, impact, questionnaires, alerts and record; `visit.py` builds the report with `kpis.visit_kpis()` and `visit_charts.py`/`report_pdf.py` generate the PNG/PDF.
- **Privacy by design:** the Family member role does not receive rows from `registro_diario` or `gasto`; the separation happens in PostgreSQL, not in Python.

---

## 9. Clinical Prediction Architecture and ML Models

The system integrates **two independent models** with different purposes:

| Model | Module | Algorithm | Horizon | Use in the app |
| --- | --- | --- | --- | --- |
| **Tomorrow's fatigue** | `prediction_models/fatigue_model.py` | `HistGradientBoostingRegressor` | 1 day | Morning tab (patient and family member), Patterns and visit report |
| **Flare/pseudo-flare** | `prediction_models/ment_phys_fatigue.py` + `app/predict_service.py` | `RandomForestClassifier` | 7 days | Predict Demo tab (lab) |

Kairos **does not diagnose flares**: it detects them with the clinical rule of symptoms > 24 h and the unit confirms them (Calabrese 2019: only already-diagnosed MS).

### 9.1 Tomorrow's fatigue model (`fatigue_model.py`)

- **Objective:** predict tomorrow's fatigue (0-10) with today's record and tomorrow's weather forecast.
- **Features:** `cansancio`, `cansancio_3d` (3-day moving average), `horas_sueno`, `indice_sueno`, `nivel_estres`, `variacion_pasos_pct`, `n_sintomas`, `sintomas_persisten_24h`, `temperatura_manana`, `subida_temp_manana`.
- **Validation:** `GroupShuffleSplit` grouped by `paciente_id` (unseen patients). Warning threshold calibrated to detect ≥ 80 % of bad days (`cansancio ≥ 7`).
- **Explainability:** for each feature the prediction is recomputed with the median value and the impact is measured; the top 3 reasons are returned.
- **Quality reference (team dataset):** MAE ≈ 0.7 points (baseline copying today ≈ 0.8), detection ≈ 80 % of bad days (precision ≈ 0.7), AUC ≈ 0.94.
- **Controlled degradation:** `kairos_service._bundle()` tries to load the `.pkl`; if it is missing or incompatible, it retrains in memory with `dataset_kairos.csv`.

### 9.2 Artifact Contract `models_artifacts/modelo_cansancio_manana.pkl`

Serialized with `joblib.dump()`, it is the dictionary returned by `fatigue_model.train()`:

| Key | Type | Description |
| --- | --- | --- |
| `model` | `HistGradientBoostingRegressor` | Trained estimator. |
| `features` | `list[str]` | Expected columns, in order. |
| `threshold` | `float` | Fatigue threshold for the alert (calibrated to recall ≥ 0.8). |
| `metrics` | `dict` | MAE, baseline, recall, precision and validation AUC. |
| `medians` | `dict[str, float]` | Medians for the reason calculation. |

It is regenerated with `python prediction_models/train_fatigue.py`.

### 9.3 `kairos_service` Contract (inference and presentation)

- `tomorrow_prediction(rows, tomorrow_temp=None) -> dict` → `{"cansancio", "energia", "riesgo", "titulo", "frase", "motivos": [{"texto", "sube"}], "consejos", "aviso_24h", "modelo", "dias_base", "confianza", "margen", "disclaimer"}`. `confianza` is `baixa`/`mitjana`/`alta`; `margen` is the validation MAE used as an orientation margin, not a statistical interval.
- `alert_history(rows) -> list[dict]` → `[{"fecha", "risk"}]` (what the model would have warned each day).
- `visit_report(rows, period_days=90, **extra) -> dict` → output of `kpis.visit_kpis`.
- `symptoms_24h(today, yesterday) -> int` → clinical persistence rule.
- `visit_summary(report, name) -> list[str]` and `answer_question(report, question) -> str` → summary and rule-based assistant, without external AI.
- `demo_rows()` / `demo_patients()` → sample data from `datasets_void/dataset_kairos.csv`.
- **Professional review:** the visit tab shows the model suggestion, confidence, margin and reasons. The unit can confirm, adjust or discard it with a note. Reviews are appended to `Ficha.data.prediction_reviews` (jsonb, no migration) and appear in the visit report and PDF. The model proposes; the unit decides.
- **Extra charts:** sleep, stress, activity, symptom burden and bad days per week, built from `charts.series` in `visit_report`. They are support material for the visit, not a diagnosis.

### 9.4 7-day flare model (`ment_phys_fatigue.py` + `predict_service.py`)

- **Offline pipeline:** features per patient with 3-day moving averages and deviation from the baseline (`diff_personal`) on stress, sleep, steps and temperature, plus `total_sintomas_hoy`.
- **Leakage prevention:** `GroupShuffleSplit` by `paciente_id`; future variables or temporal identifiers (`dia`, `brote_proximos_14d`, `dias_hasta_brote`) are excluded.
- **Model:** `RandomForestClassifier(class_weight="balanced")` with a threshold calibrated on the Precision-Recall curve (`0.690`). Out-of-sample reference: **ROC-AUC 0.971**, **PR-AUC 0.699**, **F1 0.67** (recall 0.76, precision 0.59).
- **Artifact:** `models_artifacts/modelo_fatiga_em.pkl` = `{"modelo", "umbral_optimo", "columnas_features", "nombres_legibles"}`.
- **Service:** `predict_service.predict_from_records(records) -> dict` accepts a `dict` or `list[dict]`, normalizes flat rows or rows nested under `data`, and returns `probabilidad_riesgo`, `nivel_riesgo` (`BAJO` < 0.40, `MODERADO` 0.40-0.689, `ALTO` ≥ 0.690), `motivos_principales`, `aviso_clinico_brote_real` and `recomendacion`.
- **Clinical safeguard:** if `sintomas_persisten_24h == 1`, `aviso_clinico_brote_real` is activated and the self-care advice is replaced by a medical contact alert.
- **UI integration:** `PredictDemoDoctor` (`Predict Demo` tab) allows entering variables by hand or generating synthetic profiles, contextualizes with 2 baseline days and shows the output JSON. Its import is protected in `DoctorManager` so that a model failure does not bring down the rest of the app.

### 9.5 Environment parity

The `.pkl` files are generated and consumed with **`scikit-learn==1.9.1`** (pinned in `requirements.txt`). Any retraining must be done inside the project's virtual environment to avoid deserialization incompatibilities.

---

## 10. Revision History

| Date | Revision | Change |
| --- | --- | --- |
| 2026-12-13 | Update to the Kairos MVP | The 3 roles and their screens are documented, along with the `Family-Patient`/`Ficha`/`Mensaje` tables, the `event_type` values of `LogPatient`, the services layer (`kairos_data`, `kairos_service`, `kairos_flows`, `weather_service`, `demo_backend`), demo mode and the two ML models. The immutability rule is replaced by a versioned revision model with a mandatory log in `CHANGES_ARCHITECTURE.md`. |
| 2026-12-13 | Reversal of the patient–unit onboarding | The patient creates the link by adding the professional by email; the unit no longer onboards patients. No table changes; the RLS policies are pending application in Supabase (see `CHANGES_ARCHITECTURE.md`). |
| 2026-12-13 | Expenses: invoice log and history | The Expenses tab goes from showing only 5 movements to a log with history by month, filters, totals and a with/without invoice breakdown. The new keys (`concepto`, `factura`) live in `LogPatient.data`; no table changes. |
