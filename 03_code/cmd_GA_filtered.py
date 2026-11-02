import pandas as pd
import os
from datetime import datetime
import sys

# Install required package
os.system(f"{sys.executable} -m pip install openpyxl")

# FloyData Project 001
# Stage 2 - Extract CMS records for the 500 NPPES NPIs (GA ONLY)

nppes_file = "../02_Working Data/NPPES500.csv"
cms_file = "../01_Raw Data/DAC_NationalDownloadableFile.csv"

# Load FloyData's 500-provider sample
sample = pd.read_csv(
    nppes_file,
    dtype={"NPI": str}
)

target_npis = set(
    sample["NPI"]
    .astype(str)
    .str.strip()
)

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

# Target specialties for filtering
target_specialties = {
    "Orthopedic Surgery",
    "Gastroenterology",
    "Otolaryngology",
    "General Surgery",
    "Urology"
}

for chunk in pd.read_csv(
    cms_file,
    dtype=str,
    usecols=cms_columns,
    chunksize=250000
):
    chunk["NPI"] = chunk["NPI"].str.strip()
    
    # Filter to Georgia (GA) only
    chunk = chunk[chunk["State"].str.strip() == "GA"]
    
    # Filter by primary specialty
    chunk = chunk[chunk["pri_spec"].str.strip().isin(target_specialties)]
    
    # Filter out blank facility names (remove NaN, empty strings, and whitespace-only strings)
    chunk = chunk[(chunk["Facility Name"].fillna("").str.strip() != "")]

    found = chunk[
        chunk["NPI"].isin(target_npis)
    ]

    if not found.empty:
        matches.append(found)

cms_matches = pd.concat(matches, ignore_index=True)

# Create output directory if it doesn't exist
output_dir = "CMS_NPPES Comparison"
os.makedirs(output_dir, exist_ok=True)

# Save the matched data
output_file = os.path.join(output_dir, "CMS_MATCHES_ALL_GA.xlsx")
cms_matches.to_excel(
    output_file,
    sheet_name="CMS_MATCHES_ALL",
    index=False
)

# Calculate comparison statistics
npis_found = set(cms_matches["NPI"])
npis_not_found = target_npis - npis_found

# Create comparison report
comparison_report = {
    "Total Target NPIs": [len(target_npis)],
    "NPIs Found in CMS (GA)": [len(npis_found)],
    "NPIs Not Found in CMS (GA)": [len(npis_not_found)],
    "Match Rate (%)": [round((len(npis_found) / len(target_npis)) * 100, 2)],
    "Total CMS Records Matched (GA)": [len(cms_matches)],
    "Unique CMS Facilities (GA)": [cms_matches["Facility Name"].nunique()],
    "States Represented": [cms_matches["State"].nunique()],
    "Report Generated": [datetime.now().strftime("%Y-%m-%d %H:%M:%S")]
}

report_df = pd.DataFrame(comparison_report).T
report_df.columns = ["Value"]

# Save comparison report
report_file = os.path.join(output_dir, "Comparison_Summary_GA-2.xlsx")
report_df.to_excel(report_file)

# Save NPIs not found for follow-up
if npis_not_found:
    not_found_df = pd.DataFrame(sorted(list(npis_not_found)), columns=["NPI"])
    not_found_file = os.path.join(output_dir, "NPIs_Not_Found_GA.xlsx")
    not_found_df.to_excel(not_found_file, index=False)

# Print console output
print("=" * 60)
print("CMS/NPPES COMPARISON REPORT (GEORGIA ONLY)")
print("=" * 60)
print(f"\nTarget NPIs: {len(target_npis)}")
print(f"CMS rows found (GA): {len(cms_matches)}")
print(f"Unique NPIs found (GA): {cms_matches['NPI'].nunique()}")
print(f"NPIs not found in GA: {len(npis_not_found)}")
print(f"Match Rate (GA): {round((len(npis_found) / len(target_npis)) * 100, 2)}%")
print(f"\nOutput directory: {output_dir}/")
print(f"  - CMS_MATCHES_ALL_GA.xlsx")
print(f"  - Comparison_Summary_GA.xlsx")
if npis_not_found:
    print(f"  - NPIs_Not_Found_GA.xlsx")
print("=" * 60)
