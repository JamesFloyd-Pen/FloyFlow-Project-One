import json

# Read the notebook
with open('03_code/Example.ipynb', 'r') as f:
    nb = json.load(f)

# Add new cells
new_cells = [
    {
        'cell_type': 'code',
        'execution_count': None,
        'id': 'import-libraries',
        'metadata': {},
        'outputs': [],
        'source': ['import pandas as pd\n', 'import os']
    },
    {
        'cell_type': 'code',
        'execution_count': None,
        'id': 'verify-file',
        'metadata': {},
        'outputs': [],
        'source': ['# Define the path to the raw data file\n', 'raw_data_path = "../01_Raw Data/npidata_pfile_20050523-20260913.csv"\n', '\n', '# Verify the file exists\n', 'if os.path.exists(raw_data_path):\n', '    print(f"File found: {raw_data_path}")\n', 'else:\n', '    print(f"File not found at: {raw_data_path}")']
    },
    {
        'cell_type': 'code',
        'execution_count': None,
        'id': 'extract-1000-rows',
        'metadata': {},
        'outputs': [],
        'source': ['# Extract the first 1000 rows from the npidata CSV file\n', 'npi_sample = pd.read_csv(raw_data_path, nrows=1000)\n', '\n', 'print(f"Number of rows extracted: {len(npi_sample)}")\n', 'print(f"Number of columns: {len(npi_sample.columns)}")\n', 'print(f"\\nColumn names:")\n', 'print(npi_sample.columns.tolist())']
    },
    {
        'cell_type': 'code',
        'execution_count': None,
        'id': 'display-head',
        'metadata': {},
        'outputs': [],
        'source': ['# Display the first few rows of the extracted data\n', 'print("First 5 rows of extracted data:")\n', 'print(npi_sample.head())']
    },
    {
        'cell_type': 'code',
        'execution_count': None,
        'id': 'data-info',
        'metadata': {},
        'outputs': [],
        'source': ['# Display data types and basic info\n', 'print("Data types and info:")\n', 'print(npi_sample.info())']
    },
    {
        'cell_type': 'code',
        'execution_count': None,
        'id': 'statistics',
        'metadata': {},
        'outputs': [],
        'source': ['# Display basic statistics\n', 'print("\\nBasic statistics:")\n', 'print(npi_sample.describe())']
    },
    {
        'cell_type': 'code',
        'execution_count': None,
        'id': 'save-sample',
        'metadata': {},
        'outputs': [],
        'source': ['# Save the extracted 1000 rows to the working data folder\n', 'output_path = "../02_Working Data/npi_sample_1000.csv"\n', 'npi_sample.to_csv(output_path, index=False)\n', 'print(f"Sample data saved to: {output_path}")']
    }
]

# Add new cells to the notebook
nb['cells'].extend(new_cells)

# Write the notebook back
with open('03_code/Example.ipynb', 'w') as f:
    json.dump(nb, f, indent=1)

print('Notebook updated successfully!')
