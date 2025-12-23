from flask import Flask, request, jsonify
from functools import wraps
import secrets
import hashlib
from datetime import datetime, timedelta
from clickhouse_driver import Client
from decimal import Decimal

app = Flask(__name__)

# ClickHouse Configuration
CLICKHOUSE_CONFIG = {
    'host': '172.27.8.247',
    'port': 8123,
    'user': 'default',
    'password': 'wismilak',
    'database': 'dashboard'
}

# Initialize ClickHouse client
def get_clickhouse_client():
    return Client(
        host=CLICKHOUSE_CONFIG['host'],
        port=CLICKHOUSE_CONFIG['port'],
        user=CLICKHOUSE_CONFIG['user'],
        password=CLICKHOUSE_CONFIG['password'],
        database=CLICKHOUSE_CONFIG['database']
    )

USERS = {
    "admin": {
        "password_hash": hashlib.sha256("admin123".encode()).hexdigest(),
        "role": "admin"
    },
    "user1": {
        "password_hash": hashlib.sha256("password123".encode()).hexdigest(),
        "role": "user"
    }
}

active_tokens = {}

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def generate_token() -> str:
    return secrets.token_urlsafe(32)

def verify_credentials(username: str, password: str) -> bool:
    if username not in USERS:
        return False
    
    password_hash = hash_password(password)
    return USERS[username]["password_hash"] == password_hash

def require_bearer_token(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        auth_header = request.headers.get('Authorization')
        
        if not auth_header:
            return jsonify({
                "status": "error",
                "message": "Authorization header missing"
            }), 401
        
        parts = auth_header.split()
        
        if len(parts) != 2 or parts[0].lower() != 'bearer':
            return jsonify({
                "status": "error",
                "message": "Invalid authorization header format. Use: Bearer <token>"
            }), 401
        
        token = parts[1]
        
        if token not in active_tokens:
            return jsonify({
                "status": "error",
                "message": "Invalid or expired token"
            }), 401
        
        token_data = active_tokens[token]
        if datetime.now() > token_data["expires_at"]:
            del active_tokens[token]
            return jsonify({
                "status": "error",
                "message": "Token has expired. Please login again."
            }), 401
        
        request.current_user = token_data["username"]
        request.current_role = token_data["role"]
        
        return f(*args, **kwargs)
    
    return decorated_function

def convert_to_decimal(value, default=0):
    """Convert value to Decimal, handle None and empty strings"""
    if value is None or value == '':
        return Decimal(default)
    try:
        return Decimal(str(value))
    except:
        return Decimal(default)

def prepare_data_for_clickhouse(data):
    """Prepare and validate data for ClickHouse insertion"""
    prepared_data = []
    
    for record in data:
        prepared_record = (
            str(record.get('matnr', ''))[:40],  # FixedString(40)
            str(record.get('meins', ''))[:3],   # FixedString(3)
            str(record.get('matkg', ''))[:40],  # FixedString(40)
            convert_to_decimal(record.get('month1')),
            convert_to_decimal(record.get('month2')),
            convert_to_decimal(record.get('month3')),
            convert_to_decimal(record.get('month4')),
            convert_to_decimal(record.get('month5')),
            convert_to_decimal(record.get('month6')),
            convert_to_decimal(record.get('month7')),
            convert_to_decimal(record.get('month8')),
            convert_to_decimal(record.get('month9')),
            convert_to_decimal(record.get('month10')),
            convert_to_decimal(record.get('month11')),
            convert_to_decimal(record.get('month12')),
            convert_to_decimal(record.get('total')),
            convert_to_decimal(record.get('average')),
            convert_to_decimal(record.get('closing_stock')),
            convert_to_decimal(record.get('manual_stock')),
            convert_to_decimal(record.get('cover_stock')),
            convert_to_decimal(record.get('std_week_cover')),
            convert_to_decimal(record.get('deliv_time')),
            convert_to_decimal(record.get('outstanding_po')),
            str(record.get('pr_plan_week', ''))[:1],  # FixedString(1)
            convert_to_decimal(record.get('pr_plan_qty')),
            convert_to_decimal(record.get('cover_stock_pro'))
        )
        prepared_data.append(prepared_record)
    
    return prepared_data

def insert_data_to_clickhouse(data):
    """Insert data to ClickHouse S4_PPIC_DASH table"""
    client = get_clickhouse_client()
    
    prepared_data = prepare_data_for_clickhouse(data)
    
    query = """
    INSERT INTO dashboard.S4_PPIC_DASH 
    (matnr, meins, matkg, month1, month2, month3, month4, month5, month6, 
     month7, month8, month9, month10, month11, month12, total, average, 
     closing_stock, manual_stock, cover_stock, std_week_cover, deliv_time, 
     outstanding_po, pr_plan_week, pr_plan_qty, cover_stock_pro)
    VALUES
    """
    
    client.execute(query, prepared_data)
    client.disconnect()
    
    return len(prepared_data)

@app.route('/login', methods=['POST'])
def login():
    try:
        data = request.get_json()
        
        if not data or 'username' not in data or 'password' not in data:
            return jsonify({
                "status": "error",
                "message": "Username and password required"
            }), 400
        
        username = data['username']
        password = data['password']
        
        if not verify_credentials(username, password):
            return jsonify({
                "status": "error",
                "message": "Invalid username or password"
            }), 401
        
        token = generate_token()
        expires_in = 3600  
        expires_at = datetime.now() + timedelta(seconds=expires_in)
        
        active_tokens[token] = {
            "username": username,
            "role": USERS[username]["role"],
            "created_at": datetime.now(),
            "expires_at": expires_at
        }
        
        return jsonify({
            "status": "success",
            "message": "Login successful",
            "data": {
                "token": token,
                "expires_in": expires_in,
                "expires_at": expires_at.isoformat(),
                "username": username,
                "role": USERS[username]["role"]
            }
        }), 200
        
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500

@app.route('/logout', methods=['POST'])
@require_bearer_token
def logout():
    try:
        auth_header = request.headers.get('Authorization')
        token = auth_header.split()[1]
        
        if token in active_tokens:
            del active_tokens[token]
        
        return jsonify({
            "status": "success",
            "message": "Logout successful"
        }), 200
        
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500

@app.route('/refresh-token', methods=['POST'])
@require_bearer_token
def refresh_token():
    try:
        auth_header = request.headers.get('Authorization')
        old_token = auth_header.split()[1]
        
        new_token = generate_token()
        expires_in = 3600
        expires_at = datetime.now() + timedelta(seconds=expires_in)
        
        username = active_tokens[old_token]["username"]
        role = active_tokens[old_token]["role"]
        
        del active_tokens[old_token]
        
        active_tokens[new_token] = {
            "username": username,
            "role": role,
            "created_at": datetime.now(),
            "expires_at": expires_at
        }
        
        return jsonify({
            "status": "success",
            "message": "Token refreshed",
            "data": {
                "token": new_token,
                "token_type": "Bearer",
                "expires_in": expires_in,
                "expires_at": expires_at.isoformat()
            }
        }), 200
        
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500

@app.route('/post-ppic-dash', methods=['POST'])
@require_bearer_token
def post_ppic_data():
    try:
        data = request.get_json()
        if not isinstance(data, list):
            return jsonify({
                "status": "error",
                "message": "Data harus berupa array"
            }), 400

        if len(data) == 0:
            return jsonify({
                "status": "error",
                "message": "Data array tidak boleh kosong"
            }), 400

        records_inserted = insert_data_to_clickhouse(data)

        return jsonify({
            "status": "success",
            "message": f"Data berhasil disimpan ke ClickHouse dashboard.S4_PPIC_DASH",
            "records": records_inserted,
            "processed_by": request.current_user
        }), 200
        
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Error inserting data: {str(e)}"
        }), 500

@app.route('/health', methods=['GET'])
def health_check():
    try:
        client = get_clickhouse_client()
        client.execute("SELECT 1")
        client.disconnect()
        clickhouse_status = "connected"
    except Exception as e:
        clickhouse_status = f"disconnected - {str(e)}"
    
    return jsonify({
        "status": "healthy",
        "service": "ClickHouse PPIC Dashboard API",
        "active_sessions": len(active_tokens),
        "clickhouse_status": clickhouse_status,
        "database": f"{CLICKHOUSE_CONFIG['database']}.S4_PPIC_DASH"
    }), 200

@app.route('/verify-token', methods=['GET'])
@require_bearer_token
def verify_token():
    auth_header = request.headers.get('Authorization')
    token = auth_header.split()[1]
    token_data = active_tokens[token]
    
    return jsonify({
        "status": "success",
        "message": "Token is valid",
        "data": {
            "username": token_data["username"],
            "role": token_data["role"],
            "expires_at": token_data["expires_at"].isoformat(),
            "time_remaining": (token_data["expires_at"] - datetime.now()).total_seconds()
        }
    }), 200

if __name__ == '__main__':
    print("\n" + "="*60)
    print("🔐 ClickHouse PPIC Dashboard API Started")
    print("="*60)
    print("\n📊 ClickHouse Configuration:")
    print(f"   Host: {CLICKHOUSE_CONFIG['host']}:{CLICKHOUSE_CONFIG['port']}")
    print(f"   Database: {CLICKHOUSE_CONFIG['database']}")
    print(f"   Table: S4_PPIC_DASH")
    print("\n📋 Available Users:")
    print("   Username: admin    | Password: admin123")
    print("   Username: user1    | Password: password123")
    print("\n🔑 Token expires in: 1 hour")
    print("="*60 + "\n")
    
    app.run(host='0.0.0.0', port=5000, debug=True)