
# Especificación Técnica y Arquitectura del Sistema (`2Morrow`)

## 1. Topología e Infraestructura (Intra y Extra Repositorio)

El sistema opera bajo una arquitectura desacoplada cliente-servidor orientada a eventos clínicos, dividida en tres capas externas y una capa de aplicación contenida en este repositorio:

- **Capa de Presentación y Servidor Web (Render):** Aplicación web reactiva construida en **Python 3.14 / Flet** (`ft.AppView.WEB_BROWSER`). Se ejecuta como un proceso persistente sobre WebSockets escuchando en `0.0.0.0:$PORT`. El despliegue es continuo (CI/CD) desde la rama `main` de GitHub.
- **Capa de Persistencia, Auth y Seguridad (Supabase):**
  - **Authentication:** Gestión de identidades mediante JWT (`auth.users`).
  - **PostgreSQL + PostgREST:** Almacenamiento relacional y documental (`jsonb`) expuesto vía API REST.
  - **Row-Level Security (RLS):** La seguridad reside en el motor de base de datos, no en el frontend. Toda consulta desde Python hereda el contexto de sesión (`auth.uid()`) del cliente autenticado.
- **Configuración y Secretos:** Inyección estricta mediante variables de entorno (`SUPABASE_URL`, `SUPABASE_KEY`, `PORT`). Prohibido hardcodear credenciales o incluir archivos `.env` en el control de versiones.

---

## 2. Estructura del Repositorio

```text
.
├── app/                          # Núcleo ejecutable de la aplicación Flet
│   ├── app.py                    # Entrypoint, enrutador de sesiones y gestor de ciclo de vida de página
│   ├── data_base.py              # Capa de abstracción y cliente singleton/encapsulado de Supabase
│   ├── login_page.py             # Flujo de Auth (Login/Signup) y aprovisionamiento inicial en BD
│   ├── doctor_page/              # Módulo aislado del rol Doctor
│   │   ├── general_manager.py    # Contenedor de navegación persistente (6 vistas)
│   │   └── dashboard.py          # Vista principal de gestión y monitorización de pacientes
│   └── patient_page/             # Módulo aislado del rol Paciente
│       ├── general_manager.py    # Contenedor de navegación persistente (6 vistas)
│       └── dashboard.py          # Vista principal de telemetría e historial propio
├── database_scripts/
│   └── create_table.sql          # DDL idempotente, permisos GRANT y políticas RLS
├── prediction_models/            # Módulo reservado para modelos analíticos / ML desacoplados
├── resources/                    # Documentación auxiliar y referencias externas
├── ARCHITECTURE.md               # Documento maestro de arquitectura (INMUTABLE)
├── CHANGES_ARCHITECTURE.md       # Log técnico de cambios y desviaciones arquitectónicas
├── requirements.txt              # Dependencias fijadas para producción
└── README.md

```

---

## 3. Modelo de Datos y Contratos de Base de Datos

El esquema sigue una normalización estricta en identidades y un modelo híbrido relacional-documental para telemetría clínica (`database_scripts/create_table.sql`):

| Tabla | Clave Primaria | Esquema y Restricciones | Política RLS / Contrato de Acceso |
| --- | --- | --- | --- |
| **`Users`** | `"UUID"` (`uuid` FK `auth.users`) | `name` (text), `email` (text UNIQUE), `role` (`'Doctor' | 'Paciente' | 'Familiar'`) | **Fuente única de verdad** para datos personales. Lectura/escritura propia; lectura cruzada habilitada solo entre médico y paciente. |
| **`Doctor`** | `"UUID"` (`uuid` FK `Users`) | Sin atributos redundantes. | Gestión propia. Existencia valida privilegios de rol médico en políticas cruzadas. |
| **`Patient`** | `"UUID"` (`uuid` FK `Users`) | Sin atributos redundantes. | Gestión propia; lectura habilitada para usuarios registrados en `Doctor`. |
| **`Doc-Patient`** | `("UUID_DOC", "UUID_Patient", starttime)` | `starttime` (timestamptz), `endtime` (timestamptz NULL) | Relación N:M temporal. Una asignación se considera **activa** estrictamente cuando `endtime IS NULL`. Solo el Doctor crea o cierra vínculos. |
| **`LogPatient`** | `("UUID", datetime)` | `event_type` (text), `data` (**`jsonb`**) | El Paciente solo inserta y lee sus filas (`UUID = auth.uid()`). El Doctor solo lee filas de pacientes con vínculo activo (`endtime IS NULL`). |

### Contrato del Payload `LogPatient.data` (`jsonb`)

Para evitar migraciones DDL (`ALTER TABLE`) ante nuevos sensores o métricas, toda telemetría variable se serializa en la columna `data`:

```json
{
  "fc": 76,
  "spo2": 98,
  "temp": 36.6
}

```

*Todo consumidor de `LogPatient` debe realizar lecturas defensivas (`.get("clave", "--")`) sobre el diccionario `data`, asumiendo que registros de distintos `event_type` pueden contener esquemas heterogéneos.*

---

## 4. Contratos de Interfaz entre Módulos (Python)

Para mantener el desacoplamiento entre enrutamiento, navegación y vistas, cada componente debe respetar las siguientes firmas:

1. **Punto de Entrada (`app.py`):**
* Controla exclusivamente `page.controls`, `page.padding` y el enrutamiento por `perfil["role"]`.
* Provee el callback `on_logout: Callable[[], None]` hacia los gestores inferiores para limpiar estado y retornar a `LoginPage`.


2. **Gestores de Navegación (`GeneralManagerDoctor` / `GeneralManagerPatient`):**
* Firma del constructor: `__init__(self, page: ft.Page, db: DatabaseManager, perfil: dict, on_logout=None, vistas_extra: dict = None)`.
* Exponen un único método público de renderizado: `build(self) -> ft.Container`.
* **Contrato de inyección de sub-vistas:** Cualquier vista inyectada en `vistas_extra` (correspondiente a las pestañas *Dashboard, Mañana, Registrar, Patrons, Els meus, Despeses*) debe implementar un método `build() -> ft.Control` (o `run() -> ft.Control`) y recibir `(page, db, perfil)`.


3. **Capa de Acceso a Datos (`DatabaseManager`):**
* Ninguna vista debe instanciar clientes de Supabase por su cuenta; debe reutilizar la instancia `db: DatabaseManager` inyectada tras la autenticación para preservar el token de sesión JWT activo.



---

## 5. Estándares de Desarrollo y Clean Code (Obligatorios)

Cualquier contribución o generación de código sobre este repositorio debe cumplir las siguientes directrices:

1. **Modularidad Extrema (Single Responsibility Principle):**
* Prohibido mezclar lógica de negocio, llamadas a Supabase y construcción de componentes UI complejos en un mismo método.
* Cada nueva pestaña de `GeneralManager*` (ej. *Patrons*, *Despeses*, *Registrar*) o modelo en `prediction_models/` debe residir en su propio archivo independiente dentro del paquete correspondiente (`doctor_page/` o `patient_page/`).


2. **Justificación Explícita en Cabecera de Archivo:**
* Todo archivo `.py` nuevo o modificado debe iniciar con un *docstring* de módulo estructurado que declare:
* **Propósito:** Responsabilidad única del archivo dentro del sistema.
* **Dependencias / Tablas:** Qué módulos importa y qué tablas de Supabase lee o muta.
* **Contrato de Entrada/Salida:** Qué parámetros recibe su clase principal y qué estructura retorna.




3. **Contratos Tipados y Defensivos:**
* Uso obligatorio de *Type Hints* en firmas de clases, métodos y callbacks (`page: ft.Page`, `db: DatabaseManager`, `perfil: dict`, `-> ft.Container`).
* Toda operación de red o consulta a `DatabaseManager` debe estar envuelta en bloques `try / except` con manejo explícito de errores en la UI sin romper el hilo principal de Flet.


4. **Aislamiento de Modelos Predictivos (`prediction_models/`):**
* Los algoritmos de análisis o predicción deben ser funciones o clases puras que reciban estructuras de datos estándar de Python (`list[dict]` extraídas de `LogPatient`) y devuelvan resultados serializables, sin importar `flet` ni `supabase` directamente.



---

## 6. Gobernanza, Evolución del Esquema y Control de Cambios (Obligatorio)

Para garantizar la estabilidad del sistema durante el desarrollo iterativo, cualquier agente de desarrollo o colaborador deberá regirse por las siguientes reglas estrictas de gobernanza:

1. **Inmutabilidad de `ARCHITECTURE.md`:**
* Este archivo (`ARCHITECTURE.md`) constituye la **especificación maestra** del sistema y **NUNCA debe ser modificado, sobrescrito ni eliminado** directamente.
* Si una nueva funcionalidad, módulo o integración requiere alterar o ampliar la arquitectura, los contratos de interfaz o las reglas aquí descritas, se deberá crear (o actualizar si ya existe) el archivo **`CHANGES_ARCHITECTURE.md`** en la raíz del repositorio y registrar allí la modificación.


2. **Formato del Log en `CHANGES_ARCHITECTURE.md`:**
* Cada entrada añadida a `CHANGES_ARCHITECTURE.md` debe documentarse de forma cronológica como un registro técnico estructurado que incluya:
* **Fecha y Módulo afectado.**
* **Justificación técnica:** Por qué la especificación original en `ARCHITECTURE.md` requiere extensión o cambio.
* **Detalle del cambio:** Nuevos contratos, firmas de métodos, rutas o flujos introducidos y su impacto en el resto del sistema.


3. **Evolución Controlada del Esquema de Base de Datos (`database_scripts/create_table.sql`):**
* Se permite modificar el esquema relacional (añadir nuevas tablas, columnas o relaciones) únicamente cuando una funcionalidad no pueda resolverse mediante el campo flexible `LogPatient.data` (`jsonb`).
* **Sincronización obligatoria de DDL:** Todo cambio aplicado en Supabase debe reflejarse de forma idempotente en `database_scripts/create_table.sql` (y documentarse en `CHANGES_ARCHITECTURE.md`).
* **Integridad de Seguridad (RLS):** Queda estrictamente prohibido desactivar `ROW LEVEL SECURITY` o dejar tablas sin políticas explícitas. Toda nueva tabla o columna añadida debe incluir:
* Sus correspondientes permisos `GRANT` para `authenticated`.
* `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`.
* Políticas `CREATE POLICY` granulares vinculadas a `auth.uid()` y al modelo de roles (`Doctor`, `Paciente`, `Familiar`), garantizando que ningún usuario pueda acceder o mutar registros fuera de su ámbito autorizado.


