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

# Load master provider dataset and all reconciliation worksheets
df = pd.read_excel(MASTER_PROVIDER_FILE, sheet_name=0, dtype={"NPI": str, "Practice ZIP5": str})

# Load worksheets from reconciliation file
best_matches_df = None
all_scored_candidates_df = None
exception_queue_df = None
exceptions_df = None

try:
    best_matches_df = pd.read_excel(
        MASTER_PROVIDER_FILE,
        sheet_name="BEST_MATCHES",
        dtype={"NPI": str}
    )
    print(f"[INFO] Loaded BEST_MATCHES: {len(best_matches_df)} records")
except Exception as e:
    print(f"Warning: Could not load BEST_MATCHES: {e}")

try:
    all_scored_candidates_df = pd.read_excel(
        MASTER_PROVIDER_FILE,
        sheet_name="ALL_SCORED_CANDIDATES",
        dtype={"NPI": str}
    )
    print(f"[INFO] Loaded ALL_SCORED_CANDIDATES: {len(all_scored_candidates_df)} records")
except Exception as e:
    print(f"Warning: Could not load ALL_SCORED_CANDIDATES: {e}")

try:
    exception_queue_df = pd.read_excel(
        MASTER_PROVIDER_FILE,
        sheet_name="EXCEPTION_QUEUE",
        dtype={"NPI": str}
    )
    print(f"[INFO] Loaded EXCEPTION_QUEUE: {len(exception_queue_df)} reconciliation exceptions")
except Exception as e:
    print(f"Warning: Could not load EXCEPTION_QUEUE: {e}")

# Load exception log if available
EXCEPTION_LOG_FILE = "../04_Exception Queue/ExceptionLog.xlsx"
if os.path.exists(EXCEPTION_LOG_FILE):
    try:
        exceptions_df = pd.read_excel(EXCEPTION_LOG_FILE, dtype={"NPI": str})
        print(f"[INFO] Loaded exception log: {len(exceptions_df)} records")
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


def validate_reconciliation_consistency(master_npi, master_cms_count, best_matches_df, all_scored_df, exception_queue_df):
    """
    Validate that NPI data is consistent across all reconciliation worksheets.
    - Providers with zero CMS records should NOT be required in ALL_SCORED_CANDIDATES
    - Being in EXCEPTION_QUEUE is not automatically an error; it's a valid state
    - Compare master CMS Record Count against actual candidate rows with that NPI
    Returns a tuple (is_valid, issues_list)
    """
    issues = []
    
    # Only validate BEST_MATCHES if provider has CMS candidates
    if best_matches_df is not None and master_cms_count > 0:
        if master_npi not in best_matches_df["NPI"].values:
            issues.append("NPI missing from BEST_MATCHES (has CMS records)")
    
    # Only validate ALL_SCORED_CANDIDATES if provider has CMS candidates
    if all_scored_df is not None and master_cms_count > 0:
        if master_npi not in all_scored_df["NPI"].values:
            issues.append("NPI missing from ALL_SCORED_CANDIDATES (has CMS records)")
        else:
            # Verify candidate count matches master CMS Record Count
            candidates = all_scored_df[all_scored_df["NPI"] == master_npi]
            actual_candidate_count = len(candidates)
            if actual_candidate_count != master_cms_count:
                issues.append(
                    f"CMS Record Count mismatch: Master says {master_cms_count}, "
                    f"ALL_SCORED_CANDIDATES has {actual_candidate_count} records"
                )
    
    # Providers with ZERO CMS records are NOT required in ALL_SCORED_CANDIDATES or BEST_MATCHES
    # Being in EXCEPTION_QUEUE is NOT an error - it's just a different state
    
    return len(issues) == 0, issues


def get_exception_details(npi, exception_queue_df):
    """
    Retrieve exception queue details for an NPI including review notes and status.
    """
    if exception_queue_df is None or npi not in exception_queue_df["NPI"].values:
        return None
    
    exc_row = exception_queue_df[exception_queue_df["NPI"] == npi].iloc[0]
    return {
        "npi": npi,
        "exception_reason": exc_row.get("Exception Reason", "Unknown"),
        "review_notes": exc_row.get("Review Notes", ""),
        "review_status": exc_row.get("Review Status", "Pending"),
        "severity": exc_row.get("Severity", "MEDIUM"),
        "classification": exc_row.get("Classification", "Unclassified")
    }


# ============================================================================
# STEP 0: RECONCILIATION VALIDATION
# ============================================================================

reconciliation_issues = []

if best_matches_df is not None:
    print(f"[VALIDATING] BEST_MATCHES dataset ({len(best_matches_df)} records)...")
    for idx, row in best_matches_df.iterrows():
        npi = row["NPI"]
        # Check if best match NPI exists in master dataset
        if npi not in df["NPI"].values:
            reconciliation_issues.append({
                "NPI": npi,
                "Issue Type": "BEST_MATCHES Orphan",
                "Description": f"NPI in BEST_MATCHES but missing from master provider dataset",
                "Severity": "HIGH",
                "Sheet": "BEST_MATCHES",
                "Resolution": "INVESTIGATE"
            })
        # Validate best match score is populated (use correct column name: "Best Match Score")
        if pd.isna(row.get("Best Match Score")) or row.get("Best Match Score") == "":
            reconciliation_issues.append({
                "NPI": npi,
                "Issue Type": "Missing Best Match Score",
                "Description": f"BEST_MATCHES record lacks a best match score value",
                "Severity": "MEDIUM",
                "Sheet": "BEST_MATCHES",
                "Resolution": "RECALCULATE"
            })
        
        # NEW: Verify that selected candidate (rank 1) agrees with best match
        if npi in all_scored_candidates_df["NPI"].values if all_scored_candidates_df is not None else False:
            candidates = all_scored_candidates_df[all_scored_candidates_df["NPI"] == npi]
            rank_1 = candidates[candidates["Candidate Rank"] == 1]
            if len(rank_1) == 1:
                rank_1_score = rank_1["Score"].iloc[0]
                best_match_score = row.get("Best Match Score")
                if pd.notna(rank_1_score) and pd.notna(best_match_score) and rank_1_score != best_match_score:
                    reconciliation_issues.append({
                        "NPI": npi,
                        "Issue Type": "Rank-1 Candidate Mismatch",
                        "Description": f"First-ranked candidate score ({rank_1_score}) does not match best match score ({best_match_score})",
                        "Severity": "HIGH",
                        "Sheet": "BEST_MATCHES",
                        "Resolution": "INVESTIGATE"
                    })

if all_scored_candidates_df is not None:
    print(f"[VALIDATING] ALL_SCORED_CANDIDATES dataset ({len(all_scored_candidates_df)} records)...")
    candidate_rank_issues = []
    for npi in all_scored_candidates_df["NPI"].unique():
        candidates = all_scored_candidates_df[all_scored_candidates_df["NPI"] == npi]
        # Check candidate count
        if len(candidates) == 0:
            reconciliation_issues.append({
                "NPI": npi,
                "Issue Type": "Zero Candidates",
                "Description": f"NPI has no scored candidates",
                "Severity": "HIGH",
                "Sheet": "ALL_SCORED_CANDIDATES",
                "Resolution": "INVESTIGATE"
            })
        # Validate ranks are sequential
        if "Candidate Rank" in candidates.columns:
            ranks = sorted(candidates["Candidate Rank"].dropna().astype(int).unique())
            expected_ranks = list(range(1, len(candidates) + 1))
            if ranks != expected_ranks:
                reconciliation_issues.append({
                    "NPI": npi,
                    "Issue Type": "Non-Sequential Candidate Ranks",
                    "Description": f"Candidate ranks are not sequential: {ranks} (expected {expected_ranks})",
                    "Severity": "HIGH",
                    "Sheet": "ALL_SCORED_CANDIDATES",
                    "Resolution": "RECALCULATE"
                })
                candidate_rank_issues.append(npi)
            else:
                # Validate that rank 1 candidate exists and is correctly ranked
                rank_1_candidates = candidates[candidates["Candidate Rank"] == 1]
                if len(rank_1_candidates) != 1:
                    reconciliation_issues.append({
                        "NPI": npi,
                        "Issue Type": "Invalid Rank-1 Candidate",
                        "Description": f"Expected exactly 1 rank-1 candidate, found {len(rank_1_candidates)}",
                        "Severity": "HIGH",
                        "Sheet": "ALL_SCORED_CANDIDATES",
                        "Resolution": "RECALCULATE"
                    })

if exception_queue_df is not None and len(exception_queue_df) > 0:
    print(f"[INFO] Processing {len(exception_queue_df)} EXCEPTION_QUEUE records...")
    for idx, row in exception_queue_df.iterrows():
        npi = row["NPI"]
        # Verify exception NPI exists in master dataset
        if npi not in df["NPI"].values:
            reconciliation_issues.append({
                "NPI": npi,
                "Issue Type": "EXCEPTION_QUEUE Orphan",
                "Description": f"NPI in EXCEPTION_QUEUE but missing from master provider dataset",
                "Severity": "HIGH",
                "Sheet": "EXCEPTION_QUEUE",
                "Resolution": "INVESTIGATE"
            })
        # Check review status is captured
        if pd.isna(row.get("Review Status")) or str(row.get("Review Status")).strip() == "":
            reconciliation_issues.append({
                "NPI": npi,
                "Issue Type": "Missing Review Status",
                "Description": f"EXCEPTION_QUEUE record missing review status",
                "Severity": "MEDIUM",
                "Sheet": "EXCEPTION_QUEUE",
                "Resolution": "ASSIGN_REVIEWER"
            })

reconciliation_issues_df = pd.DataFrame(reconciliation_issues) if reconciliation_issues else pd.DataFrame(
    columns=["NPI", "Issue Type", "Description", "Severity", "Sheet", "Resolution"]
)


# ============================================================================
# STEP 1: COLLECT QA ISSUES (Including Extended Testing Scenarios)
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
            "Specialty": row["Specialty"],
            "Source": "Master Dataset"
        })
    
    # Address completeness - ENHANCED: explicitly check for missing street address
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
            "Specialty": row["Specialty"],
            "Source": "Master Dataset"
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
            "Specialty": row["Specialty"],
            "Source": "Master Dataset"
        })
    
    # ZIP5 format - ENHANCED: specifically for invalid ZIP5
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
            "Specialty": row["Specialty"],
            "Source": "Master Dataset"
        })
    
    # CMS match quality - check for missing or zero candidates
    cms_record_count = row.get("CMS Record Count", 0)
    if pd.notna(cms_record_count) and (cms_record_count == 0 or cms_record_count < 0):
        qa_issues.append({
            "NPI": npi,
            "Provider Name": row["Provider Name"],
            "Issue Type": "CMS Match",
            "Field": "CMS Record Count",
            "Problem": f"Invalid CMS candidate count: {cms_record_count}",
            "Current Value": f"Match Score: {row.get('Match Score', 'N/A')}, CMS Records: {cms_record_count}",
            "Severity": "MEDIUM",
            "Specialty": row["Specialty"],
            "Source": "Master Dataset"
        })
    elif pd.notna(row.get("Match Score")) and row["Match Score"] == 0:
        qa_issues.append({
            "NPI": npi,
            "Provider Name": row["Provider Name"],
            "Issue Type": "CMS Match",
            "Field": "Match Score",
            "Problem": "No matching CMS record found",
            "Current Value": f"Match Score: {row['Match Score']}, CMS Records: {row.get('CMS Record Count', 'N/A')}",
            "Severity": "MEDIUM",
            "Specialty": row["Specialty"],
            "Source": "Master Dataset"
        })
    
    # Reconciliation consistency checks
    cms_record_count = row.get("CMS Record Count", 0) if pd.notna(row.get("CMS Record Count")) else 0
    is_consistent, consistency_issues = validate_reconciliation_consistency(
        npi, cms_record_count, best_matches_df, all_scored_candidates_df, exception_queue_df
    )
    if not is_consistent:
        for issue in consistency_issues:
            qa_issues.append({
                "NPI": npi,
                "Provider Name": row["Provider Name"],
                "Issue Type": "Reconciliation Mismatch",
                "Field": "Reconciliation Worksheets",
                "Problem": issue,
                "Current Value": f"See BEST_MATCHES, ALL_SCORED_CANDIDATES, EXCEPTION_QUEUE",
                "Severity": "HIGH" if "mismatch" in issue.lower() else "MEDIUM",
                "Specialty": row["Specialty"],
                "Source": "Reconciliation Validation"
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
        "Specialty": row["Specialty"],
        "Source": "Master Dataset"
    })

# Carry forward EXCEPTION_QUEUE records as QA issues with their review status
if exception_queue_df is not None and len(exception_queue_df) > 0:
    for idx, exc_row in exception_queue_df.iterrows():
        npi = exc_row["NPI"]
        master_row = df[df["NPI"] == npi].iloc[0] if npi in df["NPI"].values else None
        
        if master_row is not None:
            qa_issues.append({
                "NPI": npi,
                "Provider Name": master_row.get("Provider Name", "Unknown"),
                "Issue Type": f"Exception: {exc_row.get('Exception Reason', 'Unclassified')}",
                "Field": "Exception Queue",
                "Problem": f"Classification: {exc_row.get('Classification', 'Pending')} | Status: {exc_row.get('Review Status', 'Pending')}",
                "Current Value": exc_row.get("Review Notes", ""),
                "Severity": exc_row.get("Severity", "MEDIUM"),
                "Specialty": master_row.get("Specialty", "Unknown"),
                "Source": "EXCEPTION_QUEUE"
            })

qa_issues_df = pd.DataFrame(qa_issues) if qa_issues else pd.DataFrame(columns=[
    "NPI", "Provider Name", "Issue Type", "Field", "Problem", "Current Value", "Severity", "Specialty", "Source"
])

print(f"[QA COLLECTION] Found {len(qa_issues)} total issues")
print(f"  - Reconciliation issues: {len(reconciliation_issues_df)}")
if exception_queue_df is not None:
    print(f"  - Exception queue entries: {len(exception_queue_df)}")
print(f"  - Total QA issues: {len(qa_issues_df)}")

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

# Test 1b: Providers per Specialty - ENHANCED: show actual counts for five surgical specialties
specialty_counts = df["Specialty"].value_counts()
expected_specialties = ["Orthopedic Surgery", "Gastroenterology", "General Surgery", "Otolaryngology", "Urology"]
test_1b_status = "PASS" if (specialty_counts == 100).all() and len(specialty_counts) == 5 else "FAIL"
actual_specialty_text = "; ".join([f"{spec}: {count}" for spec, count in specialty_counts.items()])
qa_tests.append({
    "Metric": "Provider Count per Specialty",
    "Expected": "100 each (Orthopedic Surgery, Gastroenterology, General Surgery, Otolaryngology, Urology)",
    "Actual": actual_specialty_text,
    "Status": test_1b_status,
    "Affected Records": 0 if test_1b_status == "PASS" else specialty_counts.shape[0]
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

# Test 9: BEST_MATCHES Integrity - validate worksheet data
best_matches_status = "N/A"
best_matches_count = 0
if best_matches_df is not None:
    best_matches_count = len(best_matches_df)
    # Check all BEST_MATCHES NPIs exist in master dataset
    orphan_best = best_matches_df[~best_matches_df["NPI"].isin(df["NPI"])]
    best_matches_status = "PASS" if len(orphan_best) == 0 else "FAIL"
else:
    best_matches_status = "MISSING"

qa_tests.append({
    "Metric": "BEST_MATCHES Integrity",
    "Expected": len(df),
    "Actual": best_matches_count,
    "Status": best_matches_status,
    "Affected Records": len(orphan_best) if best_matches_df is not None else 0
})

# Test 10: ALL_SCORED_CANDIDATES Integrity
all_scored_status = "N/A"
all_scored_count = 0
if all_scored_candidates_df is not None:
    all_scored_count = len(all_scored_candidates_df)
    # Check all ALL_SCORED_CANDIDATES NPIs exist in master dataset
    orphan_scored = all_scored_candidates_df[~all_scored_candidates_df["NPI"].isin(df["NPI"])]
    all_scored_status = "PASS" if len(orphan_scored) == 0 else "FAIL"
else:
    all_scored_status = "MISSING"

qa_tests.append({
    "Metric": "ALL_SCORED_CANDIDATES Integrity",
    "Expected": len(df),
    "Actual": all_scored_count,
    "Status": all_scored_status,
    "Affected Records": len(orphan_scored) if all_scored_candidates_df is not None else 0
})

# Test 11: EXCEPTION_QUEUE Integrity
exception_queue_status = "N/A"
exception_queue_count = 0
if exception_queue_df is not None:
    exception_queue_count = len(exception_queue_df)
    # Check all EXCEPTION_QUEUE NPIs exist in master dataset
    orphan_exceptions = exception_queue_df[~exception_queue_df["NPI"].isin(df["NPI"])]
    exception_queue_status = "PASS" if len(orphan_exceptions) == 0 else "FAIL"
else:
    exception_queue_status = "EMPTY"

qa_tests.append({
    "Metric": "EXCEPTION_QUEUE Integrity",
    "Expected": "~135",
    "Actual": exception_queue_count,
    "Status": exception_queue_status,
    "Affected Records": len(orphan_exceptions) if exception_queue_df is not None else 0
})

# Test 12: Reconciliation Consistency
qa_tests.append({
    "Metric": "Reconciliation Consistency Checks",
    "Expected": "0 issues",
    "Actual": len(reconciliation_issues_df),
    "Status": "PASS" if len(reconciliation_issues_df) == 0 else "FAIL",
    "Affected Records": len(reconciliation_issues_df)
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

passed_count = len([t for t in qa_tests if t.get("Metric") in [
    "Provider Count",
    "Provider Count per Specialty",
    "Duplicate NPIs",
    "NPI Check Digit Valid",
    "Practice State is Georgia",
    "Address Completeness",
    "Practice ZIP5 Format",
    "No Missing NPIs",
    "CMS Match Completion",
    "BEST_MATCHES Integrity",
    "ALL_SCORED_CANDIDATES Integrity",
    "EXCEPTION_QUEUE Integrity",
    "Reconciliation Consistency Checks"
] and t.get("Status") == "PASS"])

failed_count = len([t for t in qa_tests if t.get("Metric") in [
    "Provider Count",
    "Provider Count per Specialty",
    "Duplicate NPIs",
    "NPI Check Digit Valid",
    "Practice State is Georgia",
    "Address Completeness",
    "Practice ZIP5 Format",
    "No Missing NPIs",
    "CMS Match Completion",
    "BEST_MATCHES Integrity",
    "ALL_SCORED_CANDIDATES Integrity",
    "EXCEPTION_QUEUE Integrity",
    "Reconciliation Consistency Checks"
] and t.get("Status") == "FAIL"])

warning_count = len([t for t in qa_tests if t.get("Metric") in [
    "Provider Count",
    "Provider Count per Specialty",
    "Duplicate NPIs",
    "NPI Check Digit Valid",
    "Practice State is Georgia",
    "Address Completeness",
    "Practice ZIP5 Format",
    "No Missing NPIs",
    "CMS Match Completion",
    "BEST_MATCHES Integrity",
    "ALL_SCORED_CANDIDATES Integrity",
    "EXCEPTION_QUEUE Integrity",
    "Reconciliation Consistency Checks"
] and t.get("Status") in ["WARNING", "COVERAGE_LIMITATION", "MISSING", "N/A", "EMPTY"]])

qa_tests.append({"Metric": "  Tests Passed", "Expected": passed_count, "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "  Tests Failed", "Expected": failed_count, "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "  Tests with Warnings", "Expected": warning_count, "Actual": "", "Status": "", "Affected Records": ""})

qa_summary_df = pd.DataFrame(qa_tests)

# ============================================================================
# STEP 3: BUILD QA_REVIEW_LOG (with Exception Queue Integration)
# ============================================================================

review_log = []

for idx, row in df.iterrows():
    npi = row["NPI"]
    qa_decision = row.get("QA Decision", None)
    reviewer = row.get("Reviewer", None)
    review_date = row.get("Review Date", None)
    resolution_reason = row.get("Resolution Reason", None)
    match_status = row.get("Match Status", "Pending")
    
    # Check if this NPI is in the exception queue
    exception_detail = get_exception_details(npi, exception_queue_df) if exception_queue_df is not None else None
    
    has_issues = len(qa_issues_df[qa_issues_df["NPI"] == npi]) > 0
    needs_review = pd.isna(qa_decision) or pd.isna(reviewer) or exception_detail is not None
    
    if has_issues or needs_review:
        review_entry = {
            "NPI": npi,
            "Provider Name": row["Provider Name"],
            "Specialty": row["Specialty"],
            "Match Status": match_status,
            "Match Score": row.get("Match Score", "N/A"),
            "QA Decision": qa_decision if pd.notna(qa_decision) else "PENDING",
            "Reviewer": reviewer if pd.notna(reviewer) else "UNASSIGNED",
            "Review Date": review_date if pd.notna(review_date) else "Not Reviewed",
            "Resolution Reason": resolution_reason if pd.notna(resolution_reason) else "Awaiting Review",
            "Issue Count": len(qa_issues_df[qa_issues_df["NPI"] == npi]),
            "In Exception Queue": "Yes" if exception_detail is not None else "No",
            "Exception Reason": exception_detail["exception_reason"] if exception_detail else "",
            "Exception Review Status": exception_detail["review_status"] if exception_detail else "",
            "Exception Review Notes": exception_detail["review_notes"] if exception_detail else "",
            "Processing Date": PROCESSING_DATE,
            "NPPES Source Date": row.get("NPPES Source Date", "Unknown"),
            "CMS Source Date": row.get("CMS Source Date", "Unknown")
        }
        review_log.append(review_entry)

review_log_df = pd.DataFrame(review_log) if review_log else pd.DataFrame(columns=[
    "NPI", "Provider Name", "Specialty", "Match Status", "Match Score",
    "QA Decision", "Reviewer", "Review Date", "Resolution Reason",
    "Issue Count", "In Exception Queue", "Exception Reason", "Exception Review Status",
    "Exception Review Notes", "Processing Date", "NPPES Source Date", "CMS Source Date"
])

# ============================================================================
# STEP 4: EXPORT TO EXCEL (5+ sheets: Summary, Issues, Review Log, Reconciliation, Worksheets)
# ============================================================================

output_file = os.path.join(OUTPUT_DIR, f"FloyData_QA_Report_{PROCESSING_DATE}.xlsx")

with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
    # Sheet 1: QA Summary
    qa_summary_df.to_excel(writer, sheet_name="QA_SUMMARY", index=False)
    
    # Sheet 2: QA Issues
    qa_issues_df.to_excel(writer, sheet_name="QA_ISSUES", index=False)
    
    # Sheet 3: Review Log
    review_log_df.to_excel(writer, sheet_name="QA_REVIEW_LOG", index=False)
    
    # Sheet 4: Reconciliation Issues
    if len(reconciliation_issues_df) > 0:
        reconciliation_issues_df.to_excel(writer, sheet_name="RECONCILIATION_ISSUES", index=False)
    
    # Sheet 5: BEST_MATCHES validation
    if best_matches_df is not None:
        best_matches_df.to_excel(writer, sheet_name="BEST_MATCHES", index=False)
    
    # Sheet 6: ALL_SCORED_CANDIDATES validation
    if all_scored_candidates_df is not None:
        all_scored_candidates_df.to_excel(writer, sheet_name="ALL_SCORED_CANDIDATES", index=False)
    
    # Sheet 7: EXCEPTION_QUEUE with review status preserved
    if exception_queue_df is not None and len(exception_queue_df) > 0:
        exception_queue_df.to_excel(writer, sheet_name="EXCEPTION_QUEUE", index=False)
    
    # Sheet 8: Legacy exception log (if available)
    if exceptions_df is not None and len(exceptions_df) > 0:
        exceptions_df.to_excel(writer, sheet_name="EXCEPTION_LOG", index=False)
    review_log_df.to_excel(writer, sheet_name="QA_REVIEW_LOG", index=False)
    if exceptions_df is not None and len(exceptions_df) > 0:
        exceptions_df.to_excel(writer, sheet_name="EXCEPTION_LOG", index=False)

print(f"[SUCCESS] QA Report generated: {output_file}")
print(f"\nQA Summary (Tests):")
print(qa_summary_df[["Metric", "Status", "Affected Records"]].head(9).to_string(index=False))
print(f"\nTotal Issues Found: {len(qa_issues_df)}")
print(f"Records Requiring Review: {len(review_log_df)}")
print(f"\nOutput file: {output_file}")

