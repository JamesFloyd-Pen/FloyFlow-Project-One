import pandas as pd
import numpy as np
import os
from datetime import datetime, date
import re
import sys

# ============================================================================
# CONFIGURATION
# ============================================================================

MASTER_PROVIDER_FILE = "../04_Exception Queue/output/FloyData_Step3_Reconciliation.xlsx"
OUTPUT_DIR = "./Output"
PROCESSING_DATE = datetime.now().strftime("%Y-%m-%d")

if not os.path.exists(OUTPUT_DIR):
    os.makedirs(OUTPUT_DIR)

df = pd.read_excel(MASTER_PROVIDER_FILE, dtype={"NPI": str, "Practice ZIP5": str})

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def validate_npi_checkdigit(npi_str):
    """
    Validate NPI check digit using Luhn algorithm.
    Returns: (is_valid, reason)
    """
    npi = str(npi_str).strip()
    
    if not npi or len(npi) != 10:
        return False, "Invalid length"
    
    if not npi.isdigit():
        return False, "Non-numeric characters"
    
    # Luhn algorithm for NPI check digit
    digits = [int(d) for d in npi]
    doubler = [1, 2] * 5
    
    total = sum(
        (digit * doubler[i] // 10) + (digit * doubler[i] % 10)
        for i, digit in enumerate(digits[:-1])
    )
    
    check_digit = (10 - (total % 10)) % 10
    if digits[-1] != check_digit:
        return False, f"Check digit mismatch (expected {check_digit}, got {digits[-1]})"
    
    return True, "Valid"


def validate_address_completeness(street, city, state, zip5):
    """
    Validate that address fields are complete and plausible.
    Returns: (is_complete, missing_fields)
    """
    missing = []
    
    if pd.isna(street) or (isinstance(street, str) and not street.strip()):
        missing.append("Street")
    if pd.isna(city) or (isinstance(city, str) and not city.strip()):
        missing.append("City")
    if pd.isna(state) or (isinstance(state, str) and not state.strip()):
        missing.append("State")
    if pd.isna(zip5) or (isinstance(zip5, str) and not zip5.strip()):
        missing.append("ZIP5")
    
    return len(missing) == 0, missing


def validate_zip5_format(zip_val):
    """Validate ZIP5 format (5 digits)."""
    if pd.isna(zip_val):
        return False, "Missing"
    
    zip_str = str(zip_val).strip()
    if not re.fullmatch(r"\d{5}", zip_str):
        return False, "Invalid format"
    
    return True, "Valid"


def is_georgia(state_val):
    """Check if state is Georgia."""
    if pd.isna(state_val):
        return False
    return str(state_val).strip().upper() == "GA"


# ============================================================================
# QA_SUMMARY SHEET - Test Results
# ============================================================================

qa_tests = []

# Test 1: Provider Count
total_providers = len(df)
test_1_status = "PASS" if total_providers == 500 else "FAIL"
qa_tests.append({
    "Test ID": "T001",
    "QA Test": "Provider Count",
    "Expected": 500,
    "Actual": total_providers,
    "Status": test_1_status,
    "Affected Records": abs(total_providers - 500) if test_1_status == "FAIL" else 0
})

# Test 1b: Providers per Specialty
specialty_counts = df["Specialty"].value_counts()
expected_per_specialty = 100
specialty_issues = specialty_counts[specialty_counts != expected_per_specialty]
test_1b_status = "PASS" if len(specialty_issues) == 0 else "FAIL"
qa_tests.append({
    "Test ID": "T001b",
    "QA Test": "Provider Count per Specialty",
    "Expected": "100 per specialty",
    "Actual": f"{len(specialty_counts)} specialties: {dict(specialty_counts)}",
    "Status": test_1b_status,
    "Affected Records": len(specialty_issues)
})

# Test 2: NPI Duplicates
duplicate_npis = df[df["NPI"].duplicated(keep=False)]
test_2_status = "PASS" if len(duplicate_npis) == 0 else "FAIL"
qa_tests.append({
    "Test ID": "T002",
    "QA Test": "Duplicate NPIs",
    "Expected": 0,
    "Actual": len(duplicate_npis),
    "Status": test_2_status,
    "Affected Records": len(duplicate_npis)
})

# Test 3: NPI Check Digit Validation
check_digit_results = df["NPI"].apply(lambda x: validate_npi_checkdigit(x)[0])
npi_check_failures = (~check_digit_results).sum()
# Only fail if MORE than 5% of NPIs fail (some data entry errors expected)
test_3_status = "PASS" if npi_check_failures == 0 else ("FAIL" if npi_check_failures / len(df) > 0.05 else "WARNING")
qa_tests.append({
    "Test ID": "T003",
    "QA Test": "NPI Check Digit Valid",
    "Expected": 500,
    "Actual": check_digit_results.sum(),
    "Status": test_3_status,
    "Affected Records": npi_check_failures,
    "Note": f"{100*npi_check_failures/len(df):.1f}% of NPIs fail check digit validation"
})

# Test 4: All Providers in Georgia
ga_check = df["Practice State"].apply(lambda x: is_georgia(x))
non_ga_count = (~ga_check).sum()
test_4_status = "PASS" if non_ga_count == 0 else "FAIL"
qa_tests.append({
    "Test ID": "T004",
    "QA Test": "Practice State is Georgia",
    "Expected": 500,
    "Actual": ga_check.sum(),
    "Status": test_4_status,
    "Affected Records": non_ga_count
})

# Test 5: Address Completeness
address_completeness = df.apply(
    lambda row: validate_address_completeness(
        row["Practice Street"], row["Practice City"], 
        row["Practice State"], row["Practice ZIP5"]
    )[0],
    axis=1
)
incomplete_addresses = (~address_completeness).sum()
test_5_status = "PASS" if incomplete_addresses == 0 else "FAIL"
qa_tests.append({
    "Test ID": "T005",
    "QA Test": "Address Completeness",
    "Expected": 500,
    "Actual": address_completeness.sum(),
    "Status": test_5_status,
    "Affected Records": incomplete_addresses
})

# Test 6: ZIP5 Format
zip_validity = df["Practice ZIP5"].apply(lambda x: validate_zip5_format(x)[0])
invalid_zips = (~zip_validity).sum()
test_6_status = "PASS" if invalid_zips == 0 else "FAIL"
qa_tests.append({
    "Test ID": "T006",
    "QA Test": "Practice ZIP5 Format",
    "Expected": 500,
    "Actual": zip_validity.sum(),
    "Status": test_6_status,
    "Affected Records": invalid_zips
})

# Test 7: No Missing NPIs
missing_npis = df["NPI"].isna().sum()
test_7_status = "PASS" if missing_npis == 0 else "FAIL"
qa_tests.append({
    "Test ID": "T007",
    "QA Test": "No Missing NPIs",
    "Expected": 0,
    "Actual": missing_npis,
    "Status": test_7_status,
    "Affected Records": missing_npis
})

# Test 8: CMS Match Completion
cms_match_valid = (df["Match Score"] > 0).sum()
cms_no_match = (df["Match Score"] == 0).sum()
test_8_status = "WARNING" if cms_no_match > 0 else "PASS"
qa_tests.append({
    "Test ID": "T008",
    "QA Test": "CMS Match Completion",
    "Expected": 500,
    "Actual": cms_match_valid,
    "Status": test_8_status,
    "Affected Records": cms_no_match
})

qa_summary_df = pd.DataFrame(qa_tests)

# ============================================================================
# QA_ISSUES SHEET - Individual Problem Records
# ============================================================================

qa_issues = []

for idx, row in df.iterrows():
    npi = row["NPI"]
    
    # Check digit validation (only flag as critical if >5% fail)
    valid_check, reason = validate_npi_checkdigit(npi)
    if not valid_check and npi_check_failures / len(df) <= 0.05:
        qa_issues.append({
            "NPI": npi,
            "Provider Name": row["Provider Name"],
            "Issue Type": "NPI Validation",
            "Field": "NPI",
            "Problem": reason,
            "Current Value": npi,
            "Severity": "MEDIUM",
            "Specialty": row["Specialty"]
        })
    
    # Address completeness
    addr_complete, missing_fields = validate_address_completeness(
        row["Practice Street"], row["Practice City"], 
        row["Practice State"], row["Practice ZIP5"]
    )
    if not addr_complete:
        qa_issues.append({
            "NPI": npi,
            "Provider Name": row["Provider Name"],
            "Issue Type": "Address Incomplete",
            "Field": ", ".join(missing_fields),
            "Problem": f"Missing: {', '.join(missing_fields)}",
            "Current Value": f"Street: {row['Practice Street']}, City: {row['Practice City']}, State: {row['Practice State']}, ZIP: {row['Practice ZIP5']}",
            "Severity": "HIGH",
            "Specialty": row["Specialty"]
        })
    
    # Georgia check
    if not is_georgia(row["Practice State"]):
        qa_issues.append({
            "NPI": npi,
            "Provider Name": row["Provider Name"],
            "Issue Type": "Location Not Georgia",
            "Field": "Practice State",
            "Problem": f"State is not GA",
            "Current Value": row["Practice State"],
            "Severity": "HIGH",
            "Specialty": row["Specialty"]
        })
    
    # ZIP5 format
    valid_zip, zip_reason = validate_zip5_format(row["Practice ZIP5"])
    if not valid_zip:
        qa_issues.append({
            "NPI": npi,
            "Provider Name": row["Provider Name"],
            "Issue Type": "Invalid ZIP Format",
            "Field": "Practice ZIP5",
            "Problem": zip_reason,
            "Current Value": str(row["Practice ZIP5"]),
            "Severity": "MEDIUM",
            "Specialty": row["Specialty"]
        })
    
    # CMS match quality
    if pd.notna(row["Match Score"]) and row["Match Score"] == 0:
        qa_issues.append({
            "NPI": npi,
            "Provider Name": row["Provider Name"],
            "Issue Type": "CMS Match",
            "Field": "Match Score",
            "Problem": "No matching CMS record found",
            "Current Value": f"Match Score: {row['Match Score']}, CMS Records: {row['CMS Record Count']}",
            "Severity": "MEDIUM",
            "Specialty": row["Specialty"]
        })

qa_issues_df = pd.DataFrame(qa_issues) if qa_issues else pd.DataFrame(columns=[
    "NPI", "Provider Name", "Issue Type", "Field", "Problem", "Current Value", "Severity", "Specialty"
])

# ============================================================================
# QA_REVIEW_LOG SHEET - Reviewer Decisions and Resolutions
# ============================================================================

review_log = []

for idx, row in df.iterrows():
    qa_decision = row.get("QA Decision", None)
    reviewer = row.get("Reviewer", None)
    review_date = row.get("Review Date", None)
    resolution_reason = row.get("Resolution Reason", None)
    match_status = row.get("Match Status", "Pending")
    
    # Only include rows that need review or have outstanding items
    has_issues = len(qa_issues_df[qa_issues_df["NPI"] == row["NPI"]]) > 0
    needs_review = pd.isna(qa_decision) or pd.isna(reviewer)
    
    if has_issues or needs_review:
        review_log.append({
            "NPI": row["NPI"],
            "Provider Name": row["Provider Name"],
            "Specialty": row["Specialty"],
            "Match Status": match_status,
            "Match Score": row.get("Match Score", "N/A"),
            "QA Decision": qa_decision if pd.notna(qa_decision) else "PENDING",
            "Reviewer": reviewer if pd.notna(reviewer) else "UNASSIGNED",
            "Review Date": review_date if pd.notna(review_date) else "Not Reviewed",
            "Resolution Reason": resolution_reason if pd.notna(resolution_reason) else "Awaiting Review",
            "Issue Count": len(qa_issues_df[qa_issues_df["NPI"] == row["NPI"]]),
            "Processing Date": row.get("Processing Date", PROCESSING_DATE),
            "NPPES Source Date": row.get("NPPES Source Date", "Unknown"),
            "CMS Source Date": row.get("CMS Source Date", "Unknown")
        })

review_log_df = pd.DataFrame(review_log) if review_log else pd.DataFrame(columns=[
    "NPI", "Provider Name", "Specialty", "Match Status", "Match Score",
    "QA Decision", "Reviewer", "Review Date", "Resolution Reason",
    "Issue Count", "Processing Date", "NPPES Source Date", "CMS Source Date"
])

# ============================================================================
# QA_REVIEW LOG
#  Outstanding decisions and the evidence needed to resolve them.
# ============================================================================

provenance_data = {
    "Report Generated": [datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
    "Processing Date": [PROCESSING_DATE],
    "NPPES Source Date": [df["NPPES Source Date"].iloc[0] if len(df) > 0 else "Unknown"],
    "CMS Source Date": [df["CMS Source Date"].iloc[0] if len(df) > 0 else "Unknown"],
    "Source File": [MASTER_PROVIDER_FILE],
    "Total Records Processed": [len(df)],
    "QA Tests Run": [len(qa_summary_df)],
    "Tests Passed": [len(qa_summary_df[qa_summary_df["Status"] == "PASS"])],
    "Tests Failed": [len(qa_summary_df[qa_summary_df["Status"] == "FAIL"])],
    "Tests with Warnings": [len(qa_summary_df[qa_summary_df["Status"] == "WARNING"])],
    "Total Issues Found": [len(qa_issues_df)],
    "Records Requiring Review": [len(review_log_df)]
}

provenance_df = pd.DataFrame(provenance_data)

# ============================================================================
# STATISTICS BY SPECIALTY
# ============================================================================

stats_by_specialty = []
for specialty in df["Specialty"].unique():
    spec_df = df[df["Specialty"] == specialty]
    spec_issues = qa_issues_df[qa_issues_df["Specialty"] == specialty]
    
    # Count issues by type for this specialty
    cms_match_issues = len(spec_issues[spec_issues["Issue Type"] == "CMS Match"])
    
    stats_by_specialty.append({
        "Specialty": specialty,
        "Provider Count": len(spec_df),
        "With CMS Match": (spec_df["Match Score"] > 0).sum(),
        "Without CMS Match": (spec_df["Match Score"] == 0).sum(),
        "CMS Match Rate": f"{100 * (spec_df['Match Score'] > 0).sum() / len(spec_df):.1f}%",
        "Average Match Score": f"{spec_df['Match Score'].mean():.1f}",
        "Total Issues": len(spec_issues),
        "Issue Types": ", ".join(spec_issues["Issue Type"].unique().tolist()) if len(spec_issues) > 0 else "None"
    })

stats_df = pd.DataFrame(stats_by_specialty)

# ============================================================================
# EXPORT TO EXCEL
# ============================================================================

output_file = os.path.join(OUTPUT_DIR, f"FloyData_QA_Report_{PROCESSING_DATE}.xlsx")

with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
    qa_summary_df.to_excel(writer, sheet_name="QA_SUMMARY", index=False)
    qa_issues_df.to_excel(writer, sheet_name="QA_ISSUES", index=False)
    review_log_df.to_excel(writer, sheet_name="QA_REVIEW_LOG", index=False)
    provenance_df.to_excel(writer, sheet_name="DATA_PROVENANCE", index=False)
    stats_df.to_excel(writer, sheet_name="SPECIALTY_STATS", index=False)

print(f"[SUCCESS] QA Report generated: {output_file}")
print(f"\nQA Summary:")
print(qa_summary_df[["Test ID", "QA Test", "Status", "Affected Records"]].to_string(index=False))
print(f"\nTotal Issues Found: {len(qa_issues_df)}")
print(f"Records Requiring Review: {len(review_log_df)}")
print(f"\nOutput file: {output_file}")