
import os
import requests
import streamlit as st
import pandas as pd
import plotly.express as px

# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="AI Business Intelligence Assistant",
    page_icon="📊",
    layout="wide"
)

API_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")

# --------------------------------------------------
# CUSTOM CSS
# --------------------------------------------------

st.markdown("""
<style>
.stApp {
    background-color: #f5f7fb;
}

.main-title {
    background: linear-gradient(120deg, #101c3c, #2455a4);
    padding: 35px;
    border-radius: 18px;
    color: white;
    margin-bottom: 25px;
}

.main-title h1 {
    color: white;
    font-size: 34px;
}

.main-title p {
    color: #e0eaff;
    font-size: 17px;
}

.metric-card {
    background: white;
    padding: 20px;
    border-radius: 12px;
    border: 1px solid #e2e8f0;
    text-align: center;
}

.section-title {
    color: #172554;
    font-size: 23px;
    font-weight: 700;
}

div.stButton > button {
    background: #2455a4;
    color: white;
    border-radius: 8px;
    border: none;
    padding: 10px 20px;
}

div.stButton > button:hover {
    background: #172554;
    color: white;
}
</style>
""", unsafe_allow_html=True)

# --------------------------------------------------
# SESSION STATE
# --------------------------------------------------

if "dataset_id" not in st.session_state:
    st.session_state.dataset_id = None

if "profile" not in st.session_state:
    st.session_state.profile = None

if "filename" not in st.session_state:
    st.session_state.filename = None

if "analysis" not in st.session_state:
    st.session_state.analysis = None

# --------------------------------------------------
# HEADER
# --------------------------------------------------

st.markdown("""
<div class="main-title">
    <h1>📊 AI Business Intelligence Assistant</h1>
    <p>
        Transform your business data into meaningful insights.
        Ask questions in natural language and get AI-powered
        analysis, visualizations and recommendations.
    </p>
</div>
""", unsafe_allow_html=True)

# --------------------------------------------------
# SIDEBAR - FILE UPLOAD
# --------------------------------------------------

with st.sidebar:

    st.header("📁 Your Data")

    uploaded_file = st.file_uploader(
        "Upload CSV or Excel",
        type=["csv", "xlsx", "xls"]
    )

    if uploaded_file is not None:

        if st.button("Upload Dataset", use_container_width=True):

            try:
                with st.spinner("Uploading and processing your dataset..."):

                    files = {
                        "file": (
                            uploaded_file.name,
                            uploaded_file.getvalue(),
                            uploaded_file.type
                        )
                    }

                    response = requests.post(
                        f"{API_URL}/upload",
                        files=files,
                        timeout=120
                    )

                    response.raise_for_status()
                    result = response.json()

                    st.session_state.dataset_id = result.get("dataset_id")
                    st.session_state.profile = result.get("profile")
                    st.session_state.filename = uploaded_file.name
                    st.session_state.analysis = None

                    if not st.session_state.dataset_id:
                        st.error("Upload response did not contain a dataset ID.")
                    else:
                        st.success("Dataset uploaded successfully!")

            except requests.RequestException as e:
                st.error(f"Upload failed: {e}")

    st.divider()

    if st.session_state.dataset_id:

        st.success("Dataset is ready")

        st.write("**File:**")
        st.write(st.session_state.filename)

        if st.button("Clear Dataset"):
            st.session_state.dataset_id = None
            st.session_state.profile = None
            st.session_state.filename = None
            st.session_state.analysis = None
            st.rerun()

    st.caption("Supported formats: CSV, XLSX, XLS")

# --------------------------------------------------
# HOME SCREEN
# --------------------------------------------------

if not st.session_state.dataset_id:

    st.markdown(
        '<p class="section-title">Turn raw data into decisions</p>',
        unsafe_allow_html=True
    )

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("🚀 How it works")
        st.write("1. Upload your business dataset.")
        st.write("2. Explore your data profile.")
        st.write("3. Ask questions using everyday language.")
        st.write("4. Get AI-powered insights and charts.")

    with col2:
        st.subheader("✨ What you get")
        st.info("🤖 Gemini-powered question understanding")
        st.info("📈 Automated data analysis and charts")
        st.info("📋 Interactive tables and business insights")
        st.info("💡 Actionable recommendations")

    st.subheader("💬 Example questions")

    examples = [
        "What is the total revenue?",
        "Which product has the highest sales?",
        "Compare revenue by region.",
        "Show the monthly sales trend.",
        "Which sales channel performs best?"
    ]

    for example in examples:
        st.write(f"• {example}")

    st.info("Upload a dataset using the sidebar to get started.")

    st.stop()

# --------------------------------------------------
# DATASET PROFILE
# --------------------------------------------------

st.markdown(
    '<p class="section-title">📊 Dataset Overview</p>',
    unsafe_allow_html=True
)

profile = st.session_state.profile

# If profile was not returned by upload, fetch it.
if not profile:

    try:
        response = requests.get(
            f"{API_URL}/profile/{st.session_state.dataset_id}",
            timeout=60
        )

        response.raise_for_status()
        profile = response.json()
        st.session_state.profile = profile

    except requests.RequestException as e:
        st.error(f"Could not load dataset profile: {e}")
        st.stop()

if isinstance(profile, dict):

    rows = profile.get("rows", profile.get("row_count", 0))
    columns = profile.get("columns", profile.get("column_count", 0))

    if isinstance(columns, list):
        column_names = columns
        column_count = len(columns)
    else:
        column_names = profile.get("column_names", [])
        column_count = columns if isinstance(columns, int) else len(column_names)

    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric("Total Rows", rows)

    with col2:
        st.metric("Total Columns", column_count)

    with col3:
        st.metric("Dataset", "Uploaded ✅")

    if column_names:
        st.write("**Columns:**", ", ".join(map(str, column_names)))

    # Display profile details if available
    if "preview" in profile:
        st.subheader("Dataset Preview")
        st.dataframe(
            pd.DataFrame(profile["preview"]),
            use_container_width=True
        )

    elif "head" in profile:
        st.subheader("Dataset Preview")
        st.dataframe(
            pd.DataFrame(profile["head"]),
            use_container_width=True
        )

# --------------------------------------------------
# ASK QUESTIONS
# --------------------------------------------------

st.divider()

st.markdown(
    '<p class="section-title">🤖 Ask Your Business Data</p>',
    unsafe_allow_html=True
)

st.write(
    "Ask questions about revenue, sales, customers, products, "
    "regions and business performance."
)

question = st.text_area(
    "Enter your business question",
    placeholder="Example: Which region generated the highest revenue?",
    height=100
)

if st.button("✨ Generate Insights", use_container_width=True):

    if not question.strip():
        st.warning("Please enter a question.")
    else:

        try:
            with st.spinner("Gemini is analyzing your business data..."):

                response = requests.post(
                    f"{API_URL}/ask",
                    json={
                        "dataset_id": st.session_state.dataset_id,
                        "question": question
                    },
                    timeout=180
                )

                if not response.ok:
                    try:
                        error_detail = response.json().get(
                            "detail", response.text
                        )
                    except ValueError:
                        error_detail = response.text

                    st.error(
                        f"Backend error ({response.status_code}): "
                        f"{error_detail}"
                    )
                    st.stop()

                st.session_state.analysis = response.json()

        except requests.Timeout:
            st.error("The request timed out. Please try again.")

        except requests.ConnectionError:
            st.error(
                "Cannot connect to FastAPI. "
                "Please check whether the backend is running."
            )

        except requests.RequestException as e:
            st.error(f"Analysis failed: {e}")

# --------------------------------------------------
# DISPLAY ANALYSIS
# --------------------------------------------------

result = st.session_state.analysis

if result:

    st.divider()

    st.markdown(
        '<p class="section-title">📌 Analysis Results</p>',
        unsafe_allow_html=True
    )

    # AI Insight
    insight = result.get(
        "insight",
        result.get("answer", result.get("explanation", ""))
    )

    if insight:
        st.subheader("💡 Business Insights")
        st.success(insight)

    # Analysis plan
    plan = result.get("plan")

    if plan:
        with st.expander("View Analysis Plan"):
            st.json(plan)

    # Results
    data = result.get(
        "result",
        result.get("data", result.get("results"))
    )

    if isinstance(data, dict):
        st.subheader("📋 Analysis Data")
        st.json(data)

        # Display tabular data if present
        table_data = data.get("data", data.get("rows"))

        if isinstance(table_data, list) and table_data:
            df = pd.DataFrame(table_data)
            st.dataframe(df, use_container_width=True)

    elif isinstance(data, list):
        df = pd.DataFrame(data)
        st.subheader("📋 Analysis Table")
        st.dataframe(df, use_container_width=True)

    # Chart
    chart_data = result.get("chart_data")

    if isinstance(chart_data, list) and chart_data:
        st.subheader("📈 Data Visualization")
        chart_df = pd.DataFrame(chart_data)
        st.dataframe(chart_df, use_container_width=True)

    # Download
    st.subheader("📥 Download Results")

    try:
        download_response = requests.get(
            f"{API_URL}/download/{st.session_state.dataset_id}",
            timeout=60
        )

        if download_response.ok:
            st.download_button(
                label="Download Dataset CSV",
                data=download_response.content,
                file_name="business_analysis.csv",
                mime="text/csv"
            )

    except requests.RequestException:
        st.caption("Dataset download is currently unavailable.")

