
# Especificación Técnica y Arquitectura del Sistema (`2Morrow` / Kairos)

> **Revisión 2026-12-13.** Este documento se ha actualizado para reflejar la implementación real del MVP Kairos
> (paciente, familiar y unidad de EM). La revisión y su justificación quedan registradas en
> [`CHANGES_ARCHITECTURE.md`](./CHANGES_ARCHITECTURE.md) y en el historial del §10.

## 1. Topología e Infraestructura (Intra y Extra Repositorio)

El sistema opera bajo una arquitectura desacoplada cliente-servidor orientada a eventos clínicos, dividida en tres capas externas y una capa de aplicación contenida en este repositorio:

- **Capa de Presentación y Servidor Web (Render):** Aplicación web reactiva construida en **Python 3.14 / Flet** (`ft.AppView.WEB_BROWSER`). Se ejecuta como un proceso persistente sobre WebSockets escuchando en `0.0.0.0:$PORT` (8550 por defecto) y sirve los assets estáticos desde `app/assets/` (`assets_dir="assets"`). El despliegue es continuo (CI/CD) desde la rama `main` de GitHub.
- **Capa de Persistencia, Auth y Seguridad (Supabase):**
  - **Authentication:** Gestión de identidades mediante JWT (`auth.users`).
  - **PostgreSQL + PostgREST:** Almacenamiento relacional y documental (`jsonb`) expuesto vía API REST.
  - **Row-Level Security (RLS):** La seguridad reside en el motor de base de datos, no en el frontend. Toda consulta desde Python hereda el contexto de sesión (`auth.uid()`) del cliente autenticado.
- **Capa Analítica Offline:** Entrenamiento e inferencia con `scikit-learn`, `pandas` y `joblib`. Los artefactos `.pkl` se versionan en `models_artifacts/` y se cargan en memoria desde la app.
- **Configuración y Secretos:** Inyección estricta mediante variables de entorno (`SUPABASE_URL`, `SUPABASE_ANON_KEY`, `PORT`). `SUPABASE_SERVICE_KEY` se usa **solo** en scripts offline de importación (`database_scripts/import_dataset.py`). Prohibido hardcodear credenciales o incluir archivos `.env` en el control de versiones (`.env` está en `.gitignore`).
- **Modos de ejecución:** (a) **real**, contra Supabase con el JWT del usuario; (b) **demo sin cuenta**, con `DemoDatabase` en memoria que imita la API de Supabase y no escribe nada en red.

---

## 2. Estructura del Repositorio

```text
.
├── app/                              # Núcleo ejecutable de la aplicación Flet
│   ├── app.py                        # Entrypoint, enrutado por rol y ciclo de vida de página
│   ├── data_base.py                  # DatabaseManager: cliente Supabase encapsulado
│   ├── login_page.py                 # Auth (login/signup) + botones de modo demo
│   ├── demo_backend.py               # DemoDatabase: Supabase en memoria para demos
│   ├── shell_kairos.py               # Cabecera + pestañas inferiores comunes a los 3 roles
│   ├── theme_kairos.py               # Colores, tipografía y componentes UI reutilizables
│   ├── kairos_data.py                # Única capa de acceso a tablas (LogPatient, Users, vínculos...)
│   ├── kairos_service.py             # Predicción "mañana", KPIs, resumen y preguntas
│   ├── kairos_flujos.py              # Flujos datos+modelo: previsión, guardar día, publicar familia
│   ├── weather_service.py            # Open-Meteo por provincia (Barcelona, Girona, Lleida, Tarragona)
│   ├── predict_service.py            # Inferencia del modelo de brotes a 7 días (pestaña Predict Demo)
│   ├── assets/informes/              # PDFs generados (ignorados por git, servidos en /informes/...)
│   ├── patient_page/
│   │   ├── general_manager.py        # Navegación del rol Paciente (5 pestañas + Perfil)
│   │   ├── onboarding.py             # Alta/edición del perfil del paciente
│   │   ├── manana.py                 # Previsión de mañana en palabras
│   │   ├── registrar.py              # Check-in diario + regla de 24 h + cuestionario mensual
│   │   ├── patrones.py               # Patrones propios y calendario de colores
│   │   ├── los_mios.py               # Notas, mensajes, familiares y permisos
│   │   ├── gastos.py                 # Libro de gastos/facturas, impacto funcional y dependencia
│   │   └── perfil.py                 # Perfil, ficha (solo lectura), unidad y datos de ejemplo
│   ├── familiar_page/
│   │   ├── general_manager.py        # Navegación del rol Familiar (2 pestañas)
│   │   └── hoy.py                    # Previsión compartida, avisos, notas y mensajes
│   └── doctor_page/
│       ├── general_manager.py        # Navegación del rol Doctor (3 pestañas + Predict Demo)
│       ├── semaforo.py               # Semáforo de pacientes, altas/bajas y cifras del panel
│       ├── ficha.py                  # Ficha clínica editable por la unidad
│       ├── visita.py                 # Informe de visita, resumen, preguntas y PDF
│       ├── graficas_visita.py        # Gráficas PNG (matplotlib, backend Agg)
│       ├── informe_pdf.py            # Ficha de 1 página en PDF (PdfPages)
│       ├── kairos_pacientes.py       # Agrega datos de cada paciente para semáforo/informe
│       └── predict_page_demo.py      # Laboratorio del modelo de brotes a 7 días
├── database_scripts/
│   ├── create_table.sql              # DDL idempotente desde cero + GRANT + políticas RLS
│   ├── migracion_kairos.sql          # Migración NO destructiva (Family-Patient, Ficha, Mensaje)
│   ├── add_fatigue.py                # Añade cansancio/cansancio_manana al dataset del equipo
│   └── import_dataset.py             # Sube dataset_kairos.csv a LogPatient (offline)
├── datasets_void/
│   ├── dataset_sintetico_brotes_em.csv   # Cohorte del equipo (120 pacientes x 90 días)
│   └── dataset_kairos.csv                # Dataset anterior + columnas de cansancio
├── models_artifacts/
│   ├── modelo_cansancio_manana.pkl       # HistGradientBoosting + umbral + metadatos (Kairos)
│   └── modelo_fatiga_em.pkl              # RandomForest de brotes a 7 días (equipo)
├── prediction_models/                    # Módulos puros (sin flet ni supabase)
│   ├── fatigue_model.py                  # Modelo de cansancio de mañana + explicabilidad
│   ├── kpis.py                           # KPIs e informe de visita del médico
│   ├── train_fatigue.py                  # Entrenamiento offline -> .pkl
│   ├── ment_phys_fatigue.py              # Pipeline del modelo de brotes a 7 días
│   └── EVENTS.md                         # Contrato de los datos guardados en LogPatient
├── resources/                            # Documentación auxiliar y enlaces
├── ARCHITECTURE.md                       # Documento maestro de arquitectura (versionado)
├── CHANGES_ARCHITECTURE.md               # Log técnico de cambios y desviaciones
├── requirements.txt                      # Dependencias fijadas
└── README.md
```

---

## 3. Modelo de Datos y Contratos de Base de Datos

El esquema sigue una normalización estricta en identidades y un modelo híbrido relacional-documental para telemetría clínica (`database_scripts/create_table.sql` + `database_scripts/migracion_kairos.sql`):

| Tabla | Clave Primaria | Esquema y Restricciones | Política RLS / Contrato de Acceso |
| --- | --- | --- | --- |
| **`Users`** | `"UUID"` (`uuid` FK `auth.users`) | `name` (text), `email` (text UNIQUE), `role` (`'Doctor' \| 'Paciente' \| 'Familiar'`) | **Fuente única de verdad** para datos personales. Lectura/escritura propia; lectura cruzada entre médico y paciente, y entre paciente/familiar según vínculo. |
| **`Doctor`** | `"UUID"` (`uuid` FK `Users`) | Sin atributos redundantes. | Gestión propia. Su existencia valida privilegios de rol médico en políticas cruzadas. |
| **`Patient`** | `"UUID"` (`uuid` FK `Users`) | Sin atributos redundantes. | Gestión propia; lectura habilitada para usuarios registrados en `Doctor`. |
| **`Doc-Patient`** | `("UUID_DOC", "UUID_Patient", starttime)` | `starttime` (timestamptz), `endtime` (timestamptz NULL) | Relación N:M temporal. Una asignación está **activa** estrictamente cuando `endtime IS NULL`. El **paciente** crea el vínculo añadiendo el correo del profesional desde su Perfil; el Doctor puede cerrarlo. |
| **`LogPatient`** | `("UUID", datetime)` | `event_type` (text), `data` (**`jsonb`**) | El Paciente solo inserta y lee sus filas (`UUID = auth.uid()`). El Doctor solo lee filas de pacientes con vínculo activo. El Familiar solo lee lo compartido (ver abajo). |
| **`Family-Patient`** | `("UUID_FAM", "UUID_Patient", starttime)` | `relacion` (text), `comparte_prevision` (bool), `comparte_notas` (bool), `endtime` (timestamptz NULL) | El paciente gestiona sus vínculos; el familiar solo ve los suyos. Vínculo activo cuando `endtime IS NULL`. |
| **`Ficha`** | `"UUID_Patient"` (`uuid` FK `Patient`) | `data` (**`jsonb`**), `updated_by` (FK `Doctor`), `updated_at` | La edita el médico con vínculo activo en `Doc-Patient`; el paciente solo lee la suya. |
| **`Mensaje`** | `id` (`bigint` identity) | `de`, `para` (FK `Users`), `texto` (text, `≤ 500`), `creado` (timestamptz), `leido` (bool) | Cada uno lee los suyos; solo se escribe entre vínculos activos médico-paciente o familiar-paciente. |

### 3.1 Contrato del Payload `LogPatient.data` (`jsonb`)

Para evitar migraciones DDL ante nuevos sensores o métricas, toda telemetría variable se serializa en `data`. Cada evento incluye `fecha` (`AAAA-MM-DD`) y se guarda con microsegundos, ya que la PK es `("UUID", datetime)`:

| `event_type` | Quién lo escribe | `data` |
| --- | --- | --- |
| `registro_diario` | Paciente (Registrar) | `horas_sueno`, `indice_sueno`, `nivel_estres` (0-3), `pasos_diarios`, `variacion_pasos_pct`, `temperatura_c`, `variacion_temperatura_c`, `estacion`, los 8 síntomas 0/1 (`vision_borrosa`, `dolor_ocular`, `diplopia`, `parestesias`, `debilidad_motora`, `mareo_inestabilidad`, `problemas_vejiga`, `boira_mental`), `sintomas_persisten_24h`, `cansancio` (0-10), `urgencia` [] |
| `perfil` | Paciente (alta y edición) | `provincia`, `sexo`, `anio_nacimiento`, `actividades` [], `hora_aviso`, `telefono`, `permisos` {`meteo`, `unidad`, `familia`} |
| `prevision` | App al guardar el día | `riesgo` (`bajo`/`medio`/`alto`), `titulo`, `aviso_24h`, `ayuda` [] |
| `aviso` | App al guardar el día | `tipo` (`sintomas_24h`/`urgencia`), `sintomas` [] |
| `nota` | Paciente (Los míos) | `texto` (≤ 500), `compartir` (bool), `tema` |
| `cuestionario` | Paciente (mensual) | `mfis5` (0-20), `eq5d_vas` (0-100) |
| `gasto` | Paciente (Gastos) | `categoria`, `importe_eur`, `concepto` (opcional), `factura` (bool, opcional) |
| `impacto` | Paciente (Gastos) | `trabajo_perdido` 0/1, `planes_cancelados` 0/1 |
| `dependencia` | Paciente (Gastos) | `fase` 0-4 |

*Todo consumidor de `LogPatient` debe realizar lecturas defensivas (`.get("clave", "--")`) sobre el diccionario `data`, asumiendo que registros de distintos `event_type` pueden contener esquemas heterogéneos.* El detalle completo vive en `prediction_models/EVENTS.md`.

`Ficha.data` contiene `tipo_em`, `anio_dx`, `tratamiento`, `edss`, `comorbilidades` [], `escalas` [{`fecha`, `barthel`, `hads_d`}], `episodios` [{`fecha`, `estado`}], `notas`. Las etiquetas de entrenamiento (`cansancio_manana`, `dia_malo_manana`, `brote_proximos_7d/14d`, `dias_hasta_brote`) **no** se guardan: se calculan al entrenar.

---

## 4. Contratos de Interfaz entre Módulos (Python)

Para mantener el desacoplamiento entre enrutamiento, navegación y vistas, cada componente respeta las siguientes firmas:

1. **Punto de Entrada (`app/app.py`):**
   * Controla exclusivamente `page.controls`, `page.padding` y el enrutamiento por `perfil["role"]` (`Paciente`, `Doctor`, `Familiar`).
   * Provee el callback `on_logout: Callable[[], None]` hacia los gestores inferiores para limpiar estado y volver a `LoginPage`.

2. **Gestores de Navegación (`GeneralManagerPatient` / `GeneralManagerDoctor` / `GeneralManagerFamiliar`):**
   * Firma del constructor: `__init__(self, page: ft.Page, db: DatabaseManager, perfil: dict, on_logout=None, vistas_extra: dict = None)`.
   * Exponen un único método público de renderizado: `build() -> ft.Control`.
   * **Contrato de inyección de sub-vistas:** cualquier vista inyectada en `vistas_extra` (por `titulo`) debe implementar `build() -> ft.Control` y recibir el gestor como `app`.

3. **Marco de navegación (`ShellKairos`):**
   * Firma: `ShellKairos(page, nombre, subtitulo, secciones, on_logout, extra_header=None)`.
   * `secciones = [{"titulo", "icono", "icono_out", "vista"}]`; `vista.build() -> ft.Control`.
   * Métodos: `build() -> ft.Container`, `ir_a(titulo: str)`, `refrescar_actual()`.

4. **Capa de Acceso a Datos (`DatabaseManager`):**
   * Ninguna vista instancia clientes de Supabase por su cuenta; reutiliza la instancia `db` inyectada tras la autenticación para preservar el JWT activo.
   * API: `connect_database()`, `signup()`, `login()`, `relogin_tokenized()`, `get_refresh_token()`, `logged()`, `get_select_database()`, `insert_rows_database()`, `delete_row_by_id()`, `update_row_by_id()` y acceso controlado a `db._client` desde `kairos_data.py`.

5. **Capa de datos de Kairos (`app/kairos_data.py`):**
   * Única capa que habla con las tablas. Ante error de red/RLS devuelve `[]`, `None` o `False` y lo imprime; nunca rompe la UI.
   * Contrato: `leer_eventos`, `ultimo_evento`, `guardar_evento`, `leer_registros`, `perfil_paciente`, `pacientes_del_medico`, `vincular_medico`, `desvincular_paciente`, `familiares_del_paciente`, `vincular_familiar`, `actualizar_familiar`, `pacientes_del_familiar`, `leer_ficha`, `guardar_ficha`, `mensajes`, `enviar_mensaje`, `nombres`, `cargar_ejemplo`, `hace`.

6. **Servicios puros (`app/kairos_service.py`, `app/predict_service.py`, `prediction_models/`):**
   * No importan `flet` ni `supabase`. Reciben `list[dict]` estándar y devuelven diccionarios serializables.
   * `kairos_service` puede importar `pandas`/`joblib`; `prediction_models` es la capa algorítmica sin estado de aplicación.

---

## 5. Estándares de Desarrollo y Clean Code (Obligatorios)

Cualquier contribución o generación de código sobre este repositorio debe cumplir las siguientes directrices:

1. **Modularidad Extrema (Single Responsibility Principle):**
   * Prohibido mezclar lógica de negocio, llamadas a Supabase y construcción de componentes UI complejos en un mismo método.
   * Cada nueva pestaña de `GeneralManager*` debe residir en su propio archivo independiente dentro del paquete correspondiente (`patient_page/`, `familiar_page/` o `doctor_page/`), y cada modelo en `prediction_models/`.

2. **Justificación Explícita en Cabecera de Archivo:**
   * Todo archivo `.py` nuevo o modificado debe iniciar con un *docstring* de módulo estructurado que declare:
     * **Propósito:** responsabilidad única del archivo dentro del sistema.
     * **Dependencias / Tablas:** qué módulos importa y qué tablas de Supabase lee o muta.
     * **Contrato de Entrada/Salida:** qué parámetros recibe su clase/función principal y qué estructura retorna.

3. **Contratos Tipados y Defensivos:**
   * Uso obligatorio de *Type Hints* en firmas de clases, métodos y callbacks (`page: ft.Page`, `db: DatabaseManager`, `perfil: dict`, `-> ft.Control`).
   * Toda operación de red o consulta a `DatabaseManager` debe estar envuelta en bloques `try / except` con manejo explícito de errores en la UI sin romper el hilo principal de Flet.

4. **Aislamiento de Modelos Predictivos (`prediction_models/`):**
   * Los algoritmos de análisis o predicción deben ser funciones o clases puras que reciban estructuras de datos estándar de Python (`list[dict]` extraídas de `LogPatient`) y devuelvan resultados serializables, sin importar `flet` ni `supabase` directamente.

5. **Comentarios y Nombres:**
   * El código y los identificadores siguen el dominio del producto (español/catalán en UI, inglés técnico cuando aporta claridad). Los textos visibles al paciente evitan tecnicismos y cifras innecesarias.

---

## 6. Gobernanza, Evolución del Esquema y Control de Cambios (Obligatorio)

Para garantizar la estabilidad del sistema durante el desarrollo iterativo, cualquier agente de desarrollo o colaborador deberá regirse por las siguientes reglas:

1. **Documento maestro versionado:**
   * `ARCHITECTURE.md` es la **especificación maestra** del sistema y debe reflejar siempre el código desplegado.
   * Toda modificación de este documento se considera una **revisión** y exige: (a) actualizar el contenido, (b) añadir una entrada en `CHANGES_ARCHITECTURE.md`, y (c) anotarla en el historial del §10.
   * No se admite un cambio de arquitectura, contrato de interfaz o esquema sin su entrada correspondiente en el log.

2. **Formato del log en `CHANGES_ARCHITECTURE.md`:**
   * Cada entrada se documenta cronológicamente como un registro técnico estructurado que incluya:
     * **Fecha y módulo afectado.**
     * **Justificación técnica:** por qué la especificación requiere extensión o cambio.
     * **Detalle del cambio:** nuevos contratos, firmas, rutas o flujos introducidos y su impacto en el resto del sistema.

3. **Evolución controlada del esquema de base de datos (`database_scripts/create_table.sql`):**
   * Se permite modificar el esquema relacional únicamente cuando una funcionalidad no pueda resolverse mediante el campo flexible `LogPatient.data` (`jsonb`).
   * **Sincronización obligatoria de DDL:** todo cambio aplicado en Supabase debe reflejarse de forma idempotente en `database_scripts/create_table.sql` (y, si aplica, en `migracion_kairos.sql`) y documentarse en `CHANGES_ARCHITECTURE.md`.
   * **Integridad de seguridad (RLS):** queda estrictamente prohibido desactivar `ROW LEVEL SECURITY` o dejar tablas sin políticas explícitas. Toda nueva tabla o columna debe incluir:
     * Sus correspondientes permisos `GRANT` para `authenticated`.
     * `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`.
     * Políticas `CREATE POLICY` granulares vinculadas a `auth.uid()` y al modelo de roles (`Doctor`, `Paciente`, `Familiar`), garantizando que ningún usuario acceda o mute registros fuera de su ámbito autorizado.

4. **Migraciones no destructivas:**
   * Los scripts aplicables sobre una base existente (`migracion_kairos.sql`) deben ser **idempotentes** (`IF NOT EXISTS`, `DROP POLICY IF EXISTS`) y no borrar usuarios ni datos.

---

## 7. Roles y Experiencia de Usuario

La app se enruta por `Users.role` tras el login y comparte el marco visual `ShellKairos`:

- **Paciente** (`patient_page/`): primera vez, `OnboardingPatient` (provincia, sexo, año de nacimiento, actividades, hora de aviso, permisos). Después, 5 pestañas: **Mañana**, **Registrar**, **Patrones**, **Los míos**, **Gastos**, más **Perfil** desde la cabecera. Lenguaje en palabras, sin cifras clínicas.
- **Familiar** (`familiar_page/`): pestañas **Mañana** y **Mensajes**. Ve solo la previsión/avisos y las notas que el paciente comparte; **nunca** síntomas, registros diarios ni gastos (lo impone la RLS).
- **Unidad de EM / Doctor** (`doctor_page/`): pestañas **Semáforo**, **Ficha**, **Informe de visita** y **Predict Demo**. El semáforo resume riesgo y adherencia; la ficha la edita la unidad; el informe calcula KPIs, gráficas, resumen automático, preguntas y PDF de una página.
- **Modo demo** (`login_page.py` + `demo_backend.py`): botones «Probar sin cuenta» para Paciente, Familiar y Unidad de EM. Usa `DemoDatabase` con 8 pacientes del dataset y no toca Supabase.

---

## 8. Capa de Servicios y Flujos de Datos

- **Registro diario:** `RegistrarPatient` recoge cansancio, sueño, estrés y síntomas → `kairos_flujos.guardar_dia()` calcula la regla de síntomas > 24 h, guarda `registro_diario`, emite `aviso` si procede y publica `prevision` para la familia.
- **Previsión de mañana:** `kairos_flujos.prevision_de()` lee los registros, pide la temperatura de mañana a Open-Meteo (`weather_service.py`, caché de 30 min) y llama a `kairos_service.prediccion_manana()`.
- **Familia:** lee únicamente `prevision`, `aviso` y `nota` compartida (RLS). Los mensajes van por la tabla `Mensaje`.
- **Vínculo paciente–unidad:** el paciente añade a su profesional por correo desde `Perfil › Mi unidad de EM` (`kairos_data.vincular_medico`); la unidad lo ve en su semáforo sin tener que buscarlo.
- **Unidad:** `doctor_page/kairos_pacientes.py` agrega registros, gastos, impacto, cuestionarios, avisos y ficha; `visita.py` construye el informe con `kpis.visit_kpis()` y `graficas_visita.py`/`informe_pdf.py` generan los PNG/PDF.
- **Privacidad por diseño:** el rol Familiar no recibe filas de `registro_diario` ni `gasto`; la separación se hace en PostgreSQL, no en Python.

---

## 9. Arquitectura de Predicción Clínica y Modelos ML

El sistema integra **dos modelos independientes** con propósitos distintos:

| Modelo | Módulo | Algoritmo | Horizonte | Uso en la app |
| --- | --- | --- | --- | --- |
| **Cansancio de mañana** | `prediction_models/fatigue_model.py` | `HistGradientBoostingRegressor` | 1 día | Pestaña Mañana (paciente y familiar), Patrones e informe de visita |
| **Brote/pseudobrote** | `prediction_models/ment_phys_fatigue.py` + `app/predict_service.py` | `RandomForestClassifier` | 7 días | Pestaña Predict Demo (laboratorio) |

Kairos **no diagnostica brotes**: los detecta con la regla clínica de síntomas > 24 h y la unidad los confirma (Calabrese 2019: solo EM ya diagnosticada).

### 9.1 Modelo de cansancio de mañana (`fatigue_model.py`)

- **Objetivo:** predecir el cansancio de mañana (0-10) con el registro de hoy y la previsión del tiempo de mañana.
- **Features:** `cansancio`, `cansancio_3d` (media móvil de 3 días), `horas_sueno`, `indice_sueno`, `nivel_estres`, `variacion_pasos_pct`, `n_sintomas`, `sintomas_persisten_24h`, `temperatura_manana`, `subida_temp_manana`.
- **Validación:** `GroupShuffleSplit` agrupado por `paciente_id` (pacientes no vistos). Umbral de aviso calibrado para detectar ≥ 80 % de días malos (`cansancio ≥ 7`).
- **Explicabilidad:** para cada feature se recalcula la predicción con el valor mediano y se mide el impacto; se devuelven los 3 motivos principales.
- **Referencia de calidad (dataset del equipo):** MAE ≈ 0,7 puntos (baseline copiar hoy ≈ 0,8), detección ≈ 80 % de días malos (precisión ≈ 0,7), AUC ≈ 0,94.
- **Degradación controlada:** `kairos_service._bundle()` intenta cargar el `.pkl`; si falta o es incompatible, reentrena en memoria con `dataset_kairos.csv`.

### 9.2 Contrato del artefacto `models_artifacts/modelo_cansancio_manana.pkl`

Serializado con `joblib.dump()`, es el diccionario que devuelve `fatigue_model.train()`:

| Clave | Tipo | Descripción |
| --- | --- | --- |
| `model` | `HistGradientBoostingRegressor` | Estimador entrenado. |
| `features` | `list[str]` | Columnas esperadas, en orden. |
| `threshold` | `float` | Umbral de cansancio para el aviso (calibrado a recall ≥ 0,8). |
| `metrics` | `dict` | MAE, baseline, recall, precision y AUC de validación. |
| `medians` | `dict[str, float]` | Medianas para el cálculo de motivos. |

Se regenera con `python prediction_models/train_fatigue.py`.

### 9.3 Contrato de `kairos_service` (inferencia y presentación)

- `prediccion_manana(rows, temp_manana=None) -> dict` → `{"cansancio", "energia", "riesgo", "titulo", "frase", "motivos": [{"texto", "sube"}], "consejos", "aviso_24h"}`.
- `historico_avisos(rows) -> list[dict]` → `[{"fecha", "risk"}]` (lo que el modelo habría avisado cada día).
- `informe_visita(rows, period_days=90, **extra) -> dict` → salida de `kpis.visit_kpis`.
- `sintomas_24h(hoy, ayer) -> int` → regla clínica de persistencia.
- `resumen_visita(inf, nombre) -> list[str]` y `responder_pregunta(inf, pregunta) -> str` → resumen y asistente por reglas, sin IA externa.
- `filas_demo()` / `pacientes_demo()` → datos de ejemplo desde `datasets_void/dataset_kairos.csv`.

### 9.4 Modelo de brotes a 7 días (`ment_phys_fatigue.py` + `predict_service.py`)

- **Pipeline offline:** features por paciente con medias móviles de 3 días y desviación respecto a la línea base (`diff_personal`) sobre estrés, sueño, pasos y temperatura, más `total_sintomas_hoy`.
- **Prevención de leakage:** `GroupShuffleSplit` por `paciente_id`; se excluyen variables futuras o identificadores temporales (`dia`, `brote_proximos_14d`, `dias_hasta_brote`).
- **Modelo:** `RandomForestClassifier(class_weight="balanced")` con umbral calibrado sobre la curva Precision-Recall (`0.690`). Referencia out-of-sample: **ROC-AUC 0.971**, **PR-AUC 0.699**, **F1 0.67** (recall 0.76, precision 0.59).
- **Artefacto:** `models_artifacts/modelo_fatiga_em.pkl` = `{"modelo", "umbral_optimo", "columnas_features", "nombres_legibles"}`.
- **Servicio:** `predict_service.predecir_desde_registros(registros) -> dict` acepta un `dict` o `list[dict]`, normaliza filas planas o anidadas bajo `data`, y devuelve `probabilidad_riesgo`, `nivel_riesgo` (`BAJO` < 0.40, `MODERADO` 0.40-0.689, `ALTO` ≥ 0.690), `motivos_principales`, `aviso_clinico_brote_real` y `recomendacion`.
- **Salvaguarda clínica:** si `sintomas_persisten_24h == 1`, se activa `aviso_clinico_brote_real` y se sustituye el consejo de autocuidado por una alerta de contacto médico.
- **Integración UI:** `PredictDemoDoctor` (pestaña `Predict Demo`) permite introducir variables a mano o generar perfiles sintéticos, contextualiza con 2 días basales y muestra el JSON de salida. Su import está protegido en `GeneralManagerDoctor` para que un fallo del modelo no tumbe el resto de la app.

### 9.5 Paridad de entorno

Los `.pkl` se generan y consumen con **`scikit-learn==1.9.1`** (fijado en `requirements.txt`). Cualquier reentrenamiento debe hacerse dentro del entorno virtual del proyecto para evitar incompatibilidades de deserialización.

---

## 10. Historial de Revisiones

| Fecha | Revisión | Cambio |
| --- | --- | --- |
| 2026-12-13 | Actualización al MVP Kairos | Se documentan los 3 roles y sus pantallas, las tablas `Family-Patient`/`Ficha`/`Mensaje`, los `event_type` de `LogPatient`, la capa de servicios (`kairos_data`, `kairos_service`, `kairos_flujos`, `weather_service`, `demo_backend`), el modo demo y los dos modelos ML. Se sustituye la regla de inmutabilidad por un modelo de revisiones versionadas con log obligatorio en `CHANGES_ARCHITECTURE.md`. |
| 2026-12-13 | Inversión del alta paciente–unidad | El paciente crea el vínculo añadiendo al profesional por correo; la unidad ya no da de alta pacientes. Sin cambios de tablas; las políticas RLS quedan pendientes de aplicar en Supabase (ver `CHANGES_ARCHITECTURE.md`). |
| 2026-12-13 | Gastos: libro e historial de facturas | La pestaña Gastos pasa de mostrar solo 5 movimientos a un libro con historial por meses, filtros, totales y desglose con/sin factura. Las claves nuevas (`concepto`, `factura`) viven en `LogPatient.data`; sin cambios de tablas. |
