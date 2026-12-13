# Àudio: check-in per veu en català (Vosk, sense API key)

Transcripció en temps real, en local, a la pestanya **Registrar**. Del que dius n'extreu
cansament, son, estrès i símptomes; l'usuari revisa/edita el text i prem **Confirmar**.

## Opció A (recomanada): aplicar el pegat amb git
Des de l'arrel del repo, a `main` actualitzat (ha d'incloure `2cc1252 feat: better money managements`):
```
git checkout -b feat/audio-vosk
git am --3way <ruta>\audio_predict\audio-vosk.patch
```

## Opció B: copiar fitxers a mà
Copia el contingut de `codi\` a l'arrel del repo:
- `codi\app\patient_page\voz.py`       → `app\patient_page\voz.py` (nou)
- `codi\app\patient_page\registrar.py` → `app\patient_page\registrar.py` (només afegeix la targeta de veu)
- `codi\agents\*.py`                   → `agents\` (carpeta nova: Vosk + extracció per regles)
- `codi\models\.gitignore`             → `models\.gitignore`
- `requirements.txt`: afegeix `sounddevice` i `vosk` (o copia `codi\requirements.txt`).

## El model català (91 MB, no va al git)
Copia `model\vosk-model-small-ca-0.4` a `models\vosk-model-small-ca-0.4` dins el repo.
(Si no el copies, es baixa sol el primer cop que prems el micro, o amb
`python -m agents.stt --download`.)

## Instal·lar i provar
```
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app\app.py
```
Paciente → Registrar → «Pulsa y habla» → parla en català
(p. ex. «he dormit cinc hores, estic molt cansada i tinc formigueig») → revisa → Confirmar.
