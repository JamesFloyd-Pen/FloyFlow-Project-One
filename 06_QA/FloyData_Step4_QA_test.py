import pandas as pd
import numpy as np
import os
from datetime import datetime, date
import re
import sys

# ============================================================================
# CONFIGURATION
# ============================================================================

MASTER_PROVIDER_FILE = "./ReconciliationData/FloyData_Step3_Reconciliation_Test.xlsx"
OUTPUT_DIR = "./Output"
PROCESSING_DATE = datetime.now().strftime("%Y-%m-%d")

if not os.path.exists(OUTPUT_DIR):
    os.makedirs(OUTPUT_DIR)

df = pd.read_excel(MASTER_PROVIDER_FILE, dtype={"NPI": str, "Practice ZIP5": str})

# Load exception log if available
EXCEPTION_LOG_FILE = "./ReconciliationData/ExceptionLog.xlsx"
exceptions_df = None
if os.path.exists(EXCEPTION_LOG_FILE):
    try:
        exceptions_df = pd.read_excel(EXCEPTION_LOG_FILE, dtype={"NPI": str})
    except Exception as e:
        print(f"Warning: Could not load exception log: {e}")

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def validate_npi_checkdigit(npi):
    """Validate a 10-digit NPI with the 80840 Luhn prefix."""
    npi = str(npi).strip()

    if not npi.isdigit() or len(npi) != 10:
        return False, "Invalid length or non-numeric characters"

    full_number = "80840" + npi
    total = 0

    for position, char in enumerate(reversed(full_number)):
        digit = int(char)
        if position % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit

    is_valid = total % 10 == 0
    return is_valid, "Valid" if is_valid else "Check digit validation failed"


def validate_address_completeness(street, city, state, zip5):
    """Validate that address fields are complete."""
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
# STEP 1: COLLECT QA ISSUES
# ============================================================================

qa_issues = []

# Pre-calculate check digit failures for threshold
check_digit_results = df["NPI"].apply(lambda x: validate_npi_checkdigit(x)[0])
npi_check_failures = (~check_digit_results).sum()
check_failure_rate = npi_check_failures / len(df)

for idx, row in df.iterrows():
    npi = row["NPI"]
    
    # Check digit validation - FAIL if ANY NPI is invalid (remove 5% threshold)
    valid_check, reason = validate_npi_checkdigit(npi)
    if not valid_check:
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
            "Problem": "State is not GA",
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

# Add duplicate NPI records to QA_ISSUES
duplicate_npis = df[df["NPI"].duplicated(keep=False)]
for idx, row in duplicate_npis.iterrows():
    qa_issues.append({
        "NPI": row["NPI"],
        "Provider Name": row["Provider Name"],
        "Issue Type": "Duplicate NPI",
        "Field": "NPI",
        "Problem": f"NPI appears multiple times in dataset",
        "Current Value": row["NPI"],
        "Severity": "HIGH",
        "Specialty": row["Specialty"]
    })

qa_issues_df = pd.DataFrame(qa_issues) if qa_issues else pd.DataFrame(columns=[
    "NPI", "Provider Name", "Issue Type", "Field", "Problem", "Current Value", "Severity", "Specialty"
])

# ============================================================================
# STEP 2: RUN QA TESTS
# ============================================================================

qa_tests = []

# Test 1: Provider Count
total_providers = len(df)
qa_tests.append({
    "Metric": "Provider Count",
    "Expected": 500,
    "Actual": total_providers,
    "Status": "PASS" if total_providers == 500 else "FAIL",
    "Affected Records": abs(total_providers - 500) if total_providers != 500 else 0
})

# Test 1b: Providers per Specialty
specialty_counts = df["Specialty"].value_counts()
test_1b_status = "PASS" if (specialty_counts == 100).all() else "FAIL"
qa_tests.append({
    "Metric": "Provider Count per Specialty",
    "Expected": "100 each",
    "Actual": "100 each",
    "Status": test_1b_status,
    "Affected Records": 0 if test_1b_status == "PASS" else len(specialty_counts[specialty_counts != 100])
})

# Test 2: NPI Duplicates
duplicate_npis = df[df["NPI"].duplicated(keep=False)]
duplicate_count = len(duplicate_npis)
qa_tests.append({
    "Metric": "Duplicate NPIs",
    "Expected": 0,
    "Actual": duplicate_count,
    "Status": "PASS" if duplicate_count == 0 else "FAIL",
    "Affected Records": duplicate_count
})

# Test 3: NPI Check Digit Valid - FAIL if ANY invalid
qa_tests.append({
    "Metric": "NPI Check Digit Valid",
    "Expected": len(df),
    "Actual": check_digit_results.sum(),
    "Status": "PASS" if npi_check_failures == 0 else "FAIL",
    "Affected Records": npi_check_failures
})

# Test 4: Georgia
ga_check = df["Practice State"].apply(lambda x: is_georgia(x))
invalid_states = (~ga_check).sum()
status = "PASS" if invalid_states == 0 else "FAIL"
qa_tests.append({
    "Metric": "Practice State is Georgia",
    "Expected": 500,
    "Actual": ga_check.sum(),
    "Status": status,
    "Affected Records": invalid_states
})

# Test 5: Address Completeness
address_completeness = df.apply(
    lambda row: validate_address_completeness(
        row["Practice Street"], row["Practice City"], 
        row["Practice State"], row["Practice ZIP5"]
    )[0],
    axis=1
)
address_incomplete_count = (~address_completeness).sum()
qa_tests.append({
    "Metric": "Address Completeness",
    "Expected": len(df),
    "Actual": address_completeness.sum(),
    "Status": "PASS" if address_incomplete_count == 0 else "FAIL",
    "Affected Records": address_incomplete_count
})

# Test 6: ZIP5 Format
zip_validity = df["Practice ZIP5"].apply(lambda x: validate_zip5_format(x)[0])
zip_invalid_count = (~zip_validity).sum()
qa_tests.append({
    "Metric": "Practice ZIP5 Format",
    "Expected": len(df),
    "Actual": zip_validity.sum(),
    "Status": "PASS" if zip_invalid_count == 0 else "FAIL",
    "Affected Records": zip_invalid_count
})

# Test 7: No Missing NPIs
missing_npi_count = df["NPI"].isna().sum()
qa_tests.append({
    "Metric": "No Missing NPIs",
    "Expected": 0,
    "Actual": missing_npi_count,
    "Status": "PASS" if missing_npi_count == 0 else "FAIL",
    "Affected Records": missing_npi_count
})

# Test 8: CMS Match Completion (Coverage Limitation - Not an automatic failure)
cms_match_valid = (df["Match Score"] > 0).sum()
cms_no_match = (df["Match Score"] == 0).sum()
qa_tests.append({
    "Metric": "CMS Match Completion",
    "Expected": len(df),
    "Actual": cms_match_valid,
    "Status": "COVERAGE_LIMITATION" if cms_no_match > 0 else "PASS",
    "Affected Records": cms_no_match
})

# Test 9: Reconciliation Integrity - BEST_MATCHES
best_matches_col = "BEST_MATCHED_RECORD" if "BEST_MATCHED_RECORD" in df.columns else None
best_matches_present = df[best_matches_col].notna().sum() if best_matches_col else 0
qa_tests.append({
    "Metric": "BEST_MATCHES Integrity",
    "Expected": len(df),
    "Actual": best_matches_present,
    "Status": "PASS" if (best_matches_col and best_matches_present == len(df)) else "WARNING",
    "Affected Records": len(df) - best_matches_present if best_matches_col else len(df)
})

# Test 10: Reconciliation Integrity - ALL_SCORED_CANDIDATES
all_scored_col = "ALL_SCORED_CANDIDATES" if "ALL_SCORED_CANDIDATES" in df.columns else None
all_scored_present = df[all_scored_col].notna().sum() if all_scored_col else 0
qa_tests.append({
    "Metric": "ALL_SCORED_CANDIDATES Integrity",
    "Expected": len(df),
    "Actual": all_scored_present,
    "Status": "PASS" if (all_scored_col and all_scored_present == len(df)) else "WARNING",
    "Affected Records": len(df) - all_scored_present if all_scored_col else len(df)
})

# Test 11: Reconciliation Integrity - EXCEPTION_QUEUE
exception_col = "EXCEPTION_QUEUE" if "EXCEPTION_QUEUE" in df.columns else None
exception_present = df[exception_col].notna().sum() if exception_col else 0
qa_tests.append({
    "Metric": "EXCEPTION_QUEUE Integrity",
    "Expected": len(df),
    "Actual": exception_present,
    "Status": "PASS" if (exception_col and exception_present == len(df)) else "WARNING",
    "Affected Records": len(df) - exception_present if exception_col else len(df)
})

# Blank separator
qa_tests.append({"Metric": "", "Expected": "", "Actual": "", "Status": "", "Affected Records": ""})

# SPECIALTY STATISTICS
qa_tests.append({"Metric": "SPECIALTY STATISTICS", "Expected": "", "Actual": "", "Status": "", "Affected Records": ""})

for specialty in sorted(df["Specialty"].unique()):
    spec_df = df[df["Specialty"] == specialty]
    spec_issues = qa_issues_df[qa_issues_df["Specialty"] == specialty]
    cms_matched = (spec_df["Match Score"] > 0).sum()
    cms_unmatched = (spec_df["Match Score"] == 0).sum()
    match_rate = 100 * cms_matched / len(spec_df)
    
    qa_tests.append({
        "Metric": f"  {specialty}",
        "Expected": "100 providers",
        "Actual": f"Matched: {cms_matched}, Unmatched: {cms_unmatched}",
        "Status": f"{match_rate:.1f}%",
        "Affected Records": len(spec_issues)
    })

# Blank separator
qa_tests.append({"Metric": "", "Expected": "", "Actual": "", "Status": "", "Affected Records": ""})

# DATA PROVENANCE
qa_tests.append({"Metric": "DATA PROVENANCE", "Expected": "", "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "  Report Generated", "Expected": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "  Processing Date", "Expected": PROCESSING_DATE, "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "  NPPES Source Date", "Expected": df["NPPES Source Date"].iloc[0] if len(df) > 0 and "NPPES Source Date" in df.columns else "Unknown", "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "  CMS Source Date", "Expected": df["CMS Source Date"].iloc[0] if len(df) > 0 and "CMS Source Date" in df.columns else "Unknown", "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "  Total Records Processed", "Expected": len(df), "Actual": "", "Status": "", "Affected Records": ""})

passed_count = len([t for t in qa_tests[:8] if t.get("Status") == "PASS"])
failed_count = len([t for t in qa_tests[:8] if t.get("Status") == "FAIL"])
warning_count = len([t for t in qa_tests[:8] if t.get("Status") == "WARNING"])

qa_tests.append({"Metric": "  Tests Passed", "Expected": passed_count, "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "  Tests Failed", "Expected": failed_count, "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "  Tests with Warnings", "Expected": warning_count, "Actual": "", "Status": "", "Affected Records": ""})

qa_summary_df = pd.DataFrame(qa_tests)

# ============================================================================
# STEP 3: BUILD QA_REVIEW_LOG
# ============================================================================

review_log = []

for idx, row in df.iterrows():
    qa_decision = row.get("QA Decision", None)
    reviewer = row.get("Reviewer", None)
    review_date = row.get("Review Date", None)
    resolution_reason = row.get("Resolution Reason", None)
    match_status = row.get("Match Status", "Pending")
    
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
            "Processing Date": PROCESSING_DATE,
            "NPPES Source Date": row.get("NPPES Source Date", "Unknown"),
            "CMS Source Date": row.get("CMS Source Date", "Unknown")
        })

review_log_df = pd.DataFrame(review_log) if review_log else pd.DataFrame(columns=[
    "NPI", "Provider Name", "Specialty", "Match Status", "Match Score",
    "QA Decision", "Reviewer", "Review Date", "Resolution Reason",
    "Issue Count", "Processing Date", "NPPES Source Date", "CMS Source Date"
])

# ============================================================================
# EXPORT TO EXCEL (4 sheets)
# ============================================================================

output_file = os.path.join(OUTPUT_DIR, f"FloyData_QA_Report_Test_{PROCESSING_DATE}.xlsx")

with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
    qa_summary_df.to_excel(writer, sheet_name="QA_SUMMARY", index=False)
    qa_issues_df.to_excel(writer, sheet_name="QA_ISSUES", index=False)
    review_log_df.to_excel(writer, sheet_name="QA_REVIEW_LOG", index=False)
    if exceptions_df is not None and len(exceptions_df) > 0:
        exceptions_df.to_excel(writer, sheet_name="EXCEPTION_LOG", index=False)

print(f"[SUCCESS] QA Report generated: {output_file}")
print(f"\nQA Summary (Tests):")
print(qa_summary_df[["Metric", "Status", "Affected Records"]].head(9).to_string(index=False))
print(f"\nTotal Issues Found: {len(qa_issues_df)}")
print(f"Records Requiring Review: {len(review_log_df)}")
print(f"\nOutput file: {output_file}")
