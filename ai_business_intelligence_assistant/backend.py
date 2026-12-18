
import json
import math
import os
import re
import uuid
from pathlib import Path
from typing import Any

import pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from google import genai
from pydantic import BaseModel, Field

# Load environment variables from the same folder as backend.py
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

app = FastAPI(
    title="AI Business Intelligence Assistant",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_DIR = BASE_DIR / "data" / "uploads"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATASETS = {}

MODEL_NAME = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.5-flash-lite"
)

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


# --------------------------------------------------
# GEMINI CLIENT
# --------------------------------------------------

def get_client():

    api_key = os.getenv("GOOGLE_API_KEY")

    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="GOOGLE_API_KEY is missing. Check your .env file."
        )

    return genai.Client(api_key=api_key)


# --------------------------------------------------
# JSON HELPERS
# --------------------------------------------------

def json_safe(value):

    if value is None:
        return None

    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass

    if hasattr(value, "item"):
        try:
            value = value.item()
        except (ValueError, TypeError):
            pass

    if isinstance(value, pd.Timestamp):
        return value.isoformat()

    if isinstance(value, float) and not math.isfinite(value):
        return None

    if isinstance(value, (str, int, float, bool)):
        return value

    return str(value)


def records_safe(frame):

    frame = frame.astype(object).where(
        pd.notna(frame),
        None
    )

    return [
        {
            str(key): json_safe(value)
            for key, value in row.items()
        }
        for row in frame.to_dict(orient="records")
    ]


def extract_json(text):

    cleaned = (text or "").strip()

    cleaned = re.sub(
        r"^```(?:json)?\s*",
        "",
        cleaned,
        flags=re.IGNORECASE
    )

    cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        return json.loads(cleaned)

    except json.JSONDecodeError:

        start = cleaned.find("{")
        end = cleaned.rfind("}")

        if start >= 0 and end > start:
            return json.loads(cleaned[start:end + 1])

        raise


# --------------------------------------------------
# DATASET PROFILING
# --------------------------------------------------

def read_dataset(path):

    try:

        if path.suffix.lower() in [".xlsx", ".xls"]:
            return pd.read_excel(path)

        return pd.read_csv(path)

    except Exception as exc:

        raise HTTPException(
            status_code=400,
            detail=f"Could not read file: {exc}"
        )


def profile_dataframe(df):

    numeric = df.select_dtypes(include="number")

    numeric_summary = {}

    if not numeric.empty:

        raw_summary = numeric.describe().round(2).to_dict()

        numeric_summary = {
            str(column): {
                str(stat): json_safe(value)
                for stat, value in stats.items()
            }
            for column, stats in raw_summary.items()
        }

    return {
        "rows": int(len(df)),
        "columns": int(len(df.columns)),

        "column_names": [
            str(column)
            for column in df.columns
        ],

        "dtypes": {
            str(key): str(value)
            for key, value in df.dtypes.items()
        },

        "missing_values": {
            str(key): int(value)
            for key, value in df.isna().sum().items()
        },

        "numeric_summary": numeric_summary,

        "sample_rows": records_safe(df.head(5))
    }


# --------------------------------------------------
# REQUEST MODEL
# --------------------------------------------------

class AskRequest(BaseModel):

    dataset_id: str

    question: str = Field(
        min_length=1,
        max_length=1000
    )


# --------------------------------------------------
# API HEALTH
# --------------------------------------------------

@app.get("/")
def home():

    return {
        "message": "AI Business Intelligence Assistant API is running"
    }


@app.get("/health")
def health():

    return {
        "status": "healthy",
        "model": MODEL_NAME
    }


# --------------------------------------------------
# UPLOAD DATASET
# --------------------------------------------------

@app.post("/upload")
async def upload_dataset(file: UploadFile = File(...)):

    filename = file.filename or "uploaded_file.csv"

    suffix = Path(filename).suffix.lower()

    if suffix not in [".csv", ".xlsx", ".xls"]:

        raise HTTPException(
            status_code=400,
            detail="Upload CSV or Excel files only."
        )

    content = await file.read()

    if not content:

        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty."
        )

    if len(content) > MAX_UPLOAD_BYTES:

        raise HTTPException(
            status_code=413,
            detail="File is larger than 20 MB."
        )

    dataset_id = str(uuid.uuid4())

    path = DATA_DIR / f"{dataset_id}{suffix}"

    try:

        path.write_bytes(content)

        df = read_dataset(path)

        if df.empty:

            path.unlink(missing_ok=True)

            raise HTTPException(
                status_code=400,
                detail="Dataset contains no data rows."
            )

        DATASETS[dataset_id] = {
            "path": path,
            "name": filename
        }

        return {
            "dataset_id": dataset_id,
            "filename": filename,
            "profile": profile_dataframe(df)
        }

    except HTTPException:
        raise

    except Exception as exc:

        path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=500,
            detail=f"Upload failed: {exc}"
        )


# --------------------------------------------------
# GET DATASET PROFILE
# --------------------------------------------------

@app.get("/dataset/{dataset_id}/profile")
def get_profile(dataset_id: str):

    item = DATASETS.get(dataset_id)

    if not item:

        raise HTTPException(
            status_code=404,
            detail="Dataset not found. Upload again."
        )

    df = read_dataset(item["path"])

    return {
        "filename": item["name"],
        "profile": profile_dataframe(df)
    }


# --------------------------------------------------
# GEMINI ANALYSIS PLAN
# --------------------------------------------------

def ask_gemini_for_plan(df, question):

    schema = {

        "columns": [

            {
                "name": str(column),

                "dtype": str(df[column].dtype),

                "sample_values": [
                    json_safe(value)
                    for value in df[column].dropna().head(4).tolist()
                ]
            }

            for column in df.columns
        ],

        "sample_rows": records_safe(df.head(4))
    }

    prompt = f"""
You are an expert Business Intelligence analyst.

Understand the user's question and convert it into
one JSON analysis plan.

Available operations:

summary
aggregate
groupby
top_n
value_counts
trend
correlation
filter_preview

Return ONLY valid JSON with these keys:

operation
column
group_by
second_column
agg
limit
explanation

Rules:

1. Use exact dataset column names.
2. Never invent column names.
3. Use null when a field is not required.
4. agg must be one of:
   sum, mean, median, min, max, count.
5. limit must be an integer from 1 to 20.
6. Use summary for general overview.
7. Use aggregate for one overall metric.
8. Use groupby for grouped metrics.
9. Use top_n for highest or lowest records.
10. Use value_counts for category distribution.
11. Use trend for date-based analysis.
12. Use correlation for two numeric columns.
13. Use filter_preview to show relevant rows.

For questions like:
"Which region generated the highest revenue?"

Use groupby:
- column = revenue column
- group_by = region column
- agg = sum

Dataset schema:

{json.dumps(schema, default=str)}

User question:

{question}
"""

    try:

        client = get_client()

        response = client.models.generate_content(

            model=MODEL_NAME,

            contents=prompt,

            config={
                "response_mime_type": "application/json",
                "temperature": 0.1
            }
        )

        if not response.text:

            raise ValueError(
                "Gemini returned an empty response."
            )

        plan = extract_json(response.text)

        if not isinstance(plan, dict):

            raise ValueError(
                "Gemini did not return a JSON object."
            )

        return plan

    except HTTPException:
        raise

    except Exception as exc:

        raise HTTPException(
            status_code=502,
            detail=(
                "Gemini analysis-plan generation failed: "
                f"{type(exc).__name__}: {exc}"
            )
        )


# --------------------------------------------------
# EXECUTE ANALYSIS
# --------------------------------------------------

def execute_plan(df, plan):

    operation = plan.get("operation", "summary")

    allowed_operations = {
        "summary",
        "aggregate",
        "groupby",
        "top_n",
        "value_counts",
        "trend",
        "correlation",
        "filter_preview"
    }

    if operation not in allowed_operations:
        operation = "summary"

    column = plan.get("column")

    group_by = plan.get("group_by")

    second_column = plan.get("second_column")

    agg = plan.get("agg", "sum")

    if agg not in [
        "sum", "mean", "median",
        "min", "max", "count"
    ]:
        agg = "sum"

    try:
        limit = max(
            1,
            min(int(plan.get("limit", 10)), 20)
        )
    except (TypeError, ValueError):
        limit = 10

    if column is not None and column not in df.columns:

        raise HTTPException(
            status_code=422,
            detail=f"Unknown column: {column}"
        )

    if group_by is not None and group_by not in df.columns:

        raise HTTPException(
            status_code=422,
            detail=f"Unknown grouping column: {group_by}"
        )

    if second_column is not None and second_column not in df.columns:

        raise HTTPException(
            status_code=422,
            detail=f"Unknown second column: {second_column}"
        )

    # SUMMARY

    if operation == "summary":

        return profile_dataframe(df), None

    # AGGREGATE

    elif operation == "aggregate":

        if not column:

            raise HTTPException(
                status_code=422,
                detail="Metric column is required."
            )

        series = df[column]

        if agg != "count":

            series = pd.to_numeric(
                series,
                errors="coerce"
            ).dropna()

        value = getattr(series, agg)()

        return {
            "metric": column,
            "aggregation": agg,
            "value": json_safe(value)
        }, None

    # GROUPBY AND TREND

    elif operation in ["groupby", "trend"]:

        if not column or not group_by:

            raise HTTPException(
                status_code=422,
                detail="Metric and grouping columns are required."
            )

        work = df[[group_by, column]].copy()

        if agg != "count":

            work[column] = pd.to_numeric(
                work[column],
                errors="coerce"
            )

        grouped = (
            work.groupby(group_by, dropna=False)[column]
            .agg(agg)
            .reset_index()
        )

        if operation == "trend":

            dates = pd.to_datetime(
                grouped[group_by],
                errors="coerce"
            )

            if dates.notna().any():

                grouped = (
                    grouped.assign(_sort=dates)
                    .sort_values("_sort")
                    .drop(columns="_sort")
                )

        else:

            grouped = grouped.sort_values(
                column,
                ascending=False,
                na_position="last"
            )

        table = records_safe(grouped.head(100))

        result = {
            "metric": column,
            "group_by": group_by,
            "aggregation": agg,
            "rows_returned": len(table)
        }

        return result, table

    # TOP N

    elif operation == "top_n":

        if not column:

            raise HTTPException(
                status_code=422,
                detail="Column is required."
            )

        if pd.api.types.is_numeric_dtype(df[column]):

            table_df = df.nlargest(
                limit,
                column
            )

        else:

            table_df = (
                df[column]
                .value_counts()
                .head(limit)
                .rename_axis(column)
                .reset_index(name="count")
            )

        return {
            "description": f"Top {limit} results for {column}"
        }, records_safe(table_df)

    # VALUE COUNTS

    elif operation == "value_counts":

        if not column:

            raise HTTPException(
                status_code=422,
                detail="Category column is required."
            )

        value_counts = (
            df[column]
            .astype("string")
            .fillna("(missing)")
            .value_counts()
            .head(limit)
            .rename_axis(column)
            .reset_index(name="count")
        )

        return {
            "column": column,
            "unique_values": int(df[column].nunique())
        }, records_safe(value_counts)

    # CORRELATION

    elif operation == "correlation":

        if not column or not second_column:

            raise HTTPException(
                status_code=422,
                detail="Two columns are required."
            )

        pair = (
            df[[column, second_column]]
            .apply(pd.to_numeric, errors="coerce")
            .dropna()
        )

        correlation = (
            pair[column].corr(pair[second_column])
            if len(pair) >= 2
            else None
        )

        return {
            "columns": [column, second_column],
            "correlation": json_safe(correlation),
            "rows_used": len(pair)
        }, None

    # FILTER PREVIEW

    elif operation == "filter_preview":

        return {
            "description": "First 50 dataset rows"
        }, records_safe(df.head(50))

    return profile_dataframe(df), None


# --------------------------------------------------
# ASK BUSINESS QUESTION
# --------------------------------------------------

@app.post("/ask")
def ask_question(request: AskRequest):

    item = DATASETS.get(request.dataset_id)

    if not item:

        raise HTTPException(
            status_code=404,
            detail="Dataset not found. Please upload again."
        )

    question = request.question.strip()

    if not question:

        raise HTTPException(
            status_code=400,
            detail="Please enter a question."
        )

    try:

        df = read_dataset(item["path"])

        # STEP 1: Gemini understands the question

        plan = ask_gemini_for_plan(
            df,
            question
        )

        # STEP 2: Pandas performs actual calculation

        result, table = execute_plan(
            df,
            plan
        )

        # STEP 3: Gemini explains computed results

        insight_prompt = f"""
You are a practical Business Intelligence analyst.

Answer the user's question using ONLY the computed
result and table below.

Do not invent facts, causes or numbers.

Provide:
1. Direct answer.
2. Two or three observations.
3. One useful follow-up question.

Question:
{question}

Analysis plan:
{json.dumps(plan, default=str)}

Computed result:
{json.dumps(result, default=str)}

Table:
{json.dumps(table, default=str)}
"""

        try:

            insight_response = get_client().models.generate_content(

                model=MODEL_NAME,

                contents=insight_prompt
            )

            insight = (
                insight_response.text or ""
            ).strip()

            if not insight:

                insight = (
                    "The calculation completed, but Gemini returned "
                    "an empty explanation."
                )

        except Exception as exc:

            insight = (
                "The calculation completed, but Gemini could not "
                "generate the explanation. "
                f"{type(exc).__name__}: {exc}"
            )

        return {

            "question": question,

            "plan": plan,

            "result": result,

            "table": table,

            "insight": insight
        }

    except HTTPException:
        raise

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail=(
                f"Analysis failed: {type(exc).__name__}: {exc}"
            )
        )


# --------------------------------------------------
# DOWNLOAD ORIGINAL DATASET
# --------------------------------------------------

@app.get("/dataset/{dataset_id}/download")
def download_dataset(dataset_id: str):

    item = DATASETS.get(dataset_id)

    if not item:

        raise HTTPException(
            status_code=404,
            detail="Dataset not found."
        )

    return FileResponse(
        item["path"],
        filename=item["name"]
    )
