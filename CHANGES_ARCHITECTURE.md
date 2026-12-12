# CHANGES_ARCHITECTURE.md

Registro técnico de cambios respecto a `ARCHITECTURE.md` (que no se modifica). Orden cronológico.

---

## 2026-12-12 · MVP Kairos (app completa: paciente, familiar y unidad de EM)

### 1. Esquema: tablas `Family-Patient`, `Ficha` y `Mensaje`
**Módulo:** `database_scripts/migracion_kairos.sql` (nuevo) y `database_scripts/create_table.sql` (mismas sentencias añadidas al final).

**Justificación técnica:** tres funciones no caben en `LogPatient.data`:
- el vínculo paciente ↔ familiar, con permisos de qué se comparte (lo necesita RLS, no puede vivir dentro de un jsonb);
- la ficha clínica, que **edita la unidad** y no el paciente (en `LogPatient` solo inserta el propio paciente);
- los mensajes de familia y unidad al paciente (el emisor no es el dueño de la fila).

**Detalle del cambio:**
| Tabla | PK | Campos | RLS |
| --- | --- | --- | --- |
| `Family-Patient` | (`UUID_FAM`, `UUID_Patient`, `starttime`) | `relacion`, `comparte_prevision`, `comparte_notas`, `endtime` | El paciente gestiona sus vínculos; el familiar solo ve los suyos. |
| `Ficha` | `UUID_Patient` | `data jsonb` (tipo_em, anio_dx, tratamiento, edss, comorbilidades, escalas [barthel, hads_d], episodios, notas), `updated_by`, `updated_at` | El médico con vínculo activo en `Doc-Patient` lee y escribe; el paciente solo lee la suya. |
| `Mensaje` | `id` (identity) | `de`, `para`, `texto` (≤ 500), `creado`, `leido` | Cada uno lee los suyos; solo se puede escribir entre vínculos activos médico-paciente o familiar-paciente. |

Políticas nuevas sobre tablas existentes:
- `Users`: el paciente ve perfiles con rol `Familiar` (para añadirlos por correo); el familiar ve a sus pacientes; el paciente ve a quien le escribe.
- `LogPatient`: el familiar **solo** lee eventos `prevision` y `aviso` (si `comparte_prevision`) y `nota` con `data.compartir = true` (si `comparte_notas`). Nunca síntomas, gastos ni registros diarios.

Todas con `GRANT ... TO authenticated`, `ENABLE ROW LEVEL SECURITY` y políticas ligadas a `auth.uid()`. La migración es idempotente y no borra datos.

### 2. Nuevos `event_type` en `LogPatient`
**Módulo:** `app/kairos_flujos.py`, `app/kairos_data.py`, pantallas del paciente.
**Justificación técnica:** el modelo híbrido permite nuevos eventos sin DDL. Detalle de cada `data` en `prediction_models/EVENTS.md`.
- `perfil` (alta del paciente), `registro_diario` (ya existía), `prevision` (riesgo de mañana publicado para familia), `aviso` (síntomas > 24 h o urgencia),
  `nota`, `cuestionario` (MFIS-5, EQ VAS), `gasto`, `impacto`, `dependencia`.

### 3. Rol `Familiar` en la app
**Módulo:** `app/familiar_page/` (nuevo), `app/app.py`, `app/login_page.py`.
**Justificación técnica:** `Users.role` ya admitía `Familiar`, pero no había vista. Se enruta por rol como Doctor y Paciente.
**Detalle:** `GeneralManagerFamiliar(page, db, perfil, on_logout)` con pestañas Mañana y Mensajes.

### 4. Sustitución de las vistas de ejemplo
**Módulo:** `app/patient_page/`, `app/doctor_page/`.
**Justificación técnica:** los `dashboard.py` de ejemplo se sustituyen por las pantallas del producto. Los `GeneralManager*` mantienen el contrato `(page, db, perfil, on_logout)`.
**Detalle:**
- Paciente: `onboarding.py`, `manana.py`, `registrar.py`, `patrones.py`, `los_mios.py`, `gastos.py`, `perfil.py`.
- Unidad: `semaforo.py`, `ficha.py`, `visita.py` (+ `graficas_visita.py`, `informe_pdf.py`, `kairos_pacientes.py`). `predict_page_demo.py` se conserva como pestaña.
- Estructura común: `app/shell_kairos.py` (cabecera + pestañas inferiores) y `app/theme_kairos.py` (naranja EM, texto grande).

### 5. Capa de servicios de la app
**Módulo:** `app/kairos_service.py`, `app/kairos_data.py`, `app/kairos_flujos.py`, `app/weather_service.py`.
**Justificación técnica:** separar lógica de UI y mantener `prediction_models/` puro (sin Flet ni Supabase).
**Detalle:** todas las llamadas de red y BD van en `try/except` y usan `DatabaseManager`. El tiempo viene de Open-Meteo por provincia (Barcelona, Girona, Lleida, Tarragona) con caché de 30 min.

### 6. Modo demo sin cuenta
**Módulo:** `app/demo_backend.py`, botones «Probar sin cuenta» en `login_page.py`.
**Justificación técnica:** poder enseñar la app sin red ni Supabase.
**Detalle:** `DemoDatabase(DatabaseManager)` con un cliente en memoria que imita el API de Supabase (`select/insert/upsert/update/delete/eq/in_/gte/order/limit`). Se siembra con 8 pacientes de `dataset_kairos.csv`. No escribe nada en Supabase.

### 7. Recursos generados
**Módulo:** `app/assets/informes/` (servido por Flet con `assets_dir`). Los PDF de la ficha de 1 página se generan ahí y están en `.gitignore`.

### 8. Dependencias
`requirements.txt`: `scikit-learn==1.9.1` fijado (los `.pkl` del equipo se guardaron con esa versión), `matplotlib`, `pandas`, `joblib`.
