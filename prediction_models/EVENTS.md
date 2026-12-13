# Datos de Kairos en `LogPatient`

Un solo dataset: **`dataset_kairos.csv`** = el dataset sintético del equipo (`dataset_sintetico_brotes_em.csv`)
+ 3 columnas que añade `database_scripts/add_fatigue.py`: `cansancio` (0-10), `cansancio_manana` y `dia_malo_manana` (≥ 7).

En Supabase, cada día de cada paciente es **una fila** de `LogPatient`:

| Campo | Valor |
| --- | --- |
| `UUID` | paciente |
| `datetime` | `AAAA-MM-DDT20:00:00+01:00` (la hora del registro diario) |
| `event_type` | `registro_diario` |
| `data` | `horas_sueno`, `indice_sueno`, `nivel_estres` (0-3), `pasos_diarios`, `variacion_pasos_pct`, `temperatura_c`, `variacion_temperatura_c`, `estacion`, los 8 síntomas 0/1 (`vision_borrosa`, `dolor_ocular`, `diplopia`, `parestesias`, `debilidad_motora`, `mareo_inestabilidad`, `problemas_vejiga`, `boira_mental`), `sintomas_persisten_24h`, **`cansancio`** (0-10) |

Quién rellena qué en la app real:
- **Paciente** (app o WhatsApp): `cansancio` (4 botones con palabras: Poco/Algo/Bastante/Muchísimo → 2/4/6/9), `nivel_estres`, `horas_sueno` si no hay reloj, síntomas.
- **Reloj/móvil** (Apple Health / Health Connect): `pasos_diarios`, `horas_sueno`, `indice_sueno`.
- **Backend** (Open-Meteo por provincia): `temperatura_c`, `variacion_temperatura_c`.
- `sintomas_persisten_24h` lo calcula la app al guardar (`kairos_service.sintomas_24h`): mismo síntoma hoy y ayer → el paciente ve «llama a tu enfermera» y sale en rojo en el semáforo del médico.

Las etiquetas (`cansancio_manana`, `brote_proximos_7d/14d`, `dias_hasta_brote`) **no** se guardan: se calculan al entrenar.

## Otros eventos que guarda la app (MVP)

Cada evento lleva la hora con microsegundos (la PK es UUID + datetime) y un campo `fecha` (AAAA-MM-DD).

| `event_type` | Quién lo escribe | `data` |
| --- | --- | --- |
| `perfil` | Paciente (alta y «Cambiar mis datos») | `provincia`, `sexo` (Femenino/Masculino), `anio_nacimiento`, `actividades` [], `hora_aviso`, `telefono`, `permisos` {meteo, unidad, familia} |
| `registro_diario` | Paciente (Registrar) | lo de arriba + `urgencia` [] (señales de urgencia marcadas) |
| `aviso` | App al guardar el día | `tipo` (`sintomas_24h` o `urgencia`), `sintomas` [] |
| `prevision` | App al guardar el día | `riesgo` (bajo/medio/alto), `titulo`, `aviso_24h`, `ayuda` [] (consejos para la familia). Es lo único que ve la familia del registro. |
| `nota` | Paciente (Los míos) | `texto` (≤ 500), `compartir` (bool), `tema` (lo que Kairos aprende: «estar con los tuyos», «salir a caminar»…) |
| `cuestionario` | Paciente (mensual) | `mfis5` (0-20), `eq5d_vas` (0-100) |
| `gasto` | Paciente (Gastos) | `categoria`, `importe_eur`, `concepto` (opcional), `factura` (bool, opcional) |
| `impacto` | Paciente (Gastos) | `trabajo_perdido` 0/1, `planes_cancelados` 0/1 |
| `dependencia` | Paciente (Gastos) | `fase` 0-4 |

Lo que **no** va en `LogPatient` (tablas propias, ver `CHANGES_ARCHITECTURE.md`):
- `Ficha.data`: `tipo_em`, `anio_dx`, `tratamiento`, `edss`, `comorbilidades` [], `escalas` [{`fecha`, `barthel`, `hads_d`}], `episodios` [{`fecha`, `estado`: brote/pseudobrote/descartado}], `notas`. La edita la unidad.
- `Family-Patient`: vínculo con `relacion`, `comparte_prevision`, `comparte_notas`.
- `Mensaje`: `de`, `para`, `texto`.

## Modelos
- `prediction_models/fatigue_model.py`: entrada = registro de hoy + temperatura de mañana; salida = cansancio de mañana, riesgo y 3 motivos.
  Con el dataset del equipo: error medio ~0,7 puntos (copiar el de hoy: ~0,8), detecta ~80 % de los días malos (precisión ~0,7), AUC ~0,94. Datos inventados: sirve para probar el circuito.
- `prediction_models/kpis.py`: KPIs e informe de visita del médico.
- Kairos no predice brotes: los **detecta** con la regla de síntomas > 24 h y la unidad los confirma. El modelo de brotes a 7 días del equipo (`ment_phys_fatigue.py`) sigue en la pestaña Predict Demo; si usa `sintomas_persisten_24h` como entrada, conviene revisar que no haya fuga de información.
