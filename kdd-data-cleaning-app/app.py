print(">>> app.py is loading...")

from flask import Flask, request, jsonify, send_file, render_template  # Added render_template
import pandas as pd
import io
import uuid
from werkzeug.utils import secure_filename

print(">>> Imports loaded successfully")

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

datasets = {}

def store_dataset(df):
    dataset_id = str(uuid.uuid4())
    datasets[dataset_id] = df.copy()
    return dataset_id

def get_dataset(dataset_id):
    return datasets.get(dataset_id)

def handle_missing_values(df, action, fill_value=None):
    if action == 'drop':
        return df.dropna()
    elif action == 'fill' and fill_value is not None:
        return df.fillna(fill_value)
    return df

def remove_duplicate_records(df):
    return df.drop_duplicates()

def fix_inconsistent_formats(df):
    df = df.copy()
    for col in df.columns:
        if df[col].dtype == 'object':
            try:
                df[col] = pd.to_datetime(df[col], errors='ignore')
            except:
                pass
            if df[col].dtype == 'object':
                df[col] = df[col].astype(str).str.strip()
                try:
                    df[col] = pd.to_numeric(df[col].str.replace(',', ''), errors='ignore')
                except:
                    pass
    return df

def normalize_text_values(df):
    df = df.copy()
    for col in df.select_dtypes(include=['object']).columns:
        df[col] = df[col].astype(str).str.strip().str.lower()
    return df

@app.route('/')
def index():
    # Serve the HTML frontend from templates/index.html
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    filename = secure_filename(file.filename)
    try:
        if filename.endswith('.csv'):
            df = pd.read_csv(file)
        elif filename.endswith(('.xlsx', '.xls')):
            df = pd.read_excel(file)
        else:
            return jsonify({'error': 'Please upload CSV or Excel file'}), 400
        dataset_id = store_dataset(df)
        preview = df.head(100).fillna('').to_dict(orient='records')
        return jsonify({
            'dataset_id': dataset_id,
            'preview': preview,
            'columns': df.columns.tolist(),
            'rows': len(df),
            'message': 'File uploaded successfully'
        })
    except Exception as e:
        return jsonify({'error': f'Error reading file: {str(e)}'}), 500

@app.route('/clean', methods=['POST'])
def clean_data():
    data = request.json
    dataset_id = data.get('dataset_id')
    if dataset_id not in datasets:
        return jsonify({'error': 'Dataset not found'}), 404
    df = get_dataset(dataset_id).copy()
    if data.get('missing_action'):
        df = handle_missing_values(df, data['missing_action'], data.get('fill_value'))
    if data.get('remove_duplicates'):
        df = remove_duplicate_records(df)
    if data.get('fix_formats'):
        df = fix_inconsistent_formats(df)
    if data.get('normalize_text'):
        df = normalize_text_values(df)
    new_id = store_dataset(df)
    preview = df.head(100).fillna('').to_dict(orient='records')
    return jsonify({
        'dataset_id': new_id,
        'preview': preview,
        'columns': df.columns.tolist(),
        'rows': len(df),
        'message': 'Cleaning applied successfully'
    })

@app.route('/merge', methods=['POST'])
def merge_datasets():
    data = request.json
    left_id = data.get('left_id')
    right_id = data.get('right_id')
    join_key = data.get('join_key')
    if left_id not in datasets or right_id not in datasets:
        return jsonify({'error': 'One or both datasets not found'}), 404
    left_df = get_dataset(left_id).copy()
    right_df = get_dataset(right_id).copy()
    if join_key not in left_df.columns:
        return jsonify({'error': f"Join key '{join_key}' not found in left dataset"}), 400
    if join_key not in right_df.columns:
        return jsonify({'error': f"Join key '{join_key}' not found in right dataset"}), 400
    try:
        merged_df = pd.merge(left_df, right_df, on=join_key, how='inner')
        if merged_df.empty:
            return jsonify({'error': 'Merge resulted in empty dataset. No matching keys found.'}), 400
        new_id = store_dataset(merged_df)
        preview = merged_df.head(100).fillna('').to_dict(orient='records')
        return jsonify({
            'dataset_id': new_id,
            'preview': preview,
            'columns': merged_df.columns.tolist(),
            'rows': len(merged_df),
            'message': f'Datasets merged successfully using key: {join_key}'
        })
    except Exception as e:
        return jsonify({'error': f'Merge error: {str(e)}'}), 500

@app.route('/union', methods=['POST'])
def union_datasets():
    data = request.json
    left_id = data.get('left_id')
    right_id = data.get('right_id')
    if left_id not in datasets or right_id not in datasets:
        return jsonify({'error': 'One or both datasets not found'}), 404
    left_df = get_dataset(left_id).copy()
    right_df = get_dataset(right_id).copy()
    try:
        union_df = pd.concat([left_df, right_df], axis=0, ignore_index=True, sort=False)
        new_id = store_dataset(union_df)
        preview = union_df.head(100).fillna('').to_dict(orient='records')
        return jsonify({
            'dataset_id': new_id,
            'preview': preview,
            'columns': union_df.columns.tolist(),
            'rows': len(union_df),
            'message': f'Datasets appended successfully. Total rows: {len(union_df)}'
        })
    except Exception as e:
        return jsonify({'error': f'Union error: {str(e)}'}), 500

@app.route('/download/<dataset_id>', methods=['GET'])
def download_dataset(dataset_id):
    if dataset_id not in datasets:
        return jsonify({'error': 'Dataset not found'}), 404
    df = get_dataset(dataset_id)
    output = io.BytesIO()
    df.to_csv(output, index=False)
    output.seek(0)
    return send_file(
        output,
        mimetype='text/csv',
        as_attachment=True,
        download_name='cleaned_integrated_data.csv'
    )

if __name__ == '__main__':
    print(">>> Starting Flask server...")
    app.run(debug=True, host='0.0.0.0', port=5000, use_reloader=False)