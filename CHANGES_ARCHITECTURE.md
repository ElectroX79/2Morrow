# CHANGES_ARCHITECTURE.md

Technical log of changes relative to `ARCHITECTURE.md` (which is not modified). Chronological order.

---

## 2026-12-13 · Catalan UI and English code

**Module:** all of `app/`, `prediction_models/`, `database_scripts/`, `README.md`, `ARCHITECTURE.md`, `prediction_models/EVENTS.md`.

**Technical justification:** unify the product language and the codebase language. Every user-visible text must be in Catalan, while identifiers, comments and docstrings must be in English so the code is consistent and maintainable. The persisted data contract must not change.

**Change detail:**
- **UI:** all labels, buttons, messages, alerts, PDFs, chart titles, axes and report phrases were translated to Catalan. Values written to Supabase keep their original contract (`role`, `event_type`, `data` keys, risk values, provinces, model features).
- **Code:** functions, classes, methods, variables, constants and module names were translated to English.
- **Module renames:** `kairos_flujos.py` → `kairos_flows.py`; `manana.py` → `morning.py`; `registrar.py` → `checkin.py`; `patrones.py` → `patterns.py`; `los_mios.py` → `my_people.py`; `gastos.py` → `expenses.py`; `perfil.py` → `profile.py`; `hoy.py` → `today.py`; `semaforo.py` → `traffic_light.py`; `ficha.py` → `clinical_record.py`; `visita.py` → `visit.py`; `graficas_visita.py` → `visit_charts.py`; `informe_pdf.py` → `report_pdf.py`; `kairos_pacientes.py` → `kairos_patients.py`.
- **Contracts:** `GeneralManager*` → `PatientManager` / `DoctorManager` / `FamilyManager`; `ShellKairos` now uses `name`, `subtitle`, `sections`, `go_to()` and `refresh_current()`, with section keys `title`/`icon`/`icon_out`/`view`; the `kairos_data` and `kairos_service` APIs were renamed to English.
- **Documentation:** `README.md`, `ARCHITECTURE.md`, `CHANGES_ARCHITECTURE.md`, `prediction_models/EVENTS.md` and SQL comments were translated to English. Module names in entries prior to this revision refer to the pre-rename paths.

**Impact:** no table, column, `event_type`, CSV or model-artifact changes. System behavior is unchanged.

---

## 2026-12-13 · Voice check-in in the browser (local Vosk)

**Module:** `app/patient_page/voice_checkin.py` (new), `app/patient_page/checkin.py`, `models/vosk-model-small-ca-0.4`, `requirements.txt`.

**Technical justification:** let the patient complete the daily check-in quickly by speaking, while keeping the audio local to the deployment. The server runs on Render, so the microphone must be captured in the browser; `sounddevice` on the server would record the wrong device.

**Change detail:**
- `voice_checkin.py` registers `flet_audio_recorder` and streams PCM16 audio from the browser to the server.
- Vosk (`vosk==0.3.45`) transcribes with the Catalan model `models/vosk-model-small-ca-0.4` (moved from `audio_predict/`).
- Rule-based extraction fills `cansancio`, `horas_sueno`, `nivel_estres`, `sintomas` and emergency signs.
- The transcript is editable and must be confirmed; the existing `save_day()` flow remains the only writer.
- The card is shown on the first step of **Registre** as an optional third input method (buttons, keyboard or voice).
- No audio is written to disk or stored in Supabase.
- **Local only:** on Render (`RENDER=true`) the card shows a Catalan WIP notice and neither Vosk nor the microphone is loaded, to avoid the memory/scalability cost. Locally it works normally. Override with `VOICE_CHECKIN=1`/`0`.
- `flet-audio-recorder==1.1.4` and `vosk==0.3.45` added to `requirements.txt`.

**Impact:** no schema or data-contract changes. The voice card is optional; the manual check-in works as before if the microphone, model or dependency is unavailable. Memory: a patient session with Vosk peaks around 430 MB RSS (one recording); concurrent recordings add ~30 MB each. Render's 512 MB plans are not safe for this; use the 2 GB Standard plan or move STT to a separate service.

---

## 2026-12-13 · Kai mascot in login and Tomorrow

**Module:** `app/assets/kai/` (new), `app/login_page.py`, `app/patient_page/morning.py`.

**Technical justification:** give the product a recognizable, friendly identity and make the risk state visible at a glance without adding new data.

**Change detail:**
- `kai_front.png` replaces the generic icon on the login card.
- Tomorrow shows `state_green.png`, `state_amber.png` or `state_red.png` next to the prediction, mapped from `riesgo` (`bajo`/`medio`/`alto`).
- The state cards come from `kai_estats_animic.png`; the outer margin is transparent and the inner card is preserved.
- Images are served by Flet from `app/assets/` at `/kai/...`.

**Impact:** no data or schema changes. Adds ~340 KB of static assets.

---

## 2026-12-13 · Prediction uncertainty, professional review and extra charts

**Module:** `app/kairos_service.py`, `app/doctor_page/visit.py`, `app/doctor_page/visit_charts.py`, `app/doctor_page/traffic_light.py`, `app/kairos_data.py`, `prediction_models/kpis.py`.

**Technical justification:** avoid overconfident predictions. The model must present itself as an estimate, explain the reasons and let the professional make the final decision. The unit also needs more visual support during the visit.

**Change detail:**
- `tomorrow_prediction()` adds `modelo`, `dias_base`, `confianza` (`baixa`/`mitjana`/`alta`), `margen` (validation MAE) and `disclaimer`.
- The visit tab shows a review card: suggestion, risk chip, reasons, confidence, margin, disclaimer and **Confirmo / Ajusto / Descarto** plus an optional note.
- Reviews are appended to `Ficha.data.prediction_reviews` through `save_prediction_review()`; no new table or migration. The last review is shown in the traffic light and the PDF summary.
- The traffic light now labels the model output as “Risc estimat” and shows whether the unit has reviewed it.
- New professional charts: sleep, stress, activity, symptom burden and bad days per week, built from the new `charts.series` in `visit_report`.
- The Predict Demo badge now says “Risc estimat” and shows a non-diagnostic disclaimer.

**Impact:** no schema, RLS or data-contract changes. `Ficha.data` remains backward compatible because the new key is optional.

---

## 2026-12-13 · Realistic demo adherence and dynamic expenses

**Module:** `app/demo_backend.py`, `app/patient_page/expenses.py`, `prediction_models/kpis.py`, `app/doctor_page/visit.py`, `app/doctor_page/report_pdf.py`.

**Technical justification:** the demo showed 100 % adherence for every patient and monthly expenses that looked static. The professional also needed the current month's out-of-pocket cost instead of a period average.

**Change detail:**
- Demo check-ins now skip deterministic days per patient (adherence ~83-90 %), and some patients do not record the last one or two days. The red patient keeps the last two days so the traffic light still demonstrates the urgent case.
- Demo expenses now span six months with variable amounts, categories and gaps, so the monthly evolution looks real.
- Expenses tab: dynamic headline by period, current month vs previous month with percentage change, monthly average, average per movement, and a six-month bar evolution.
- Doctor report: `gasto_eur_mes` is now the **latest month**; `gasto_media_mes` is added for the period average.

**Impact:** no schema or data-contract changes. Existing stored values remain compatible.

---

## 2026-12-12 · Kairos MVP (complete app: patient, family member and MS unit)

### 1. Schema: `Family-Patient`, `Ficha` and `Mensaje` tables
**Module:** `database_scripts/migracion_kairos.sql` (new) and `database_scripts/create_table.sql` (same statements appended at the end).

**Technical justification:** three features do not fit in `LogPatient.data`:
- the patient ↔ family member link, with permissions over what is shared (RLS needs it, it cannot live inside a jsonb);
- the clinical record, which is **edited by the unit** and not by the patient (in `LogPatient` only the patient themself inserts);
- messages from family and unit to the patient (the sender is not the owner of the row).

**Change detail:**
| Table | PK | Fields | RLS |
| --- | --- | --- | --- |
| `Family-Patient` | (`UUID_FAM`, `UUID_Patient`, `starttime`) | `relacion`, `comparte_prevision`, `comparte_notas`, `endtime` | The patient manages their links; the family member only sees their own. |
| `Ficha` | `UUID_Patient` | `data jsonb` (tipo_em, anio_dx, tratamiento, edss, comorbilidades, escalas [barthel, hads_d], episodios, notas), `updated_by`, `updated_at` | The doctor with an active link in `Doc-Patient` reads and writes; the patient only reads their own. |
| `Mensaje` | `id` (identity) | `de`, `para`, `texto` (≤ 500), `creado`, `leido` | Each person reads their own; writing is only allowed between active doctor-patient or family member-patient links. |

New policies on existing tables:
- `Users`: the patient sees profiles with role `Familiar` (to add them by email); the family member sees their patients; the patient sees whoever writes to them.
- `LogPatient`: the family member **only** reads `prevision` and `aviso` events (if `comparte_prevision`) and `nota` with `data.compartir = true` (if `comparte_notas`). Never symptoms, expenses or daily records.

All of them with `GRANT ... TO authenticated`, `ENABLE ROW LEVEL SECURITY` and policies bound to `auth.uid()`. The migration is idempotent and does not delete data.

### 2. New `event_type` values in `LogPatient`
**Module:** `app/kairos_flujos.py`, `app/kairos_data.py`, patient screens.
**Technical justification:** the hybrid model allows new events without DDL. Details of each `data` in `prediction_models/EVENTS.md`.
- `perfil` (patient signup), `registro_diario` (already existed), `prevision` (tomorrow's risk published for the family), `aviso` (symptoms > 24 h or urgency),
  `nota`, `cuestionario` (MFIS-5, EQ VAS), `gasto`, `impacto`, `dependencia`.

### 3. `Familiar` role in the app
**Module:** `app/familiar_page/` (new), `app/app.py`, `app/login_page.py`.
**Technical justification:** `Users.role` already accepted `Familiar`, but there was no view. It is routed by role like Doctor and Patient.
**Detail:** `GeneralManagerFamiliar(page, db, perfil, on_logout)` with Morning and Messages tabs.

### 4. Replacement of the example views
**Module:** `app/patient_page/`, `app/doctor_page/`.
**Technical justification:** the example `dashboard.py` files are replaced by the product screens. The `GeneralManager*` keep the `(page, db, perfil, on_logout)` contract.
**Detail:**
- Patient: `onboarding.py`, `manana.py`, `registrar.py`, `patrones.py`, `los_mios.py`, `gastos.py`, `perfil.py`.
- Unit: `semaforo.py`, `ficha.py`, `visita.py` (+ `graficas_visita.py`, `informe_pdf.py`, `kairos_pacientes.py`). `predict_page_demo.py` is kept as a tab.
- Common structure: `app/shell_kairos.py` (header + bottom tabs) and `app/theme_kairos.py` (MS orange, large text).

### 5. App services layer
**Module:** `app/kairos_service.py`, `app/kairos_data.py`, `app/kairos_flujos.py`, `app/weather_service.py`.
**Technical justification:** separate UI logic and keep `prediction_models/` pure (no Flet or Supabase).
**Detail:** all network and DB calls go in `try/except` and use `DatabaseManager`. Weather comes from Open-Meteo by province (Barcelona, Girona, Lleida, Tarragona) with a 30 min cache.

### 6. Demo mode without an account
**Module:** `app/demo_backend.py`, «Try without an account» buttons in `login_page.py`.
**Technical justification:** be able to show the app without network or Supabase.
**Detail:** `DemoDatabase(DatabaseManager)` with an in-memory client that mimics the Supabase API (`select/insert/upsert/update/delete/eq/in_/gte/order/limit`). It is seeded with 8 patients from `dataset_kairos.csv`. It writes nothing to Supabase.

### 7. Generated resources
**Module:** `app/assets/informes/` (served by Flet with `assets_dir`). The PDFs of the 1-page record are generated there and are in `.gitignore`.

### 8. Dependencies
`requirements.txt`: `scikit-learn==1.9.1` pinned (the team's `.pkl` files were saved with that version), `matplotlib`, `pandas`, `joblib`.

---

## 2026-12-13 · Revision of `ARCHITECTURE.md` aligned with the Kairos MVP

**Module:** `ARCHITECTURE.md` (master document) and this log.

**Technical justification:** the master document described the initial skeleton (`dashboard.py`, "6 views" per role, example payload `fc/spo2/temp` and a single flare model), whereas the deployed code already contains the complete MVP: three roles, eight tables, nine `event_type` values, services layer, demo mode and two ML models. Keeping the specification outdated contradicted rule §6 itself (the document must reflect the system). The repository owner authorized the update.

**Change detail:**
- **§1 Topology:** the offline analytics layer is added, the distinction between real mode and demo mode, and the restricted use of `SUPABASE_SERVICE_KEY` only in offline imports.
- **§2 Structure:** the example tree is replaced by the real tree (`patient_page/`, `familiar_page/`, `doctor_page/`, `database_scripts/`, `datasets_void/`, `models_artifacts/`, `prediction_models/`).
- **§3 Data model:** `Family-Patient`, `Ficha` and `Mensaje` are incorporated with their keys and RLS policies; the `fc/spo2/temp` payload is replaced by the real contract of `LogPatient.data` (`event_type` table).
- **§4 Contracts:** the signatures of the three `GeneralManager*`, `ShellKairos`, `DatabaseManager` and the `kairos_data` layer are updated; `kairos_service`/`predict_service` are added as pure services.
- **§6 Governance:** the absolute immutability rule is replaced by a **versioned revision model**: every change in `ARCHITECTURE.md` must be recorded here and in the history in §10. The requirements of idempotent DDL, `GRANT`, RLS and per-role policies are kept.
- **§7-§9 (new):** the roles and screens, the data flows (record → alert/prediction → family; visit report) and the architecture of the two models (`modelo_cansancio_manana.pkl` with `HistGradientBoostingRegressor` and `modelo_fatiga_em.pkl` with `RandomForestClassifier`) are documented. `scikit-learn==1.9.1` is fixed as the parity version.
- **§10:** the document revision history is added.

**Impact:** there are no code or database changes; documentation only. System behavior is not altered.

---

## 2026-12-13 · Reversal of the patient–unit link (the patient adds the doctor)

**Module:** `app/kairos_data.py`, `app/patient_page/perfil.py`, `app/doctor_page/semaforo.py`, `app/demo_backend.py`, `README.md` and `ARCHITECTURE.md`.

**Technical justification:** patient onboarding was done by the unit from the Traffic Light (`vincular_paciente`), so the doctor looked up the patient by email and had the initiative of the link. The product should let the patient decide which unit they share their data with.

**Change detail:**
- `kairos_data.vincular_medico(db, uuid_pat, email)` replaces `vincular_paciente`: it looks up `Users` with role `Doctor` and inserts `Doc-Patient` with the authenticated patient.
- `patient_page/perfil.py`: new «My MS unit» card with an email field and an «Add to my unit» button.
- `doctor_page/semaforo.py`: onboarding by email is removed; the professional's email is shown so that patients can add it. Removal is kept (`endtime`).
- `demo_backend.py`: a second professional (`marc.soler@demo.kairos`) is added without patients to test onboarding from the profile.
- **No table or column changes.** Existing links remain valid and demo mode works the same.

**Pending in Supabase (not applied):** for it to work against the real database, two RLS policies must be added (they are not table changes):
- `Doc-Patient`: allow `INSERT` when `auth.uid() = UUID_Patient` (and remove the one that requires `UUID_DOC`).
- `Users`: allow the patient to read profiles with `role = 'Doctor'` so they can look them up by email before linking.
Without these policies, demo mode works but real mode will not find the professional nor be able to insert the link.

---

## 2026-12-13 · Expenses: log and invoice history for the patient

**Module:** `app/patient_page/gastos.py`, `app/demo_backend.py`, `prediction_models/EVENTS.md` and `ARCHITECTURE.md`.

**Technical justification:** the Expenses tab only showed the total of the last 30 days and the last 5 movements, without a complete history or filters. The patient was left "blind" about their invoices and could not review or track what they had recorded. The data already fits in `LogPatient.data` (`jsonb`), so there is no need to touch the schema.

**Change detail:**
- View rewritten as a log: period total, figures for this month / last 30 days / total recorded, breakdown by category and split with invoice / without receipt.
- Filters by period (this month, last 90 days, all) and by category.
- Complete history grouped by month with a subtotal per month; at most 200 movements are shown so as not to overload the UI.
- Extended form: `concepto` (optional), editable `fecha` (allows recording invoices from previous days) and `factura` (bool). They are stored inside `LogPatient.data` without DDL.
- Demo data enriched with concept and invoice.

**Impact:** no table or RLS changes. `kpis.visit_kpis` still reads `fecha`, `categoria` and `importe_eur` and ignores the new keys; the doctor's reports are not altered.
