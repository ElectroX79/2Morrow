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

---

## 2026-12-13 · Revisión de `ARCHITECTURE.md` alineada con el MVP Kairos

**Módulo:** `ARCHITECTURE.md` (documento maestro) y este log.

**Justificación técnica:** el documento maestro describía el esqueleto inicial (`dashboard.py`, "6 vistas" por rol, payload de ejemplo `fc/spo2/temp` y un único modelo de brotes), mientras que el código desplegado ya contiene el MVP completo: tres roles, ocho tablas, nueve `event_type`, capa de servicios, modo demo y dos modelos ML. Mantener la especificación desactualizada contradecía la propia regla §6 (el documento debe reflejar el sistema). El propietario del repositorio autorizó la actualización.

**Detalle del cambio:**
- **§1 Topología:** se añade la capa analítica offline, la distinción entre modo real y modo demo, y el uso restringido de `SUPABASE_SERVICE_KEY` solo en importaciones offline.
- **§2 Estructura:** se sustituye el árbol de ejemplo por el árbol real (`patient_page/`, `familiar_page/`, `doctor_page/`, `database_scripts/`, `datasets_void/`, `models_artifacts/`, `prediction_models/`).
- **§3 Modelo de datos:** se incorporan `Family-Patient`, `Ficha` y `Mensaje` con sus claves y políticas RLS; se sustituye el payload `fc/spo2/temp` por el contrato real de `LogPatient.data` (tabla de `event_type`).
- **§4 Contratos:** se actualizan las firmas de los tres `GeneralManager*`, `ShellKairos`, `DatabaseManager` y la capa `kairos_data`; se añade `kairos_service`/`predict_service` como servicios puros.
- **§6 Gobernanza:** la regla de inmutabilidad absoluta se sustituye por un **modelo de revisiones versionadas**: todo cambio en `ARCHITECTURE.md` debe registrarse aquí y en el historial del §10. Se mantienen las exigencias de DDL idempotente, `GRANT`, RLS y políticas por rol.
- **§7-§9 (nuevas):** se documentan los roles y pantallas, los flujos de datos (registro → aviso/previsión → familia; informe de visita) y la arquitectura de los dos modelos (`modelo_cansancio_manana.pkl` con `HistGradientBoostingRegressor` y `modelo_fatiga_em.pkl` con `RandomForestClassifier`). Se fija `scikit-learn==1.9.1` como versión de paridad.
- **§10:** se añade el historial de revisiones del documento.

**Impacto:** no hay cambios de código ni de base de datos; solo documentación. El comportamiento del sistema no se altera.

---

## 2026-12-13 · Inversión del vínculo paciente–unidad (el paciente añade al médico)

**Módulo:** `app/kairos_data.py`, `app/patient_page/perfil.py`, `app/doctor_page/semaforo.py`, `app/demo_backend.py`, `README.md` y `ARCHITECTURE.md`.

**Justificación técnica:** el alta de pacientes la hacía la unidad desde el Semáforo (`vincular_paciente`), de modo que el médico buscaba al paciente por correo y tenía la iniciativa del vínculo. El producto debe ser el paciente quien decida a qué unidad comparte sus datos.

**Detalle del cambio:**
- `kairos_data.vincular_medico(db, uuid_pat, email)` sustituye a `vincular_paciente`: busca `Users` con rol `Doctor` e inserta `Doc-Patient` con el paciente autenticado.
- `patient_page/perfil.py`: nueva tarjeta «Mi unidad de EM» con campo de correo y botón «Añadir a mi unidad».
- `doctor_page/semaforo.py`: se elimina el alta por correo; se muestra el correo del profesional para que los pacientes lo añadan. Se mantiene la baja (`endtime`).
- `demo_backend.py`: se añade un segundo profesional (`marc.soler@demo.kairos`) sin pacientes para probar el alta desde el perfil.
- **Sin cambios de tablas ni de columnas.** Los vínculos existentes siguen siendo válidos y el modo demo funciona igual.

**Pendiente en Supabase (no aplicado):** para que funcione contra la base real hay que añadir dos políticas RLS (no son cambios de tabla):
- `Doc-Patient`: permitir `INSERT` cuando `auth.uid() = UUID_Patient` (y retirar la que exige `UUID_DOC`).
- `Users`: permitir al paciente leer perfiles con `role = 'Doctor'` para poder buscarlos por correo antes de vincularse.
Sin estas políticas, el modo demo funciona pero el modo real no encontrará al profesional ni podrá insertar el vínculo.

---

## 2026-12-13 · Gastos: libro e historial de facturas para el paciente

**Módulo:** `app/patient_page/gastos.py`, `app/demo_backend.py`, `prediction_models/EVENTS.md` y `ARCHITECTURE.md`.

**Justificación técnica:** la pestaña Gastos solo mostraba el total de los últimos 30 días y los últimos 5 movimientos, sin historial completo ni filtros. El paciente quedaba "ciego" sobre sus facturas y no podía revisar ni rastrear lo que había apuntado. Los datos ya caben en `LogPatient.data` (`jsonb`), así que no hace falta tocar el esquema.

**Detalle del cambio:**
- Vista reescrita como libro: total del periodo, cifras de este mes / últimos 30 días / total registrado, reparto por categoría y desglose con factura / sin justificante.
- Filtros por periodo (este mes, últimos 90 días, todo) y por categoría.
- Historial completo agrupado por mes con subtotal por mes; se muestran como máximo 200 movimientos para no cargar la UI.
- Formulario ampliado: `concepto` (opcional), `fecha` editable (permite registrar facturas de días anteriores) y `factura` (bool). Se guardan dentro de `LogPatient.data` sin DDL.
- Datos de demo enriquecidos con concepto y factura.

**Impacto:** sin cambios de tablas ni de RLS. `kpis.visit_kpis` sigue leyendo `fecha`, `categoria` e `importe_eur` e ignora las claves nuevas; los informes del médico no se alteran.
