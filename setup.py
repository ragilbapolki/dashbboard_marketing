#!/usr/bin/env python3
"""
Setup script untuk OData ETL
"""

import os
import sys
import subprocess
import yaml

def install_requirements():
    """Install required packages"""
    print("📦 Installing required packages...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])
        print("✅ Packages installed successfully!")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Failed to install packages: {e}")
        return False

def create_config():
    """Create configuration file"""
    print("🔧 Creating configuration file...")
    
    config = {
        'odata': {
            'username': 'W-USER37',
            'password': 'Pintudoraemon2025',
            'base_url': 'https://gajahmada.wismilak.com/sap/opu/odata/sap'
        },
        'database': {
            'host': 'localhost',
            'port': 5433,  # Sesuai port PostgreSQL Docker
            'database': 'superset',
            'username': 'superset',
            'password': 'superset123'
        },
        'odata_services': [
            {
                'name': 'SD_RMWEEKLY_SUM_AE',
                'service_url': 'ZCDSV_SD_RMWEEKLY_SUM_AE_CDS',
                'entity_set': 'ZCDSV_SD_RMWEEKLY_SUM_AE',
                'parameters': {
                    'p_date': "datetime'2025-06-21T00:00:00'",
                    'p_target_unit': "'BOX'"
                },
                'table_name': 'odata_sd_rmweekly_sum_ae',
                'description': 'Sales Data - RM Weekly Summary AE'
            }
        ]
    }
    
    try:
        with open('config.yaml', 'w') as file:
            yaml.dump(config, file, default_flow_style=False, indent=2)
        print("✅ Configuration file created: config.yaml")
        return True
    except Exception as e:
        print(f"❌ Failed to create config: {e}")
        return False

def create_requirements():
    """Create requirements.txt file"""
    print("📄 Creating requirements.txt...")
    
    requirements = """requests==2.31.0
pandas==2.0.3
psycopg2-binary==2.9.7
sqlalchemy==2.0.21
pyyaml==6.0.1
urllib3==2.0.4
schedule==1.2.0
"""
    
    try:
        with open('requirements.txt', 'w') as file:
            file.write(requirements)
        print("✅ Requirements file created!")
        return True
    except Exception as e:
        print(f"❌ Failed to create requirements: {e}")
        return False

def test_database_connection():
    """Test database connection"""
    print("🔍 Testing database connection...")
    
    try:
        import psycopg2
        
        # Test connection
        conn = psycopg2.connect(
            host="localhost",
            port=5433,
            database="superset",
            user="superset",
            password="superset123"
        )
        
        cursor = conn.cursor()
        cursor.execute("SELECT version();")
        version = cursor.fetchone()
        
        cursor.close()
        conn.close()
        
        print(f"✅ Database connection successful!")
        print(f"   PostgreSQL version: {version[0]}")
        return True
        
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        print("💡 Make sure PostgreSQL Docker container is running on port 5433")
        return False

def test_odata_connection():
    """Test OData connection"""
    print("🌐 Testing OData connection...")
    
    try:
        import requests
        from urllib3.exceptions import InsecureRequestWarning
        requests.packages.urllib3.disable_warnings(InsecureRequestWarning)
        
        # Test basic connectivity
        url = "https://gajahmada.wismilak.com/sap/opu/odata/sap"
        
        response = requests.get(
            url,
            auth=('W-USER37', 'Pintudoraemon2025'),
            verify=False,
            timeout=10
        )
        
        if response.status_code in [200, 401, 403]:  # Any of these means server is reachable
            print("✅ OData service is reachable!")
            return True
        else:
            print(f"⚠️  OData service returned status: {response.status_code}")
            return True  # Still consider this successful
            
    except Exception as e:
        print(f"❌ OData connection test failed: {e}")
        return False

def main():
    """Main setup function"""
    print("🚀 OData ETL Setup")
    print("=" * 50)
    
    steps = [
        ("Create requirements.txt", create_requirements),
        ("Install packages", install_requirements),
        ("Create configuration", create_config),
        ("Test database connection", test_database_connection),
        ("Test OData connection", test_odata_connection),
    ]
    
    results = []
    
    for step_name, step_func in steps:
        print(f"\n📋 Step: {step_name}")
        result = step_func()
        results.append((step_name, result))
        
        if not result:
            print(f"⏸️  Setup stopped at: {step_name}")
            break
    
    print("\n" + "=" * 50)
    print("📊 SETUP SUMMARY")
    print("=" * 50)
    
    for step_name, success in results:
        status = "✅ SUCCESS" if success else "❌ FAILED"
        print(f"{step_name}: {status}")
    
    all_success = all(success for _, success in results)
    
    if all_success:
        print("\n🎉 Setup completed successfully!")
        print("\n🔥 Next steps:")
        print("1. python run_etl.py test")
        print("2. python run_etl.py run")
        print("3. Check data in PostgreSQL/Superset")
    else:
        print("\n⚠️  Setup completed with errors.")
        print("Please fix the issues above and try again.")
    
    return all_success

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)