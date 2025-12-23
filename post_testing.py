# post_testing.py
from flask import Flask, request, jsonify
from odata_etl import ODataToPostgresETL

app = Flask(__name__)
etl = ODataToPostgresETL("config.json")  

@app.route('/post-vkbur', methods=['POST'])
def post_abap():
    try:
        data = request.get_json()
        if not isinstance(data, list):
            return jsonify({"status": "error", "message": "Data harus berupa array"}), 400

        table_name = "vkbur_data"

        etl.insert_data_to_postgres(data, table_name)

        return jsonify({"status": "success", "message": f"Data berhasil disimpan ke {table_name}"}), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)