# 2Morrow

Kairos

> **!!! Reglas de Desarrollo y Arquitectura (Obligatorio):**  
> Si eres un desarrollador (humano o IA), antes de crear, modificar o refactorizar código o esquemas de base de datos, **debes leer y cumplir estrictamente los contratos y estándares definidos en [`ARCHITECTURE.md`](./ARCHITECTURE.md)** (y consultar [`CHANGES_ARCHITECTURE.md`](./CHANGES_ARCHITECTURE.md) si existe).
## Getting started
Clonar el repositorio y colocarte:
```bash
# Windows/Linux/macOS
git clone https://github.com/ElectroX79/2Morrow
cd 2Morrow
git pull
```

Tendréis que crear un entorno virtual para poder instalar las dependencias:
```bash
# Windows:
python -m venv .venv

# macOS / Linux: 
python3 -m venv .venv
```


A partir de aqui deberas repetir estos pasos al incio de cada sesion.
Para sincronizar con el repositorio:
```bash
git pull
```
Para activar el entorno virtual:
```bash
#Windows (CMD)	
.venv\Scripts\activate.bat

#Windows (PowerShell)	
.venv\Scripts\Activate.ps1

#Linux / macOS (bash/zsh)
source .venv/bin/activate
```

Instalar las dependencias (y en cada sesion por si se introduce una nueva)
```bash
# Windows/Linux/macOS:
pip install -r requirements.txt
```

Done.

---

## Kairos: cómo arrancar la app

1. **Base de datos (una vez):** en Supabase › SQL Editor, ejecutar `database_scripts/migracion_kairos.sql`.
   Añade las tablas `Family-Patient`, `Ficha` y `Mensaje` con sus políticas RLS. No borra nada y se puede ejecutar varias veces.
   (`create_table.sql` contiene lo mismo al final, para instalaciones desde cero.)
2. **Dependencias:** `pip install -r requirements.txt` (scikit-learn tiene que ser la 1.9.1 por los `.pkl`).
3. **Arrancar:** `python app/app.py` (abre el navegador; puerto con la variable `PORT` si hace falta).
4. **Entrar:**
   - Con cuenta: registrarse como *Persona con EM*, *Familia o entorno* o *Profesional de la unidad de EM*.
   - Sin cuenta: botones **Probar sin cuenta** (Paciente, Familiar, Unidad de EM). Usa datos en memoria con 8 pacientes del dataset; no toca Supabase.
5. **Datos de ejemplo en una cuenta real:** como paciente, *Perfil › Cargar 90 días de ejemplo* sube 90 días de `dataset_kairos.csv` a `LogPatient`.
   Para que la unidad vea a un paciente: el paciente, en *Perfil › Mi unidad de EM*, añade el correo del profesional; aparecerá solo en el semáforo de la unidad. Para la familia: el paciente, en *Los míos › Mi gente*, añade el correo del familiar.
6. **Modelo (opcional):** `python prediction_models/train_fatigue.py` vuelve a entrenar `models_artifacts/modelo_cansancio_manana.pkl`.

Qué hace cada rol:
- **Paciente:** Mañana (previsión en palabras, motivos y plan), Registrar (3 preguntas + síntomas, regla de 24 h, cuestionario mensual), Patrones, Los míos (notas, mensajes, a quién compartes), Gastos (libro de gastos y facturas con historial, filtros y totales).
- **Familiar:** previsión de mañana y cómo ayudar, avisos, notas que el paciente comparte y mensajes. Nunca ve síntomas ni gastos.
- **Unidad de EM:** semáforo de pacientes, ficha clínica editable (tipo de EM, EDSS, comorbilidades, Barthel, HADS-D, episodios), informe de visita con KPIs y gráficas, resumen automático, preguntas sobre los datos y ficha de 1 página en PDF.

