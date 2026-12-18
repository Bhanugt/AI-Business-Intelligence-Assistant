# AI Business Intelligence Assistant

A full-stack LLM application that lets users upload business data and ask questions in natural language.

## Architecture

- **Streamlit**: interactive dashboard, file upload, results, charts
- **FastAPI**: upload, profiling and analysis API
- **Google Gemini (AI Studio)**: translates natural-language questions into a structured analysis plan and explains computed results
- **Pandas**: executes calculations locally against the uploaded dataset
- **Plotly**: interactive charts

The LLM does **not** execute generated Python code. It selects from a small set of supported analysis operations; the backend validates columns and performs calculations with Pandas.

## Features

- CSV and Excel uploads (20 MB limit)
- Dataset profile: rows, columns, types, missing values and numeric statistics
- Natural-language questions
- Aggregations, group-by, top-N, category counts, trends, correlations and row preview
- AI-written grounded insights
- Interactive charts and CSV downloads
- Included sample sales dataset

## 1. Requirements

- Python 3.10+
- Google AI Studio API key: https://aistudio.google.com/apikey

## 2. Setup (Windows PowerShell)

Open PowerShell in this project folder:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Create your environment file:

```powershell
Copy-Item .env.example .env
notepad .env
```

Replace `YOUR_GOOGLE_AI_STUDIO_API_KEY` with your real key. Never share or upload `.env`.

## 3. Run the application

Open **Terminal 1** (backend):

```powershell
.\venv\Scripts\Activate.ps1
python -m uvicorn backend:app --reload
```

Backend docs: http://127.0.0.1:8000/docs

Open **Terminal 2** (frontend):

```powershell
.\venv\Scripts\Activate.ps1
python -m streamlit run frontend.py
```

Open the Streamlit URL shown in the terminal, normally http://localhost:8501.

## 4. Try the sample dataset

Upload `data/sample_sales.csv`, then ask:

- What is the total revenue?
- Which product has the highest revenue?
- Compare revenue by region.
- Show the monthly revenue trend.
- Which sales channel has the most orders?
- What is the correlation between quantity and revenue?

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | API status |
| GET | `/health` | Health check |
| POST | `/upload` | Upload CSV/Excel |
| GET | `/dataset/{id}/profile` | Dataset profile |
| POST | `/ask` | Ask a question |
| GET | `/dataset/{id}/download` | Download original dataset |

Example `/ask` JSON:

```json
{
  "dataset_id": "the-id-returned-by-upload",
  "question": "Which region generated the highest revenue?"
}
```

## Important notes

- Uploaded files are stored in `data/uploads` and dataset IDs are held in backend memory. Restarting the backend clears active dataset sessions; upload again after restart.
- This starter project is intended for local development. Before public deployment, add authentication, per-user data isolation, file retention/deletion controls, request limits, HTTPS, and restricted CORS.
- Review AI insights and validate business decisions against source data.
