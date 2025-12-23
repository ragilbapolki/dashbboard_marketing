# post_testing.py
from flask import Flask, request, jsonify
from odata_etl import ODataToPostgresETL
from functools import wraps
import os
import secrets
import hashlib
from datetime import datetime, timedelta

app = Flask(__name__)
etl = ODataToPostgresETL("config.json")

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
            # Token expired, hapus dari active tokens
            del active_tokens[token]
            return jsonify({
                "status": "error",
                "message": "Token has expired. Please login again."
            }), 401
        
        request.current_user = token_data["username"]
        request.current_role = token_data["role"]
        
        return f(*args, **kwargs)
    
    return decorated_function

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
        expires_in = 3600  # 1 jam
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

@app.route('/post-vkbur', methods=['POST'])
@require_bearer_token
def post_abap():
    try:
        data = request.get_json()
        if not isinstance(data, list):
            return jsonify({
                "status": "error",
                "message": "Data harus berupa array"
            }), 400

        table_name = "vkbur_data"
        etl.insert_data_to_postgres(data, table_name)

        return jsonify({
            "status": "success",
            "message": f"Data berhasil disimpan ke {table_name}",
            "records": len(data),
            "processed_by": request.current_user
        }), 200
        
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500

@app.route('/health', methods=['GET'])
def health_check():
    return jsonify({
        "status": "healthy",
        "service": "OData ETL API",
        "active_sessions": len(active_tokens)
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
    print("\n" + "="*50)
    print("🔐 API Authentication System Started")
    print("="*50)
    print("\n📋 Available Users:")
    print("   Username: admin    | Password: admin123")
    print("   Username: user1    | Password: password123")
    print("\n🔑 Token expires in: 1 hour")
    print("="*50 + "\n")
    
    app.run(host='0.0.0.0', port=5000, debug=True)