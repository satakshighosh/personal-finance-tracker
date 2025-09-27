# Complete Flask Backend for Expense Tracking App
# Updated to handle uploaded CSV data for categorization, forecasting, and analytics

from flask import Flask, request, jsonify, session
from flask_cors import CORS
import pandas as pd
import numpy as np
import os
from datetime import datetime, timedelta
import logging
import uuid

# Initialize Flask app
app = Flask(__name__)
CORS(app)
app.secret_key = os.environ.get('SECRET_KEY', 'your-secret-key-change-in-production')

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Category mapping (for ML / rule-based categorization fallback)
category_mapping = {
    0: "Bills",
    1: "Entertainment", 
    2: "Food",
    3: "Fuel",
    4: "Grocery"
}

# Bank configuration
BANK_CONFIG = {
    "supported_banks": [
        {"name": "State Bank of India", "fip_id": "SBI-FIP", "logo": "🏦"},
        {"name": "HDFC Bank", "fip_id": "HDFC-FIP", "logo": "🏧"},
        {"name": "ICICI Bank", "fip_id": "ICICI-FIP", "logo": "🏛️"},
        {"name": "Axis Bank", "fip_id": "AXIS-FIP", "logo": "🏪"},
        {"name": "Kotak Bank", "fip_id": "KOTAK-FIP", "logo": "🏦"}
    ]
}

# In-memory storage for uploaded CSVs keyed by user_id
uploaded_files = {}

@app.route('/')
def home():
    """Health check endpoint"""
    return jsonify({
        "status": "success",
        "message": "Expense Tracker API is running!",
        "version": "1.1.0",
        "endpoints": [
            "/api/upload-csv - POST - Upload CSV/Excel for transactions",
            "/api/categorize - POST - Categorize expenses",
            "/api/forecast - POST - Forecast expenses",
            "/api/analytics - GET - Analytics dashboard",
            "/api/categories - GET - Get categories",
            "/api/bank/supported-banks - GET - Get supported banks"
        ]
    })

# ------------------------------
# CSV Upload
# ------------------------------
@app.route('/api/upload-csv', methods=['POST'])
def upload_csv():
    """Upload CSV or Excel file containing transactions"""
    try:
        user_id = request.form.get('user_id', f'user_{uuid.uuid4().hex[:8]}')
        file = request.files.get('file')
        if not file:
            return jsonify({"status": "error", "message": "No file uploaded"}), 400

        # Read CSV or Excel
        if file.filename.endswith('.csv'):
            df = pd.read_csv(file)
        else:
            df = pd.read_excel(file)
        
        # Basic validation
        if 'Amount' not in df.columns or 'Date' not in df.columns:
            return jsonify({"status": "error", "message": "CSV must contain 'Date' and 'Amount' columns"}), 400
        
        # Ensure proper types
        df['Amount'] = pd.to_numeric(df['Amount'], errors='coerce').fillna(0)
        df['Date'] = pd.to_datetime(df['Date'], errors='coerce')
        df['Description'] = df.get('Description', 'Unknown')
        
        uploaded_files[user_id] = df
        return jsonify({"status": "success", "message": "File uploaded successfully", "user_id": user_id})
    except Exception as e:
        logger.error(f"Error in upload_csv: {str(e)}")
        return jsonify({"status": "error", "message": str(e)}), 500

# ------------------------------
# Expense Categorization
# ------------------------------
@app.route('/api/categorize', methods=['POST'])
def categorize_expense():
    """Categorize all transactions in uploaded CSV"""
    try:
        data = request.get_json()
        user_id = data.get('user_id')
        if not user_id or user_id not in uploaded_files:
            return jsonify({"status": "error", "message": "No uploaded CSV found for user"}), 400
        
        df = uploaded_files[user_id].copy()
        
        # Rule-based demo categorization
        categories = []
        confidences = []
        for _, row in df.iterrows():
            amt = row['Amount']
            desc = str(row.get('Description', '')).lower()
            
            if amt > 2000:
                cat = "Bills"
                conf = 0.85
            elif amt < 200:
                cat = "Entertainment"
                conf = 0.78
            elif "restaurant" in desc or "food" in desc or "cafe" in desc:
                cat = "Food"
                conf = 0.82
            elif "fuel" in desc or "petrol" in desc or "gas" in desc:
                cat = "Fuel"
                conf = 0.80
            else:
                cat = "Grocery"
                conf = 0.75
            
            categories.append(cat)
            confidences.append(conf)
        
        df['Category'] = categories
        df['Confidence'] = confidences
        uploaded_files[user_id] = df  # update stored df
        
        # Convert df to JSON for response
        transactions = df.to_dict(orient='records')
        
        return jsonify({"status": "success", "transactions": transactions})
    except Exception as e:
        logger.error(f"Error in categorize_expense: {str(e)}")
        return jsonify({"status": "error", "message": str(e)}), 500

# ------------------------------
# Forecast Spending
# ------------------------------
@app.route('/api/forecast', methods=['POST'])
def forecast_spending():
    """Forecast expenses for next N days"""
    try:
        data = request.get_json()
        user_id = data.get('user_id')
        days = int(data.get('days', 7))
        if days > 30:
            return jsonify({"status": "error", "message": "Maximum forecast period is 30 days"}), 400
        
        if not user_id or user_id not in uploaded_files:
            return jsonify({"status": "error", "message": "No uploaded CSV found for user"}), 400
        
        df = uploaded_files[user_id]
        # Use daily sum as historical spending
        hist = df.groupby('Date')['Amount'].sum().sort_index()
        
        # Simple moving average forecast
        avg_daily = hist.rolling(window=min(7,len(hist))).mean().fillna(hist.mean())
        last_day = hist.index.max()
        forecast_data = []
        for i in range(1, days+1):
            trend_factor = 1 + (i*0.01)
            random_factor = np.random.uniform(0.95,1.05)
            predicted = avg_daily.iloc[-1]*trend_factor*random_factor
            forecast_data.append(round(predicted,2))
        
        forecast_dates = [(last_day + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(1, days+1)]
        forecast = [{"Date": d, "Amount": a} for d,a in zip(forecast_dates, forecast_data)]
        
        return jsonify({"status": "success", "forecast": forecast})
    except Exception as e:
        logger.error(f"Error in forecast_spending: {str(e)}")
        return jsonify({"status": "error", "message": str(e)}), 500

# ------------------------------
# Analytics
# ------------------------------
@app.route('/api/analytics', methods=['GET'])
def get_analytics():
    """Generate analytics from uploaded CSV"""
    try:
        user_id = request.args.get('user_id')
        if not user_id or user_id not in uploaded_files:
            return jsonify({"status": "error", "message": "No uploaded CSV found for user"}), 400
        
        df = uploaded_files[user_id]
        df['Category'] = df.get('Category', np.random.choice(list(category_mapping.values()), size=len(df)))
        
        # Monthly summary
        total_spent = df['Amount'].sum()
        num_transactions = len(df)
        avg_transaction = df['Amount'].mean()
        top_category = df['Category'].value_counts().idxmax()
        
        # Category breakdown
        category_breakdown = df.groupby('Category')['Amount'].sum().to_dict()
        
        # Weekly trend
        df['Week'] = df['Date'].dt.isocalendar().week
        weekly_trend = df.groupby('Week')['Amount'].sum().reset_index().to_dict(orient='records')
        
        analytics_data = {
            "monthly_summary": {
                "total_spent": total_spent,
                "transactions": num_transactions,
                "average_transaction": avg_transaction,
                "top_category": top_category
            },
            "category_breakdown": category_breakdown,
            "weekly_trend": weekly_trend
        }
        
        return jsonify({"status": "success", "analytics": analytics_data})
    except Exception as e:
        logger.error(f"Error in get_analytics: {str(e)}")
        return jsonify({"status": "error", "message": str(e)}), 500

# ------------------------------
# Get Categories
# ------------------------------
@app.route('/api/categories', methods=['GET'])
def get_categories():
    """Return all available categories"""
    return jsonify({
        "status": "success",
        "categories": list(category_mapping.values())
    })

# ------------------------------
# Bank endpoints (simulated)
# ------------------------------
@app.route('/api/bank/supported-banks')
def get_supported_banks():
    return jsonify({"status": "success", "banks": BANK_CONFIG["supported_banks"]})

@app.route('/api/bank/connect', methods=['POST'])
def connect_bank():
    try:
        data = request.get_json()
        user_id = data.get('user_id', f'user_{uuid.uuid4().hex[:8]}')
        bank_fip_id = data.get('bank_fip_id', 'SBI-FIP')
        session[f"bank_connection_{user_id}"] = {
            "bank_fip_id": bank_fip_id,
            "status": "connected",
            "connected_at": datetime.utcnow().isoformat()
        }
        return jsonify({"status": "success", "message": "Bank connected", "user_id": user_id})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

# ------------------------------
# Error handlers
# ------------------------------
@app.errorhandler(404)
def not_found(error):
    return jsonify({"status": "error", "message": "Endpoint not found"}), 404

@app.errorhandler(500)
def internal_error(error):
    return jsonify({"status": "error", "message": "Internal server error"}), 500

if __name__ == '__main__':
    print("🚀 Expense Tracker API Starting...")
    app.run(host='0.0.0.0', port=5000, debug=True)
