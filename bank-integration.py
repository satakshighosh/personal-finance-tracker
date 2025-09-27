# Bank Account Integration using India's Account Aggregator Framework
# This is a secure, RBI-approved method for accessing bank data

import requests
import json
import hashlib
import uuid
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, redirect, session
import jwt
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa, padding
import base64
import os

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'your-secret-key-here')

# Account Aggregator Configuration
AA_CONFIG = {
    "aa_id": "your-aa-id",  # Register with an AA like CAMS, CDSL, etc.
    "client_id": "your-client-id",
    "client_secret": "your-client-secret",
    "redirect_uri": "http://localhost:5000/callback/bank-auth",
    "base_url": "https://api.account-aggregator.com",  # AA's API endpoint
    "supported_banks": [
        {"name": "State Bank of India", "fip_id": "SBI-FIP"},
        {"name": "HDFC Bank", "fip_id": "HDFC-FIP"},
        {"name": "ICICI Bank", "fip_id": "ICICI-FIP"},
        {"name": "Axis Bank", "fip_id": "AXIS-FIP"},
        {"name": "Kotak Bank", "fip_id": "KOTAK-FIP"}
    ]
}

class BankIntegrationService:
    """Secure bank integration service using Account Aggregator"""
    
    def __init__(self):
        self.aa_base_url = AA_CONFIG["base_url"]
        self.client_id = AA_CONFIG["client_id"]
        self.client_secret = AA_CONFIG["client_secret"]
    
    def initiate_consent_request(self, user_id, bank_fip_id, data_types=None):
        """
        Step 1: Initiate consent request with user's bank
        User will be redirected to bank for authentication
        """
        if data_types is None:
            data_types = ["DEPOSIT", "CURRENT", "SAVINGS"]  # Account types
        
        # Create consent request
        consent_request = {
            "ver": "1.0",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "txnid": str(uuid.uuid4()),
            "ConsentDetail": {
                "consentStart": datetime.utcnow().isoformat() + "Z",
                "consentExpiry": (datetime.utcnow() + timedelta(days=365)).isoformat() + "Z",
                "consentMode": "STORE",
                "fetchType": "PERIODIC",
                "consentTypes": ["TRANSACTIONS", "PROFILE", "SUMMARY"],
                "fiTypes": data_types,
                "DataConsumer": {
                    "id": self.client_id,
                    "type": "FIU"  # Financial Information User
                },
                "Purpose": {
                    "code": "101",
                    "refUri": "https://api.rebit.org.in/aa/purpose/101.xml",
                    "text": "Personal Finance Management",
                    "Category": {
                        "type": "Personal Finance"
                    }
                },
                "FIDataRange": {
                    "from": (datetime.utcnow() - timedelta(days=365)).isoformat() + "Z",
                    "to": datetime.utcnow().isoformat() + "Z"
                },
                "DataLife": {
                    "unit": "YEAR",
                    "value": 1
                },
                "Frequency": {
                    "unit": "DAILY",
                    "value": 1
                }
            },
            "Customer": {
                "id": f"user_{user_id}@your-app.com"
            }
        }
        
        try:
            # Send consent request to AA
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.get_aa_token()}"
            }
            
            response = requests.post(
                f"{self.aa_base_url}/Consent",
                json=consent_request,
                headers=headers,
                timeout=30
            )
            
            if response.status_code == 200:
                consent_response = response.json()
                consent_id = consent_response.get("ConsentHandle")
                
                # Store consent ID for user
                session[f"consent_id_{user_id}"] = consent_id
                
                # Return consent URL for user to approve
                return {
                    "status": "success",
                    "consent_id": consent_id,
                    "redirect_url": f"{self.aa_base_url}/consent/authorize?consent_id={consent_id}",
                    "message": "Please approve consent on your bank's website"
                }
            else:
                return {
                    "status": "error",
                    "message": f"Failed to create consent: {response.text}"
                }
                
        except Exception as e:
            return {
                "status": "error", 
                "message": f"Error creating consent: {str(e)}"
            }
    
    def get_aa_token(self):
        """Get authentication token from Account Aggregator"""
        try:
            auth_data = {
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "grant_type": "client_credentials",
                "scope": "FIU"
            }
            
            response = requests.post(
                f"{self.aa_base_url}/token",
                data=auth_data,
                timeout=10
            )
            
            if response.status_code == 200:
                token_data = response.json()
                return token_data.get("access_token")
            else:
                raise Exception(f"Token request failed: {response.text}")
                
        except Exception as e:
            raise Exception(f"Failed to get AA token: {str(e)}")
    
    def fetch_financial_data(self, consent_id, user_id):
        """
        Step 2: Fetch financial data after user consent approval
        """
        try:
            # Create data request
            data_request = {
                "ver": "1.0",
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "txnid": str(uuid.uuid4()),
                "FIDataRange": {
                    "from": (datetime.utcnow() - timedelta(days=90)).isoformat() + "Z",
                    "to": datetime.utcnow().isoformat() + "Z"
                },
                "Consent": {
                    "id": consent_id
                }
            }
            
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.get_aa_token()}"
            }
            
            # Request financial data
            response = requests.post(
                f"{self.aa_base_url}/FI/fetch",
                json=data_request,
                headers=headers,
                timeout=30
            )
            
            if response.status_code == 200:
                financial_data = response.json()
                
                # Process and clean the data
                processed_data = self.process_bank_data(financial_data)
                
                return {
                    "status": "success",
                    "data": processed_data
                }
            else:
                return {
                    "status": "error",
                    "message": f"Failed to fetch data: {response.text}"
                }
                
        except Exception as e:
            return {
                "status": "error",
                "message": f"Error fetching financial data: {str(e)}"
            }
    
    def process_bank_data(self, raw_data):
        """Process raw bank data into clean format for ML models"""
        processed_transactions = []
        
        try:
            # Extract account information
            accounts = raw_data.get("Account", [])
            
            for account in accounts:
                account_summary = account.get("Summary", {})
                transactions = account.get("Transactions", {}).get("Transaction", [])
                
                # Process each transaction
                for txn in transactions:
                    # Map bank transaction to our format
                    processed_txn = {
                        "date": txn.get("currentBalance", {}).get("datetime", ""),
                        "amount": float(txn.get("amount", 0)),
                        "description": txn.get("narration", ""),
                        "transaction_type": txn.get("type", ""),  # DEBIT/CREDIT
                        "balance": float(txn.get("currentBalance", {}).get("amount", 0)),
                        "account_type": account_summary.get("type", ""),
                        
                        # Additional fields for ML model
                        "merchant": self.extract_merchant(txn.get("narration", "")),
                        "category": "Unknown",  # Will be predicted by ML model
                        "is_recurring": self.detect_recurring(txn),
                        
                        # Privacy: Remove sensitive account numbers
                        "masked_account": self.mask_account_number(account.get("linkedAccRef", ""))
                    }
                    
                    # Only include debit transactions (expenses)
                    if txn.get("type") == "DEBIT" and processed_txn["amount"] > 0:
                        processed_transactions.append(processed_txn)
            
            # Calculate summary statistics
            summary_stats = {
                "total_transactions": len(processed_transactions),
                "total_amount": sum(txn["amount"] for txn in processed_transactions),
                "average_transaction": sum(txn["amount"] for txn in processed_transactions) / len(processed_transactions) if processed_transactions else 0,
                "date_range": {
                    "from": min(txn["date"] for txn in processed_transactions) if processed_transactions else None,
                    "to": max(txn["date"] for txn in processed_transactions) if processed_transactions else None
                }
            }
            
            return {
                "transactions": processed_transactions,
                "summary": summary_stats,
                "account_count": len(accounts)
            }
            
        except Exception as e:
            raise Exception(f"Error processing bank data: {str(e)}")
    
    def extract_merchant(self, narration):
        """Extract merchant name from transaction narration"""
        # Common patterns in Indian bank narrations
        narration = narration.upper()
        
        # Remove common prefixes
        prefixes_to_remove = ["UPI-", "IMPS-", "NEFT-", "POS-", "ATM-"]
        for prefix in prefixes_to_remove:
            if narration.startswith(prefix):
                narration = narration.replace(prefix, "")
        
        # Extract merchant (first meaningful word)
        words = narration.split()
        for word in words:
            if len(word) > 3 and not word.isdigit():
                return word[:20]  # Limit length
        
        return "Unknown"
    
    def detect_recurring(self, transaction):
        """Detect if transaction is likely recurring (simplified)"""
        narration = transaction.get("narration", "").upper()
        recurring_keywords = ["SALARY", "EMI", "SIP", "SUBSCRIPTION", "RENT", "BILL"]
        
        return any(keyword in narration for keyword in recurring_keywords)
    
    def mask_account_number(self, account_ref):
        """Mask account number for privacy"""
        if len(account_ref) > 4:
            return "****" + account_ref[-4:]
        return "****"

# Initialize bank service
bank_service = BankIntegrationService()

# Flask routes for bank integration
@app.route('/api/bank/connect', methods=['POST'])
def connect_bank():
    """Initiate bank connection process"""
    try:
        data = request.get_json()
        user_id = data.get('user_id')
        bank_fip_id = data.get('bank_fip_id', 'SBI-FIP')
        
        if not user_id:
            return jsonify({
                "status": "error",
                "message": "User ID required"
            }), 400
        
        # Start consent process
        result = bank_service.initiate_consent_request(user_id, bank_fip_id)
        
        return jsonify(result)
        
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500

@app.route('/api/bank/status/<user_id>')
def check_bank_status(user_id):
    """Check if bank connection is active"""
    consent_id = session.get(f"consent_id_{user_id}")
    
    if consent_id:
        return jsonify({
            "status": "connected",
            "consent_id": consent_id,
            "message": "Bank account connected successfully"
        })
    else:
        return jsonify({
            "status": "not_connected",
            "message": "No active bank connection"
        })

@app.route('/api/bank/transactions/<user_id>')
def get_bank_transactions(user_id):
    """Fetch user's bank transactions"""
    try:
        consent_id = session.get(f"consent_id_{user_id}")
        
        if not consent_id:
            return jsonify({
                "status": "error",
                "message": "No active bank connection. Please connect your bank first."
            }), 400
        
        # Fetch financial data
        result = bank_service.fetch_financial_data(consent_id, user_id)
        
        if result["status"] == "success":
            # Apply ML categorization to transactions
            transactions = result["data"]["transactions"]
            categorized_transactions = []
            
            for txn in transactions:
                # Use your existing ML model to predict category
                try:
                    # Prepare features for ML model (simplified)
                    features = {
                        "amount": txn["amount"],
                        "city": "Unknown",  # Bank data might not have city
                        "card_type": "Unknown",
                        "gender": "Unknown"
                    }
                    
                    # Call your categorization API (mock for now)
                    predicted_category = predict_category_from_narration(
                        txn["description"], txn["amount"]
                    )
                    
                    txn["predicted_category"] = predicted_category
                    txn["confidence"] = 0.85  # Mock confidence
                    
                except Exception as e:
                    txn["predicted_category"] = "Unknown"
                    txn["confidence"] = 0.0
                
                categorized_transactions.append(txn)
            
            result["data"]["transactions"] = categorized_transactions
        
        return jsonify(result)
        
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500

@app.route('/api/bank/supported-banks')
def get_supported_banks():
    """Get list of supported banks"""
    return jsonify({
        "status": "success",
        "banks": AA_CONFIG["supported_banks"]
    })

def predict_category_from_narration(narration, amount):
    """Predict expense category from bank transaction narration"""
    narration_upper = narration.upper()
    
    # Rule-based categorization (can be enhanced with ML)
    if any(word in narration_upper for word in ["SWIGGY", "ZOMATO", "RESTAURANT", "CAFE", "FOOD"]):
        return "Food"
    elif any(word in narration_upper for word in ["PETROL", "HP", "IOCL", "BPCL", "FUEL"]):
        return "Fuel"
    elif any(word in narration_upper for word in ["ELECTRICITY", "WATER", "GAS", "BILL", "UTILITIES"]):
        return "Bills"
    elif any(word in narration_upper for word in ["MOVIE", "NETFLIX", "AMAZON", "ENTERTAINMENT"]):
        return "Entertainment"
    elif any(word in narration_upper for word in ["GROCERY", "SUPERMARKET", "MART", "VEGETABLES"]):
        return "Grocery"
    else:
        return "Other"

# Security middleware
@app.before_request
def security_headers():
    """Add security headers to all responses"""
    pass

@app.after_request
def after_request(response):
    """Add security headers"""
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    return response

if __name__ == '__main__':
    app.run(debug=True, ssl_context='adhoc')  # Use HTTPS in production