# 2Morrow

Kairos

> **!!! Development and Architecture Rules (Mandatory):**
> If you are a developer (human or AI), before creating, modifying or refactoring code or database schemas, **you must read and strictly comply with the contracts and standards defined in [`ARCHITECTURE.md`](./ARCHITECTURE.md)** (and consult [`CHANGES_ARCHITECTURE.md`](./CHANGES_ARCHITECTURE.md) if it exists).
## Getting started
Clone the repository and move into it:
```bash
# Windows/Linux/macOS
git clone https://github.com/ElectroX79/2Morrow
cd 2Morrow
git pull
```

You will need to create a virtual environment to be able to install the dependencies:
```bash
# Windows:
python -m venv .venv

# macOS / Linux: 
python3 -m venv .venv
```


From this point on you must repeat these steps at the start of every session.
To sync with the repository:
```bash
git pull
```
To activate the virtual environment:
```bash
#Windows (CMD)	
.venv\Scripts\activate.bat

#Windows (PowerShell)	
.venv\Scripts\Activate.ps1

#Linux / macOS (bash/zsh)
source .venv/bin/activate
```

Install the dependencies (and in every session, in case a new one is introduced)
```bash
# Windows/Linux/macOS:
pip install -r requirements.txt
```

Done.

---

## Kairos: how to start the app

1. **Database (once):** in Supabase › SQL Editor, run `database_scripts/migracion_kairos.sql`.
   It adds the `Family-Patient`, `Ficha` and `Mensaje` tables with their RLS policies. It deletes nothing and can be run several times.
   (`create_table.sql` contains the same at the end, for installations from scratch.)
2. **Dependencies:** `pip install -r requirements.txt` (scikit-learn must be 1.9.1 because of the `.pkl` files).
3. **Start:** `python app/app.py` (opens the browser; port via the `PORT` variable if needed).
4. **Sign in:**
   - With an account: sign up as *Person with MS*, *Family or environment* or *MS unit professional*.
   - Without an account: **Try without an account** buttons (Patient, Family member, MS Unit). Uses in-memory data with 8 patients from the dataset; does not touch Supabase.
5. **Sample data in a real account:** as a patient, *Profile › Load 90 days of sample data* uploads 90 days of `dataset_kairos.csv` to `LogPatient`.
   For the unit to see a patient: the patient, in *Profile › My MS unit*, adds the professional's email; it will appear only in the unit's traffic light. For the family: the patient, in *My people › My people*, adds the family member's email.
6. **Model (optional):** `python prediction_models/train_fatigue.py` retrains `models_artifacts/modelo_cansancio_manana.pkl`.

What each role does:
- **Patient:** Morning (prediction in words, reasons and plan), Register (3 questions + symptoms, 24 h rule, monthly questionnaire), Patterns, My people (notes, messages, who you share with), Expenses (expense and invoice log with history, filters and totals).
- **Family member:** tomorrow's prediction and how to help, alerts, notes that the patient shares and messages. Never sees symptoms or expenses.
- **MS Unit:** patient traffic light, editable clinical record (MS type, EDSS, comorbidities, Barthel, HADS-D, episodes), visit report with KPIs and charts, automatic summary, questions about the data and a 1-page PDF record.

