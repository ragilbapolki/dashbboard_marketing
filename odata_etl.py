# odata_etl.py
import requests
import psycopg2
import json
import pandas as pd
from datetime import datetime
import logging
from typing import List, Dict, Any, Union
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
import re
import os
import pytz 
from psycopg2.extras import execute_values
import re

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class ODataToPostgresETL:
    def __init__(self, config_path: str = "config.json"):
        self.config = self.load_config(config_path)
        self.db_config = self.config['database']
        self.odata_username = self.config['odata']['username']
        self.odata_password = self.config['odata']['password']
        self.urls = self.config['urls']
        self.settings = self.config.get('settings', {})
        
        self.session = requests.Session()
        self.session.auth = (self.odata_username, self.odata_password)
        self.logger = logging.getLogger(__name__)
        self.logger.setLevel(logging.INFO)
        
    def load_config(self, config_path: str) -> Dict[str, Any]:
        try:
            with open(config_path, 'r') as f:
                config = json.load(f)
            logger.info(f"Configuration loaded from {config_path}")
            return config
        except FileNotFoundError:
            logger.error(f"Configuration file {config_path} not found")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in configuration file: {e}")
            raise
    
    def extract_table_name_from_url(self, url: str) -> str:
        pattern = r'/([A-Z_]+_CDS)/'
        match = re.search(pattern, url)
        
        if match:
            return match.group(1).lower()
        else:
            # Fallback: use last part of path before parameters
            parsed_url = urlparse(url)
            path_parts = parsed_url.path.split('/')
            for part in reversed(path_parts):
                if part and not part.startswith('sap'):
                    return re.sub(r'[^a-zA-Z0-9_]', '_', part).lower()
        
        return "odata_table"  # Default fallback
    
    def fetch_odata_data(self, url: str) -> List[Dict[str, Any]]:
        try:
            logger.info(f"Fetching data from: {url}")
            timeout = self.settings.get('timeout', 60)
            response = self.session.get(url, timeout=timeout)
            response.raise_for_status()
            
            data = response.json()
            
            # Extract results from OData response based on SAP OData format
            if 'd' in data and 'results' in data['d']:
                results = data['d']['results']
            elif 'value' in data:
                results = data['value']
            elif isinstance(data, list):
                results = data
            else:
                logger.warning(f"Unexpected data structure: {data.keys() if isinstance(data, dict) else type(data)}")
                results = [data] if isinstance(data, dict) else []
            
            logger.info(f"Fetched {len(results)} records")
            return results
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Error fetching data from {url}: {e}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Error parsing JSON response: {e}")
            raise
    
    def flatten_dict(self, data: Dict[str, Any], parent_key: str = '', sep: str = '_') -> Dict[str, Any]:
        items = []
        for key, value in data.items():
            new_key = f"{parent_key}{sep}{key}" if parent_key else key
            
            if isinstance(value, dict):
                # Skip __metadata and __deferred objects if configured
                if self.settings.get('skip_metadata', True) and key in ['__metadata', '__deferred']:
                    continue
                items.extend(self.flatten_dict(value, new_key, sep=sep).items())
            elif isinstance(value, list):
                # Convert list to JSON string
                items.append((new_key, json.dumps(value) if value else None))
            else:
                items.append((new_key, value))
        
        return dict(items)
    
    def clean_and_convert_value(self, value: Any) -> Any:
        if value is None:
            return None
        elif isinstance(value, dict):
            # Convert dict to JSON string
            return json.dumps(value)
        elif isinstance(value, list):
            # Convert list to JSON string
            return json.dumps(value) if value else None
        elif isinstance(value, str):
            # Handle SAP date format: /Date(1750464000000)/
            if value.startswith('/Date(') and value.endswith(')/'):
                try:
                    timestamp = int(value[6:-2])
                    return datetime.fromtimestamp(timestamp / 1000).isoformat()
                except (ValueError, TypeError):
                    return value.strip() if value else None
            else:
                return value.strip() if value else None
        elif isinstance(value, bool):
            return value
        elif isinstance(value, (int, float)):
            return value
        else:
            # Convert other types to string
            return str(value)

    def infer_postgres_type(self, values: List[Any]) -> str:
        non_null_values = [v for v in values if v is not None]
        
        if not non_null_values:
            return "TEXT"
        
        # Check if all values are of the same type
        types = set(type(v).__name__ for v in non_null_values)
        
        if len(types) == 1:
            type_name = types.pop()
            if type_name == 'bool':
                return "BOOLEAN"
            elif type_name == 'int':
                return "INTEGER"
            elif type_name == 'float':
                return "NUMERIC"
            elif type_name == 'str':
                # Check if it looks like JSON
                sample_value = non_null_values[0]
                if isinstance(sample_value, str) and (sample_value.strip().startswith('{') or sample_value.strip().startswith('[')):
                    return "JSONB"
                # Check maximum length
                max_length = max(len(str(v)) for v in non_null_values)
                return "TEXT" if max_length > 255 else "VARCHAR(255)"
        
        # Mixed types - default to TEXT
        return "TEXT"

    def create_table_schema(self, data: List[Dict[str, Any]], table_name: str) -> str:
        if not data:
            raise ValueError("No data provided for schema creation")
        
        column_values = {}
        
        for record in data:
            for key, value in record.items():
                clean_key = re.sub(r'[^a-zA-Z0-9_]', '_', str(key)).lower()
                # Remove multiple underscores and leading/trailing underscores
                clean_key = re.sub(r'_+', '_', clean_key).strip('_')
                
                if not clean_key:  # Skip empty keys
                    continue
                    
                if clean_key not in column_values:
                    column_values[clean_key] = []
                column_values[clean_key].append(value)
        
        # Generate column definitions
        columns = []
        for column_name, values in column_values.items():
            pg_type = self.infer_postgres_type(values)
            columns.append(f'"{column_name}" {pg_type}')
        
        # Add metadata columns
        columns.extend([
            'created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP',
            'updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP'
        ])
        
        create_sql = f'''
        CREATE TABLE IF NOT EXISTS "{table_name}" (
            id SERIAL PRIMARY KEY,
            {','.join(columns)}
        );
        '''
        
        return create_sql

    def insert_data_to_postgres(self, data: List[Dict[str, Any]], table_name: str):
        if not data:
            logger.warning("No data to insert")
            return

        try:
            # Flatten dan bersihkan data
            flattened_data = []
            for record in data:
                if self.settings.get('skip_metadata', True):
                    record = {k: v for k, v in record.items() if not k.startswith('__')}

                flat_record = self.flatten_dict(record)
                cleaned_record = {k: self.clean_and_convert_value(v) for k, v in flat_record.items()}
                flattened_data.append(cleaned_record)

            logger.info(f"Processed {len(flattened_data)} records for insertion")

            conn = psycopg2.connect(**self.db_config)
            cur = conn.cursor()

            # Cek tabel & truncate
            cur.execute("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_schema = 'public' AND table_name = %s
                );
            """, (table_name,))
            table_exists = cur.fetchone()[0]

            if table_exists:
                logger.info(f"Table {table_name} exists. Truncating...")
                cur.execute(f'TRUNCATE TABLE "{table_name}" RESTART IDENTITY;')
            else:
                create_sql = self.create_table_schema(flattened_data, table_name)
                cur.execute(create_sql)
                logger.info(f"Created table: {table_name}")

            # Dapatkan semua kolom
            all_columns = set()
            for record in flattened_data:
                all_columns.update(record.keys())

            column_mapping = {}
            for col in all_columns:
                if col:
                    clean_col = re.sub(r'[^a-zA-Z0-9_]', '_', str(col)).lower()
                    clean_col = re.sub(r'_+', '_', clean_col).strip('_')
                    if clean_col:
                        column_mapping[col] = clean_col

            if not column_mapping:
                logger.error("No valid columns found after cleaning")
                return

            columns = list(column_mapping.values())
            columns.extend(["created_at", "updated_at"])  # Tambahkan kolom waktu

            # Siapkan data untuk batch insert
            now_jakarta = datetime.now(ZoneInfo("Asia/Jakarta"))
            batch_data = []
            for record in flattened_data:
                row = [record.get(orig_col) for orig_col in column_mapping.keys()]
                row.append(now_jakarta)
                row.append(now_jakarta)
                batch_data.append(row)

            # Insert dalam batch besar
            batch_size = self.settings.get('batch_size', 10000)
            insert_sql = f'''
                INSERT INTO "{table_name}" ({",".join([f'"{c}"' for c in columns])})
                VALUES %s
            '''
            for i in range(0, len(batch_data), batch_size):
                batch = batch_data[i:i+batch_size]
                execute_values(cur, insert_sql, batch)
                conn.commit()
                logger.info(f"Inserted batch {i//batch_size+1}, total {len(batch)} rows")

            logger.info(f"Successfully inserted {len(flattened_data)} records into {table_name}")

        except Exception as e:
            logger.error(f"Database error: {e}")
            if 'conn' in locals():
                conn.rollback()
            raise
        finally:
            if 'cur' in locals():
                cur.close()
            if 'conn' in locals():
                conn.close()
    
    def process_url(self, url: str) -> str:
        try:
            # Extract table name from URL
            table_name = self.extract_table_name_from_url(url)
            
            # Fetch data
            data = self.fetch_odata_data(url)
            
            if not data:
                logger.warning(f"No data fetched from {url}")
                return table_name
            
            # Insert into PostgreSQL
            self.insert_data_to_postgres(data, table_name)
            
            return table_name
            
        except Exception as e:
            logger.error(f"Error processing URL {url}: {e}")
            raise
    
    def process_all_urls(self, date_value=None) -> dict:
        results = {}

        # Kalau user tidak kasih tanggal, pakai hari ini
        if date_value is None:
            date_value = datetime.now().strftime("%Y-%m-%dT00:00:00")

        for i, url in enumerate(self.urls, 1):
            try:
                # Ganti placeholder {DATE} dengan tanggal
                final_url = url.replace("{DATE}", date_value)

                self.logger.info(f"Processing URL {i}/{len(self.urls)}: {final_url}")
                table_name = self.process_url(final_url)
                results[url] = table_name

                self.logger.info(f"Successfully processed {url} -> {table_name}")

            except Exception as e:
                self.logger.error(f"Failed to process {url}: {e}")
                results[url] = None

        return results


def main():
    try:
        etl = ODataToPostgresETL("config.json")
        
        results = etl.process_all_urls("2025-06-21T00:00:00")
        
        print("\n=== Processing Summary ===")
        successful = 0
        failed = 0
        
        for url, table_name in results.items():
            if table_name:
                status = "SUCCESS"
                successful += 1
            else:
                status = "FAILED"
                failed += 1
            print(f"{status}: {table_name or 'N/A'}")
        
        print(f"\nTotal: {len(results)} URLs processed")
        print(f"Successful: {successful}")
        print(f"Failed: {failed}")
            
    except Exception as e:
        logger.error(f"Main process error: {e}")
        return 1
    
    return 0


if __name__ == "__main__":
    exit(main())