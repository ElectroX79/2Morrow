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


