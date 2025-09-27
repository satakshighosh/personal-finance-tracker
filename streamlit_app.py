import streamlit as st
import pandas as pd
import numpy as np
import requests
import plotly.express as px
from datetime import datetime, timedelta

# ------------------------------
# PAGE CONFIG
# ------------------------------
st.set_page_config(
    page_title="💳 Expense Tracker AI",
    page_icon="💳",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ------------------------------
# API CONFIGURATION
# ------------------------------
API_BASE_URL = "http://localhost:5000"  # Replace with your backend

def safe_api_call(endpoint, method="GET", data=None, timeout=10):
    try:
        url = f"{API_BASE_URL}{endpoint}"
        if method == "GET":
            response = requests.get(url, timeout=timeout)
        elif method == "POST":
            response = requests.post(url, json=data, headers={'Content-Type': 'application/json'}, timeout=timeout)
        else:
            return {"status": "error", "message": "Unsupported method"}
        if response.status_code == 200:
            return response.json()
        else:
            return {"status": "error", "message": f"API returned {response.status_code}: {response.text}"}
    except requests.exceptions.ConnectionError:
        return {"status": "error", "message": "❌ Cannot connect to backend API"}
    except requests.exceptions.Timeout:
        return {"status": "error", "message": "❌ API request timed out"}
    except Exception as e:
        return {"status": "error", "message": f"❌ Error: {str(e)}"}

# ------------------------------
# HOME PAGE: CSV Upload or Bank Connection
# ------------------------------
def home_page():
    st.title("💳 Expense Tracker AI")
    st.write("Choose an option to get started:")

    col1, col2 = st.columns(2)

    # ------------------- CSV Upload -------------------
    with col1:
        st.subheader("📂 Upload CSV")
        uploaded_file = st.file_uploader("Upload your CSV/Excel file", type=["csv", "xlsx"], key="upload_home")
        if uploaded_file:
            if uploaded_file.name.endswith(".csv"):
                df = pd.read_csv(uploaded_file)
            else:
                df = pd.read_excel(uploaded_file)
            st.session_state['uploaded_df'] = df
            st.success("✅ File uploaded successfully!")
            st.dataframe(df.head(), use_container_width=True)

        if 'uploaded_df' in st.session_state:
            if st.button("❌ Clear uploaded CSV"):
                del st.session_state['uploaded_df']
                st.experimental_rerun()

    # ------------------- Bank Connection -------------------
    with col2:
        st.subheader("🏦 Connect Your Bank Account")
        st.write("Securely connect your bank to fetch transactions automatically (demo mode).")
        banks = ["State Bank of India", "HDFC Bank", "ICICI Bank", "Axis Bank", "Kotak Mahindra Bank"]
        selected_bank = st.selectbox("Select Bank:", banks)
        if st.button("🏦 Connect Bank"):
            st.session_state['bank_connected'] = True
            st.session_state['connected_bank'] = selected_bank
            st.success(f"✅ Connected to {selected_bank} (demo transactions will be used).")

# ------------------------------
# CATEGORY PREDICTION PAGE
# ------------------------------
def categorize_expenses_page():
    st.header("📂 Categorize Your Expenses")

    if 'uploaded_df' in st.session_state:
        df = st.session_state['uploaded_df'].copy()
    elif st.session_state.get('bank_connected', False):
        # Demo bank transactions if bank connected
        df = pd.DataFrame({
            "Date": pd.date_range(end=datetime.today(), periods=20),
            "Description": [f"Transaction {i}" for i in range(1, 21)],
            "Amount": np.random.randint(100, 2000, size=20)
        })
        st.session_state['uploaded_df'] = df.copy()
    else:
        st.warning("❌ Please upload a CSV or connect your bank on the homepage first.")
        st.stop()

    st.subheader("Transactions Preview")
    st.dataframe(df.head(), use_container_width=True)

    if st.button("📊 Categorize Transactions"):
        # Simple rule-based categorization
        def categorize(row):
            amt = row['Amount']
            if amt > 2000:
                return "Bills", 0.85
            elif amt < 200:
                return "Entertainment", 0.78
            elif "DELHI" in str(row.get('Description', '')).upper():
                return "Food", 0.82
            elif 500 < amt < 1000:
                return "Fuel", 0.80
            else:
                return "Grocery", 0.75

        df[['Category', 'Confidence']] = df.apply(lambda row: pd.Series(categorize(row)), axis=1)
        st.session_state['uploaded_df'] = df  # store categorized df
        st.success("✅ Transactions Categorized!")
        st.dataframe(df, use_container_width=True)

# ------------------------------
# FORECASTING PAGE
# ------------------------------
def forecast_page():
    st.header("📈 Forecast Expenses")

    if 'uploaded_df' in st.session_state:
        df = st.session_state['uploaded_df']
    else:
        st.warning("❌ Please upload a CSV or connect your bank first.")
        st.stop()

    df_sorted = df.sort_values('Date')
    df_sorted['Date'] = pd.to_datetime(df_sorted['Date'])
    df_daily = df_sorted.groupby('Date')['Amount'].sum().reset_index()

    st.subheader("Historical Expenses")
    fig = px.line(df_daily, x='Date', y='Amount', title="Historical Expenses")
    st.plotly_chart(fig, use_container_width=True)

    # Forecast next 7 days (simple average + random variation)
    last_7_avg = df_daily['Amount'].tail(7).mean()
    forecast = pd.DataFrame({
        "Date": [df_daily['Date'].max() + timedelta(days=i) for i in range(1, 8)],
        "Amount": [last_7_avg * np.random.uniform(0.8, 1.2) for _ in range(7)]
    })

    st.subheader("Forecast for Next 7 Days")
    st.dataframe(forecast)
    fig2 = px.line(forecast, x='Date', y='Amount', title="Forecasted Expenses")
    st.plotly_chart(fig2, use_container_width=True)

# ------------------------------
# ANALYTICS PAGE
# ------------------------------
def analytics_page():
    st.header("📊 Analytics Dashboard")

    if 'uploaded_df' in st.session_state:
        df = st.session_state['uploaded_df']
    else:
        st.warning("❌ Please upload a CSV or connect your bank first.")
        st.stop()

    if 'Category' not in df.columns:
        st.warning("❌ Please categorize your transactions first.")
        st.stop()

    st.subheader("💰 Category-wise Expenses")
    df_cat = df.groupby('Category')['Amount'].sum().reset_index()
    fig = px.pie(df_cat, names='Category', values='Amount', title="Expenses by Category")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("📅 Weekly Spending Trend")
    week_labels = ["Week 1", "Week 2", "Week 3", "Week 4"]
    weekly_expenses = np.random.randint(1000, 5000, size=4)
    df_week = pd.DataFrame({"Week": week_labels, "Amount": weekly_expenses})

    fig2 = px.bar(df_week, x="Week", y="Amount", title="Weekly Expenses")
    st.plotly_chart(fig2, use_container_width=True)


# ------------------------------
# BUDGET RECOMMENDATION PAGE
# ------------------------------
def budget_recommendation_page():
    st.header("💡 Budget Recommendations")

    if 'uploaded_df' not in st.session_state:
        st.warning("❌ Please upload a CSV or connect your bank first.")
        st.stop()

    df = st.session_state['uploaded_df']
    total_spent = df['Amount'].sum()
    st.write(f"Total Spent: ₹{total_spent:.2f}")

    monthly_income = st.number_input("Enter your monthly income:", value=50000)
    savings_goal = st.slider("Target Savings Rate (%)", 0, 50, 20)
    risk_tolerance = st.selectbox("Risk Tolerance", ["Conservative", "Moderate", "Liberal"])

    target_expenses = monthly_income * ((100 - savings_goal) / 100)

    allocations = {
        "Conservative": {"Food": 20, "Bills": 40, "Fuel": 15, "Entertainment": 10, "Grocery": 15},
        "Moderate": {"Food": 25, "Bills": 35, "Fuel": 15, "Entertainment": 15, "Grocery": 10},
        "Liberal": {"Food": 30, "Bills": 30, "Fuel": 15, "Entertainment": 20, "Grocery": 5}
    }

    selected_alloc = allocations.get(risk_tolerance, allocations["Moderate"])
    recommendations = {}
    for cat, pct in selected_alloc.items():
        amt = target_expenses * (pct / 100)
        recommendations[cat] = {
            "recommended_amount": amt,
            "percentage": pct,
            "daily_limit": amt / 30,
            "weekly_limit": amt / 4.33
        }

    st.subheader("📌 Category-wise Recommendations")

    for category, rec in recommendations.items():
        st.markdown(f"**{category}**")
        st.markdown(f"- Recommended Amount: ₹{rec['recommended_amount']:.2f}")
        st.markdown(f"- Daily Limit: ₹{rec['daily_limit']:.2f}")
        st.markdown(f"- Weekly Limit: ₹{rec['weekly_limit']:.2f}")
        st.markdown("---")


# ------------------------------
# MAIN APP
# ------------------------------
def main():
    st.sidebar.title("🧭 Navigation")
    page = st.sidebar.selectbox(
        "Choose a feature:",
        [
            "🏠 Home",
            "📂 Categorize Expenses",
            "📈 Forecast Expenses",
            "📊 Analytics Dashboard",
            "💡 Budget Recommendations"
        ]
    )

    if page == "🏠 Home":
        home_page()
    elif page == "📂 Categorize Expenses":
        categorize_expenses_page()
    elif page == "📈 Forecast Expenses":
        forecast_page()
    elif page == "📊 Analytics Dashboard":
        analytics_page()
    elif page == "💡 Budget Recommendations":
        budget_recommendation_page()

if __name__ == "__main__":
    main()
