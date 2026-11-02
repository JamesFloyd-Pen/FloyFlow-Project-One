import pandas as pd
import os
from datetime import datetime
import sys

# Install required package
os.system(f"{sys.executable} -m pip install openpyxl")

# FloyData Project 001 — Stage 2
# Extract CMS records for 500 NPPES NPIs (NATIONAL - NO STATE FILTER)

# METHODOLOGY:
# NPPES selects our 500 Georgia providers.
# When we search CMS, we search the ENTIRE NATIONAL CMS DATASET for those 500 NPIs.
# 
# A Georgia NPPES provider could have:
#   - Georgia CMS location
#   - Florida CMS location
#   - Alabama CMS location
#   - or perhaps CMS has an out-of-state record but no Georgia record
#
# This is valuable information. FloyData's matching algorithm will later 
# prefer Georgia locations when comparing against the Georgia NPPES location,
# but we capture the full picture first.
#
# DATA QUALITY NOTES FROM STAGE 1 REVIEW:
# - NPPES contains exactly 500 valid, unique providers (100 per specialty)
# - CMS may have multiple enrollments per NPI:
#   * 118 NPIs have exactly 1 CMS record
#   * 143 NPIs have multiple CMS records (up to 11 for one NPI)
# - CMS data quality observations:
#   * 90 CMS rows have no phone number
#   * 23 CMS rows have no facility name
# - Specialty discrepancies exist (e.g., Internal Medicine, Thoracic Surgery)
#   These are flagged for review rather than considered errors

nppes_file = "../02_Working Data/NPPES500.csv"
cms_file = "../01_Raw Data/DAC_NationalDownloadableFile.csv"

# Load FloyData's 500-provider sample
sample = pd.read_csv(
    nppes_file,
    dtype={"NPI": str}
)

# Extract valid NPIs: dropna, strip whitespace, verify numeric and length 10
target_npis = (
    sample["NPI"]
    .dropna()
    .astype(str)
    .str.strip()
)

target_npis = set(
    npi for npi in target_npis
    if npi.isdigit() and len(npi) == 10
)

print(f"DEBUG: Loaded {len(target_npis)} valid target NPIs from NPPES")

cms_columns = [
    "NPI",
    "Ind_enrl_ID",
    "Provider Last Name",
    "Provider First Name",
    "Provider Middle Name",
    "Cred",
    "pri_spec",
    "Facility Name",
    "org_pac_id",
    "adr_ln_1",
    "adr_ln_2",
    "City/Town",
    "State",
    "ZIP Code",
    "Telephone Number",
    "adrs_id"
]

matches = []

for chunk in pd.read_csv(
    cms_file,
    dtype=str,
    usecols=cms_columns,
    chunksize=250000
):
    chunk["NPI"] = chunk["NPI"].str.strip()
    
    # Filter out nulls in Telephone Number and Facility Name
    chunk = chunk[chunk["Telephone Number"].notna()]
    chunk = chunk[chunk["Telephone Number"].str.strip() != ""]
    chunk = chunk[chunk["Facility Name"].notna()]
    chunk = chunk[chunk["Facility Name"].str.strip() != ""]
    
    # Filter out Internal Medicine and Thoracic Surgery
    chunk = chunk[~chunk["pri_spec"].str.strip().isin(["Internal Medicine", "Thoracic Surgery"])]
    
    # NO STATE FILTER - search entire national CMS file

    found = chunk[
        chunk["NPI"].isin(target_npis)
    ]

    if not found.empty:
        matches.append(found)

cms_matches = pd.concat(matches, ignore_index=True) if matches else pd.DataFrame()

# Create output directory if it doesn't exist
output_dir = "CMS_NPPES Comparison"
os.makedirs(output_dir, exist_ok=True)

# Calculate comparison statistics
npis_found = set(cms_matches["NPI"]) if not cms_matches.empty else set()
npis_not_found = target_npis - npis_found

# Count NPIs by frequency
if not cms_matches.empty:
    npi_counts = cms_matches["NPI"].value_counts()
    npis_one_record = (npi_counts == 1).sum()
    npis_multiple_records = (npi_counts > 1).sum()
else:
    npis_one_record = 0
    npis_multiple_records = 0

# Save the matched data
output_file = os.path.join(output_dir, "CMS_MATCHES_NATIONAL.xlsx")
if not cms_matches.empty:
    # Remove existing file if it exists (handles file-already-open issue)
    if os.path.exists(output_file):
        try:
            os.remove(output_file)
        except:
            pass
    cms_matches.to_excel(
        output_file,
        sheet_name="CMS_MATCHES",
        index=False
    )

# Create comparison report
comparison_report = {
    "Total Target NPIs": [len(target_npis)],
    "Unique NPIs Found Anywhere in CMS": [len(npis_found)],
    "Total CMS Rows Found": [len(cms_matches)],
    "NPIs Not Found Anywhere in CMS": [len(npis_not_found)],
    "Number with One CMS Record": [npis_one_record],
    "Number with Multiple CMS Records": [npis_multiple_records],
    "Match Rate (%)": [round((len(npis_found) / len(target_npis)) * 100, 2)] if len(target_npis) > 0 else [0],
    "Report Generated": [datetime.now().strftime("%Y-%m-%d %H:%M:%S")]
}

report_df = pd.DataFrame(comparison_report).T
report_df.columns = ["Value"]

# Save comparison report
report_file = os.path.join(output_dir, "Comparison_Summary_National.xlsx")
# Remove existing file if it exists (handles file-already-open issue)
if os.path.exists(report_file):
    try:
        os.remove(report_file)
    except:
        pass
report_df.to_excel(report_file)

# Save NPIs not found for follow-up
if npis_not_found:
    not_found_df = pd.DataFrame(sorted(list(npis_not_found)), columns=["NPI"])
    not_found_file = os.path.join(output_dir, "NPIs_Not_Found_National.xlsx")
    # Remove existing file if it exists (handles file-already-open issue)
    if os.path.exists(not_found_file):
        try:
            os.remove(not_found_file)
        except:
            pass
    not_found_df.to_excel(not_found_file, index=False)

# Print console output - STAGE 2 FINAL RESULTS
print("=" * 70)
print("CMS/NPPES COMPARISON REPORT (NATIONAL - STAGE 2 COMPLETE)")
print("=" * 70)
print(f"\nTotal Target NPIs — {len(target_npis)}")
print(f"Unique NPIs Found Anywhere in CMS: {len(npis_found)}")
print(f"Total CMS Rows Found: {len(cms_matches)}")
print(f"NPIs Not Found Anywhere in CMS: {len(npis_not_found)}")
print(f"Number with One CMS Record: {npis_one_record}")
print(f"Number with Multiple CMS Records: {npis_multiple_records}")
print(f"Match Rate: {round((len(npis_found) / len(target_npis)) * 100, 2)}%")
print(f"\nOutput directory: {output_dir}/")
print(f"  - CMS_MATCHES_NATIONAL.xlsx")
print(f"  - Comparison_Summary_National.xlsx")
if npis_not_found:
    print(f"  - NPIs_Not_Found_National.xlsx ({len(npis_not_found)} NPIs)")
print("\n" + "=" * 70)
print("STAGE 2 READY FOR VALIDATION")
print("Next: FloyData matching algorithm will prefer GA locations")
print("=" * 70)

