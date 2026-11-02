import pandas as pd
import os
from datetime import datetime

# FloyData Project 001
# Stage 2 - Extract CMS records for the 500 NPPES NPIs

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

for chunk in pd.read_csv(
    cms_file,
    dtype=str,
    usecols=cms_columns,
    chunksize=250000
):
    chunk["NPI"] = chunk["NPI"].str.strip()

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
output_file = os.path.join(output_dir, "CMS_MATCHES_ALL.csv")
cms_matches.to_csv(output_file, index=False)

# Calculate comparison statistics
npis_found = set(cms_matches["NPI"])
npis_not_found = target_npis - npis_found

# Create comparison report
comparison_report = {
    "Metric": [
        "Total Target NPIs",
        "NPIs Found in CMS",
        "NPIs Not Found in CMS",
        "Match Rate (%)",
        "Total CMS Records Matched",
        "Unique CMS Facilities",
        "States Represented",
        "Report Generated"
    ],
    "Value": [
        len(target_npis),
        len(npis_found),
        len(npis_not_found),
        round((len(npis_found) / len(target_npis)) * 100, 2),
        len(cms_matches),
        cms_matches["Facility Name"].nunique(),
        cms_matches["State"].nunique(),
        datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ]
}

report_df = pd.DataFrame(comparison_report)

# Save comparison report
report_file = os.path.join(output_dir, "Comparison_Summary.csv")
report_df.to_csv(report_file, index=False)

# Save NPIs not found for follow-up
if npis_not_found:
    not_found_df = pd.DataFrame(sorted(npis_not_found), columns=["NPI"])
    not_found_file = os.path.join(output_dir, "NPIs_Not_Found.csv")
    not_found_df.to_csv(not_found_file, index=False)

# Print console output
print("=" * 60)
print("CMS/NPPES COMPARISON REPORT")
print("=" * 60)
print(f"\nTarget NPIs: {len(target_npis)}")
print(f"CMS rows found: {len(cms_matches)}")
print(f"Unique NPIs found: {cms_matches['NPI'].nunique()}")
print(f"NPIs not found: {len(npis_not_found)}")
print(f"Match Rate: {round((len(npis_found) / len(target_npis)) * 100, 2)}%")
print(f"\nOutput directory: {output_dir}/")
print(f"  - CMS_MATCHES_ALL.csv")
print(f"  - Comparison_Summary.csv")
if npis_not_found:
    print(f"  - NPIs_Not_Found.csv")
print("=" * 60)
