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

# ============================================================================
# EXCEPTION QUEUE CLASSIFICATION SYSTEM
# ============================================================================
#
# The 135 exception records from EXCEPTION_QUEUE are classified based on
# Review Status to provide meaningful, actionable categorization:
#
# CLASSIFICATION CATEGORIES:
# -------------------------
# 1. Exception: Multiple Match Candidates (87 records - 64.4%)
#    - Multiple CMS provider records score within 9 points of each other
#    - Ambiguous which is the correct match - requires manual selection
#    - Typical match score: 25-100 (median: 100)
#    - Review Notes include: score comparison, matching gaps (ZIP, phone, etc.)
#
# 2. Exception: Requires Manual Review (43 records - 32.6%)
#    - Significant gaps in matching criteria prevent confident automated matching
#    - Address mismatch, ZIP code mismatch, phone mismatch
#    - Requires manual verification or override of best match
#    - Typical match score: 50-70 (median: 50)
#    - Review Notes detail specific gaps and address comparisons
#
# 3. Exception: Low Confidence Match (4 records - 3.0%)
#    - Very low confidence score (<50) or geographic mismatch
#    - May have state mismatch (NPPES vs CMS) or name component mismatch
#    - Requires careful review; may need broader search
#    - Typical match score: 25-31 (median: 25)
#    - Review Notes flag confidence issues and mismatches
#
# DATA FLOW:
# ---------
# EXCEPTION_QUEUE (ReconciliationData) 
#    ↓ [Review Status + Review Notes]
#    ↓
# get_exception_details() [maps Review Status → Issue Type]
#    ↓
# QA_ISSUES sheet [Exception Type field + Problem + Current Value]
#    ↓
# QA_REVIEW_LOG sheet [Exception details for reviewer action]
#
# MAPPING:
# --------
# Review Status               → Issue Type
# MULTIPLE_CANDIDATES        → Exception: Multiple Match Candidates
# REVIEW_REQUIRED           → Exception: Requires Manual Review
# LOW_CONFIDENCE            → Exception: Low Confidence Match
#
# ============================================================================

# Load master provider dataset and all reconciliation worksheets
df = pd.read_excel(MASTER_PROVIDER_FILE, sheet_name=0, dtype={"NPI": str, "Practice ZIP5": str})

# Ensure CMS Record Count is object type to allow mixed types (numbers and strings for testing)
df["CMS Record Count"] = df["CMS Record Count"].astype('object')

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
EXCEPTION_LOG_FILE = "./ReconciliationData/ExceptionLog.xlsx"
if os.path.exists(EXCEPTION_LOG_FILE):
    try:
        exceptions_df = pd.read_excel(EXCEPTION_LOG_FILE, dtype={"NPI": str})
        print(f"[INFO] Loaded exception log: {len(exceptions_df)} records")
    except Exception as e:
        print(f"Warning: Could not load exception log: {e}")

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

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


def validate_cms_record_count_agreement(npi, master_cms_count, all_scored_df):
    """
    Compare CMS Record Count from MASTER_PROVIDER_DATASET against actual
    number of rows in ALL_SCORED_CANDIDATES for this NPI.
    
    SAFEGUARD: Treat missing, negative, or nonnumeric CMS record counts as errors.
    Accept legitimate zero counts.
    
    For each provider, verify that the CMS Record Count field:
    1. Is numeric (not missing, not text, not NaN)
    2. Is non-negative (>= 0)
    3. Matches the actual number of candidate records in ALL_SCORED_CANDIDATES
    
    Returns: tuple (is_valid, details_dict)
        is_valid: True if counts match and are valid
        details_dict: {
            'npi': NPI,
            'master_count': CMS Record Count from master dataset,
            'actual_count': Number of rows in ALL_SCORED_CANDIDATES,
            'status': 'MATCH' | 'INVALID_COUNT' | 'MISMATCH' | 'NO_CANDIDATES',
            'issue': Description if error
        }
    """
    result = {
        'npi': npi,
        'master_count': master_cms_count,
        'actual_count': 0,
        'status': 'MATCH',
        'issue': None
    }
    
    # SAFEGUARD 1: Validate CMS Record Count is numeric and non-negative
    # Treat missing, negative, or nonnumeric values as errors
    if pd.isna(master_cms_count):
        result['status'] = 'INVALID_COUNT'
        result['issue'] = "CMS Record Count is missing (null/NaN)"
        return False, result
    
    try:
        cms_count_numeric = float(master_cms_count)
        if cms_count_numeric < 0:
            result['status'] = 'INVALID_COUNT'
            result['issue'] = f"CMS Record Count is negative: {master_cms_count}"
            return False, result
        if cms_count_numeric != int(cms_count_numeric):
            result['status'] = 'INVALID_COUNT'
            result['issue'] = f"CMS Record Count is not an integer: {master_cms_count}"
            return False, result
        master_cms_count = int(cms_count_numeric)
        result['master_count'] = master_cms_count
    except (ValueError, TypeError):
        result['status'] = 'INVALID_COUNT'
        result['issue'] = f"CMS Record Count is nonnumeric: {master_cms_count}"
        return False, result
    
    # If master dataset shows zero CMS records, provider shouldn't be in ALL_SCORED_CANDIDATES
    if master_cms_count == 0:
        result['status'] = 'NO_CANDIDATES'
        if all_scored_df is not None and npi in all_scored_df["NPI"].values:
            candidates = all_scored_df[all_scored_df["NPI"] == npi]
            result['actual_count'] = len(candidates)
            result['status'] = 'MISMATCH'
            result['issue'] = f"Master says 0 CMS records, but found {len(candidates)} in ALL_SCORED_CANDIDATES"
            return False, result
        return True, result
    
    # Provider has CMS records - verify count matches
    if all_scored_df is not None and npi in all_scored_df["NPI"].values:
        candidates = all_scored_df[all_scored_df["NPI"] == npi]
        actual_count = len(candidates)
        result['actual_count'] = actual_count
        
        if actual_count != master_cms_count:
            result['status'] = 'MISMATCH'
            result['issue'] = f"CMS Record Count mismatch: Master={master_cms_count}, Actual={actual_count}"
            return False, result
    else:
        # Provider has CMS records in master but missing from ALL_SCORED_CANDIDATES
        result['actual_count'] = 0
        result['status'] = 'MISMATCH'
        result['issue'] = f"Master says {master_cms_count} CMS records, but NPI missing from ALL_SCORED_CANDIDATES"
        return False, result
    
    return True, result


def validate_rank1_candidate_agreement(npi, best_match_score, best_match_address, 
                                       all_scored_df, best_matches_df, master_cms_count):
    """
    Verify that the rank-1 (best) candidate in ALL_SCORED_CANDIDATES
    agrees with the best match data in BEST_MATCHES sheet.
    
    IMPORTANT: Only run this validation for providers with at least one CMS candidate.
    Providers with zero CMS records should not be validated for rank-1 agreement.
    
    SAFEGUARD: When both CMS addresses are missing, classify as 'UNVERIFIED_ADDRESS'
    (not a validation failure, but needs manual review).
    
    Checks:
    1. Provider has at least one CMS candidate (master_cms_count > 0)
    2. Rank-1 candidate exists for this NPI
    3. Rank-1 score matches Best Match Score from BEST_MATCHES
    4. Rank-1 address matches Best CMS Address from BEST_MATCHES (if available)
    
    Returns: tuple (is_valid, details_dict)
        is_valid: True if rank-1 matches best match data or no CMS candidates
        details_dict: {
            'npi': NPI,
            'has_rank1': Boolean,
            'rank1_score': Rank-1 score (if exists),
            'best_match_score': Score from BEST_MATCHES,
            'score_match': Boolean,
            'rank1_address': Rank-1 address (if exists),
            'best_match_address': Address from BEST_MATCHES,
            'address_match': Boolean (None if data missing),
            'status': 'AGREEMENT' | 'SCORE_MISMATCH' | 'ADDRESS_MISMATCH' | 
                     'ADDRESS_UNVERIFIED' | 'NO_RANK1' | 'NO_BEST_MATCH' | 'NO_CMS_RECORDS',
            'issue': Description if mismatch
        }
    """
    result = {
        'npi': npi,
        'has_rank1': False,
        'rank1_score': None,
        'best_match_score': best_match_score,
        'score_match': False,
        'rank1_address': None,
        'best_match_address': best_match_address,
        'address_match': None,
        'status': 'AGREEMENT',
        'issue': None
    }
    
    # CRITICAL: Skip rank-1 validation if provider has zero CMS records
    if pd.isna(master_cms_count) or master_cms_count <= 0:
        result['status'] = 'NO_CMS_RECORDS'
        result['issue'] = "Provider has no CMS candidates; rank-1 validation not required"
        return True, result  # Return True (not an error) since it's expected
    
    # Check if best match data exists
    if pd.isna(best_match_score):
        result['status'] = 'NO_BEST_MATCH'
        result['issue'] = "Best Match Score is missing or null"
        return False, result
    
    # Find rank-1 candidate in ALL_SCORED_CANDIDATES
    if all_scored_df is None or npi not in all_scored_df["NPI"].values:
        result['status'] = 'NO_RANK1'
        result['issue'] = "NPI not found in ALL_SCORED_CANDIDATES"
        return False, result
    
    candidates = all_scored_df[all_scored_df["NPI"] == npi]
    rank1 = candidates[candidates["Candidate Rank"] == 1]
    
    if len(rank1) == 0:
        result['status'] = 'NO_RANK1'
        result['issue'] = "No rank-1 candidate found in ALL_SCORED_CANDIDATES"
        return False, result
    
    if len(rank1) > 1:
        result['status'] = 'NO_RANK1'
        result['issue'] = f"Multiple rank-1 candidates found ({len(rank1)}), expected exactly 1"
        return False, result
    
    result['has_rank1'] = True
    rank1_row = rank1.iloc[0]
    
    # Compare scores
    rank1_score = rank1_row.get("Score")
    result['rank1_score'] = rank1_score
    
    if pd.notna(rank1_score) and rank1_score != best_match_score:
        result['status'] = 'SCORE_MISMATCH'
        result['score_match'] = False
        result['issue'] = f"Rank-1 score ({rank1_score}) != Best Match Score ({best_match_score})"
        return False, result
    
    result['score_match'] = True if pd.notna(rank1_score) else None
    
    # Compare addresses if available
    # Use correct column name: "CMS Address" in ALL_SCORED_CANDIDATES
    rank1_address = rank1_row.get("CMS Address")
    result['rank1_address'] = rank1_address
    
    # SAFEGUARD: When both CMS addresses are missing, classify as UNVERIFIED (not an error)
    if pd.isna(rank1_address) and pd.isna(best_match_address):
        result['address_match'] = None
        result['status'] = 'ADDRESS_UNVERIFIED'
        result['issue'] = "Both rank-1 and best match CMS addresses are missing; address comparison unverified"
        return False, result  # Return False so it appears in pending reviews without counting as validation failure
    if pd.notna(rank1_address) and pd.notna(best_match_address):
        rank1_addr_str = str(rank1_address).strip().upper()
        best_addr_str = str(best_match_address).strip().upper()
        
        if rank1_addr_str != best_addr_str:
            result['status'] = 'ADDRESS_MISMATCH'
            result['address_match'] = False
            result['issue'] = f"Rank-1 address mismatch: '{rank1_address}' vs '{best_match_address}'"
            return False, result
        
        result['address_match'] = True
    elif pd.isna(rank1_address) or pd.isna(best_match_address):
        result['address_match'] = None
        # Report missing address values when rank-1 candidate is selected
        if pd.isna(rank1_address) and pd.notna(best_match_address):
            result['status'] = 'ADDRESS_MISSING'
            result['issue'] = f"Rank-1 candidate missing CMS Address; Expected Address: '{best_match_address}'"
            return False, result
        elif pd.notna(rank1_address) and pd.isna(best_match_address):
            result['status'] = 'ADDRESS_MISSING'
            result['issue'] = f"Best Match missing Best CMS Address; Rank-1 Address: '{rank1_address}'"
            return False, result
    
    return True, result


def validate_reconciliation_consistency(master_npi, master_cms_count, best_matches_df, all_scored_df, exception_queue_df):
    """
    Validate that NPI data is consistent across all reconciliation worksheets.
    - Providers with zero CMS records should NOT be required in ALL_SCORED_CANDIDATES
    - Being in EXCEPTION_QUEUE is not automatically an error; it's a valid state
    - Compare master CMS Record Count against actual candidate rows with that NPI
    Returns a tuple (is_valid, issues_list)
    """
    issues = []
    
    # SAFEGUARD: Reject validation if CMS count is non-numeric or negative
    # These should have been caught earlier, but check here for defensive programming
    if pd.isna(master_cms_count):
        return True, issues  # Already flagged elsewhere; skip this validation
    
    try:
        cms_count_numeric = float(master_cms_count)
        if cms_count_numeric < 0 or cms_count_numeric != int(cms_count_numeric):
            return True, issues  # Already flagged; skip this validation
        master_cms_count = int(cms_count_numeric)
    except (ValueError, TypeError):
        return True, issues  # Already flagged; skip this validation
    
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
    Maps Review Status to meaningful classification:
    - MULTIPLE_CANDIDATES -> "Exception: Multiple Match Candidates"
    - REVIEW_REQUIRED -> "Exception: Requires Manual Review"  
    - LOW_CONFIDENCE -> "Exception: Low Confidence Match"
    
    This function supports the QA_REVIEW_LOG sheet to ensure consistency
    in exception classification across all reporting outputs.
    
    Args:
        npi: Provider NPI to look up
        exception_queue_df: EXCEPTION_QUEUE dataframe from reconciliation
        
    Returns:
        dict with keys: npi, exception_reason (classified Issue Type),
                       review_notes (diagnostic details), review_status,
                       severity, classification (same as exception_reason),
                       best_match_score, cms_match_count
        or None if NPI not found in exception queue
    """
    if exception_queue_df is None or npi not in exception_queue_df["NPI"].values:
        return None
    
    exc_row = exception_queue_df[exception_queue_df["NPI"] == npi].iloc[0]
    
    # Map Review Status to Issue Type
    review_status = str(exc_row.get("Review Status", "REVIEW_REQUIRED")).strip()
    review_status_to_issue_type = {
        "MULTIPLE_CANDIDATES": "Exception: Multiple Match Candidates",
        "REVIEW_REQUIRED": "Exception: Requires Manual Review",
        "LOW_CONFIDENCE": "Exception: Low Confidence Match"
    }
    issue_type = review_status_to_issue_type.get(review_status, f"Exception: {review_status}")
    
    return {
        "npi": npi,
        "exception_reason": issue_type,
        "review_notes": str(exc_row.get("Review Notes", "")),
        "review_status": review_status,
        "severity": str(exc_row.get("Severity", "MEDIUM")).strip(),
        "classification": issue_type,
        "best_match_score": exc_row.get("Best Match Score", "N/A"),
        "cms_match_count": exc_row.get("CMS Match Count", "N/A")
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
        if npi in all_scored_candidates_df["NPI"].values:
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
    
    # SAFEGUARD: Treat missing, negative, or nonnumeric CMS record counts as VALIDATION FAILURES
    is_cms_count_valid = True
    if pd.isna(cms_record_count):
        qa_issues.append({
            "NPI": npi,
            "Provider Name": row["Provider Name"],
            "Issue Type": "Invalid CMS Record Count",
            "Field": "CMS Record Count",
            "Problem": "MISSING_VALUE",
            "Current Value": "null/NaN",
            "Severity": "HIGH",
            "Specialty": row["Specialty"],
            "Source": "Master Dataset"
        })
        is_cms_count_valid = False
        cms_record_count = 0  # Set to 0 so subsequent checks skip
    else:
        try:
            cms_count_num = float(cms_record_count)
            if cms_count_num < 0:
                qa_issues.append({
                    "NPI": npi,
                    "Provider Name": row["Provider Name"],
                    "Issue Type": "Invalid CMS Record Count",
                    "Field": "CMS Record Count",
                    "Problem": "NEGATIVE_VALUE",
                    "Current Value": str(cms_record_count),
                    "Severity": "HIGH",
                    "Specialty": row["Specialty"],
                    "Source": "Master Dataset"
                })
                is_cms_count_valid = False
                cms_record_count = 0  # Set to 0 so subsequent checks skip
            elif cms_count_num != int(cms_count_num):
                qa_issues.append({
                    "NPI": npi,
                    "Provider Name": row["Provider Name"],
                    "Issue Type": "Invalid CMS Record Count",
                    "Field": "CMS Record Count",
                    "Problem": "NONNUMERIC_VALUE",
                    "Current Value": str(cms_record_count),
                    "Severity": "HIGH",
                    "Specialty": row["Specialty"],
                    "Source": "Master Dataset"
                })
                is_cms_count_valid = False
                cms_record_count = 0  # Set to 0 so subsequent checks skip
            else:
                cms_record_count = int(cms_count_num)
        except (ValueError, TypeError):
            qa_issues.append({
                "NPI": npi,
                "Provider Name": row["Provider Name"],
                "Issue Type": "Invalid CMS Record Count",
                "Field": "CMS Record Count",
                "Problem": "NONNUMERIC_VALUE",
                "Current Value": str(cms_record_count),
                "Severity": "HIGH",
                "Specialty": row["Specialty"],
                "Source": "Master Dataset"
            })
            is_cms_count_valid = False
            cms_record_count = 0  # Set to 0 so subsequent checks skip
    
    # Only check for zero or no match if CMS Record Count is valid
    if is_cms_count_valid:
        if cms_record_count == 0:
            qa_issues.append({
                "NPI": npi,
                "Provider Name": row["Provider Name"],
                "Issue Type": "CMS Match",
                "Field": "CMS Record Count",
                "Problem": "NO_CMS_COVERAGE",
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
    
    # NEW: Validate CMS Record Count agreement
    # Compare CMS Record Count from MASTER_PROVIDER_DATASET against actual
    # number of rows in ALL_SCORED_CANDIDATES for this NPI
    # ONLY validate if CMS record count is valid (not missing, negative, or nonnumeric)
    if is_cms_count_valid and cms_record_count > 0:
        is_valid, details = validate_cms_record_count_agreement(
            npi, cms_record_count, all_scored_candidates_df
        )
        if not is_valid:
            qa_issues.append({
                "NPI": npi,
                "Provider Name": row["Provider Name"],
                "Issue Type": "CMS Record Count Mismatch",
                "Field": "CMS Record Count",
                "Problem": details['issue'],
                "Current Value": f"Master Count: {details['master_count']}, Actual Count: {details['actual_count']}",
                "Severity": "HIGH",
                "Specialty": row["Specialty"],
                "Source": "ALL_SCORED_CANDIDATES Validation"
            })
    
    # NEW: Validate rank-1 candidate agreement with BEST_MATCHES
    # Verify that the rank-1 (best) candidate in ALL_SCORED_CANDIDATES
    # agrees with the best match data from BEST_MATCHES sheet
    # ONLY run this validation for providers with at least one CMS candidate
    # SAFEGUARD: Only validate if CMS record count is valid (not missing, negative, or nonnumeric)
    if is_cms_count_valid and best_matches_df is not None and npi in best_matches_df["NPI"].values:
        best_match_row = best_matches_df[best_matches_df["NPI"] == npi].iloc[0]
        best_match_score = best_match_row.get("Best Match Score")
        best_match_address = best_match_row.get("Best CMS Address")
        
        is_valid, details = validate_rank1_candidate_agreement(
            npi, best_match_score, best_match_address,
            all_scored_candidates_df, best_matches_df, cms_record_count
        )
        
        # Always record ADDRESS_UNVERIFIED as pending review (never a validation failure)
        # Other statuses are validation failures
        if details['status'] == 'ADDRESS_UNVERIFIED':
            qa_issues.append({
                "NPI": npi,
                "Provider Name": row["Provider Name"],
                "Issue Type": "Pending Manual Review: Address Verification Required",
                "Field": "Best Match Selection",
                "Problem": details['issue'],
                "Current Value": f"Rank-1 Score: {details['rank1_score']}, Best Match Score: {details['best_match_score']}",
                "Severity": "MEDIUM",
                "Specialty": row["Specialty"],
                "Source": "BEST_MATCHES Validation"
            })
        elif not is_valid:
            # Other status values are validation failures
            qa_issues.append({
                "NPI": npi,
                "Provider Name": row["Provider Name"],
                "Issue Type": f"Rank-1 Candidate {details['status']}",
                "Field": "Best Match Selection",
                "Problem": details['issue'],
                "Current Value": f"Rank-1 Score: {details['rank1_score']}, Best Match Score: {details['best_match_score']}",
                "Severity": "HIGH",
                "Specialty": row["Specialty"],
                "Source": "BEST_MATCHES Validation"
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

# Carry forward EXCEPTION_QUEUE records as QA issues with proper classification from Review Status
# ============================================================================
# EXCEPTION CLASSIFICATION LOGIC
# ============================================================================
# Each exception record is classified based on Review Status field from EXCEPTION_QUEUE,
# which provides diagnostic information about why the record needs manual review.
#
# The Review Notes field (populated from reconciliation matching algorithm) contains
# structured diagnostic codes that explain the specific matching issue:
# - "MULTIPLE CANDIDATES: Top scores within 9 points (X vs Y)" → Multiple Match Candidates
# - "GAPS IN MATCHES: ZIP, Phone; ADDRESS NO MATCH" → Requires Manual Review
# - "LOW CONFIDENCE SCORE: X; NAME MISMATCH" → Low Confidence Match
#
# This mapping transforms:
#   Review Status (technical/internal code) → Issue Type (action-oriented classification)
#
# Fields populated in QA_ISSUES:
# - Issue Type: Classified exception category
# - Problem: Full Review Notes with diagnostic details
# - Current Value: "Status: {Review Status} | Score: {Match Score} | CMS Records: {Count}"
# - Severity: Inherited from EXCEPTION_QUEUE or defaulted to MEDIUM
#
# This provides reviewers with:
# 1. Clear categorization (what type of issue)
# 2. Detailed diagnostics (why it's an issue)
# 3. Match metrics (confidence level)
# 4. Action guidance (implicit from category)
# ============================================================================
if exception_queue_df is not None and len(exception_queue_df) > 0:
    # Define mapping from Review Status to Issue Type
    # Review Status values: MULTIPLE_CANDIDATES, REVIEW_REQUIRED, LOW_CONFIDENCE
    review_status_to_issue_type = {
        "MULTIPLE_CANDIDATES": "Exception: Multiple Match Candidates",
        "REVIEW_REQUIRED": "Exception: Requires Manual Review",
        "LOW_CONFIDENCE": "Exception: Low Confidence Match"
    }
    
    for idx, exc_row in exception_queue_df.iterrows():
        npi = exc_row["NPI"]
        master_row = df[df["NPI"] == npi].iloc[0] if npi in df["NPI"].values else None
        
        if master_row is not None:
            # Get Review Status and map to meaningful Issue Type
            review_status = str(exc_row.get("Review Status", "REVIEW_REQUIRED")).strip()
            issue_type = review_status_to_issue_type.get(review_status, f"Exception: {review_status}")
            
            # Extract Review Notes which contain detailed diagnostic information
            # Review Notes contain structured diagnostic codes like:
            # - "MULTIPLE CANDIDATES: Top scores within 9 points (X vs Y); GAPS IN MATCHES: ZIP, Phone; ADDRESS NO MATCH; MULTIPLE CANDIDATES WITHIN 9 POINTS: 2 CMS records"
            # - "GAPS IN MATCHES: ZIP, Phone; ADDRESS NO MATCH: Addresses do not match"
            # - "LOW CONFIDENCE SCORE: 31; NAME MISMATCH: Only one name component matches; GAPS IN MATCHES: ZIP, Phone; ADDRESS NO MATCH"
            review_notes = str(exc_row.get("Review Notes", "")).strip()
            
            # Build comprehensive problem description from review notes
            # This provides reviewers with the matching algorithm's diagnostics
            problem_description = review_notes if review_notes else f"Status: {review_status}"
            
            # Build current value with match quality metrics for quick reference
            # Reviewers can see match confidence level and number of CMS candidates
            best_match_score = exc_row.get("Best Match Score", "N/A")
            cms_match_count = exc_row.get("CMS Match Count", "N/A")
            current_value = f"Status: {review_status} | Score: {best_match_score} | CMS Records: {cms_match_count}"
            
            qa_issues.append({
                "NPI": npi,
                "Provider Name": master_row.get("Provider Name", "Unknown"),
                "Issue Type": issue_type,
                "Field": "Exception Queue",
                "Problem": problem_description,
                "Current Value": current_value,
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

# Verify specialty names match the five required surgical specialties
invalid_specialties = set(specialty_counts.index) - set(expected_specialties)
has_all_expected = set(expected_specialties).issubset(set(specialty_counts.index))
has_exactly_5 = len(specialty_counts) == 5
all_equal_100 = (specialty_counts == 100).all()

test_1b_status = "PASS" if (all_equal_100 and has_all_expected and has_exactly_5 and len(invalid_specialties) == 0) else "FAIL"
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

# Test 8a: CMS Record Count Validity (Validation Failure - MISSING, NEGATIVE, or NONNUMERIC)
# CORRECTION 3: This validates count format; also compare with actual candidates when count is zero
invalid_cms_counts = []
for idx, row in df.iterrows():
    npi = row["NPI"]
    cms_count = row.get("CMS Record Count", None)
    
    # Check for missing values
    if pd.isna(cms_count):
        invalid_cms_counts.append(npi)
        # Record the failure in QA_ISSUES
        qa_issues.append({
            "NPI": npi,
            "Provider Name": row["Provider Name"],
            "Issue Type": "Invalid CMS Record Count",
            "Field": "CMS Record Count",
            "Problem": "CMS Record Count is missing (null/NaN)",
            "Current Value": "Missing",
            "Severity": "MEDIUM",
            "Specialty": row["Specialty"],
            "Source": "Master Dataset Validation"
        })
        continue
    
    # Check for numeric and non-negative
    try:
        cms_count_num = float(cms_count)
        if cms_count_num < 0:
            invalid_cms_counts.append(npi)
            qa_issues.append({
                "NPI": npi,
                "Provider Name": row["Provider Name"],
                "Issue Type": "Invalid CMS Record Count",
                "Field": "CMS Record Count",
                "Problem": f"CMS Record Count is negative: {cms_count}",
                "Current Value": str(cms_count),
                "Severity": "MEDIUM",
                "Specialty": row["Specialty"],
                "Source": "Master Dataset Validation"
            })
        elif cms_count_num != int(cms_count_num):
            invalid_cms_counts.append(npi)
            qa_issues.append({
                "NPI": npi,
                "Provider Name": row["Provider Name"],
                "Issue Type": "Invalid CMS Record Count",
                "Field": "CMS Record Count",
                "Problem": f"CMS Record Count is not an integer: {cms_count}",
                "Current Value": str(cms_count),
                "Severity": "MEDIUM",
                "Specialty": row["Specialty"],
                "Source": "Master Dataset Validation"
            })
        elif cms_count_num == 0 and all_scored_candidates_df is not None:
            # CORRECTION 3: When master count is zero, verify no candidates exist for this NPI
            if npi in all_scored_candidates_df["NPI"].values:
                candidates = all_scored_candidates_df[all_scored_candidates_df["NPI"] == npi]
                actual_count = len(candidates)
                qa_issues.append({
                    "NPI": npi,
                    "Provider Name": row["Provider Name"],
                    "Issue Type": "CMS Record Count Mismatch",
                    "Field": "CMS Record Count",
                    "Problem": f"Master shows 0 CMS records but found {actual_count} candidates in ALL_SCORED_CANDIDATES",
                    "Current Value": f"Master: 0, Actual: {actual_count}",
                    "Severity": "MEDIUM",
                    "Specialty": row["Specialty"],
                    "Source": "Reconciliation Validation"
                })
    except (ValueError, TypeError):
        invalid_cms_counts.append(npi)
        # CORRECTION 3: Record nonnumeric values
        qa_issues.append({
            "NPI": npi,
            "Provider Name": row["Provider Name"],
            "Issue Type": "Invalid CMS Record Count",
            "Field": "CMS Record Count",
            "Problem": f"CMS Record Count is nonnumeric: {cms_count}",
            "Current Value": str(cms_count),
            "Severity": "MEDIUM",
            "Specialty": row["Specialty"],
            "Source": "Master Dataset Validation"
        })

invalid_cms_count_total = len(invalid_cms_counts)
qa_tests.append({
    "Metric": "CMS Record Count Validity (No Missing/Negative/Nonnumeric)",
    "Expected": len(df),
    "Actual": len(df) - invalid_cms_count_total,
    "Status": "PASS" if invalid_cms_count_total == 0 else "FAIL",
    "Affected Records": invalid_cms_count_total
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
    "Metric": "EXCEPTION_QUEUE Integrity (135 expected)",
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

# Test 12b: Exception Queue Classification Coverage - Verify all exceptions are properly classified
# (not "Unclassified")
exception_classification_check = "PASS"
unclassified_exceptions = 0
exception_message = "All exceptions properly classified"

if exception_queue_df is not None and len(exception_queue_df) > 0:
    # Check QA_ISSUES for unclassified exceptions
    unclassified = qa_issues_df[qa_issues_df["Issue Type"] == "Exception: Unclassified"]
    unclassified_exceptions = len(unclassified)
    
    if unclassified_exceptions > 0:
        exception_classification_check = "FAIL"
        exception_message = f"{unclassified_exceptions} exceptions remain unclassified"
    else:
        # Categorize by classification type
        multiple_cand = len(qa_issues_df[qa_issues_df["Issue Type"] == "Exception: Multiple Match Candidates"])
        review_req = len(qa_issues_df[qa_issues_df["Issue Type"] == "Exception: Requires Manual Review"])
        low_conf = len(qa_issues_df[qa_issues_df["Issue Type"] == "Exception: Low Confidence Match"])
        total_classified = multiple_cand + review_req + low_conf
        
        if total_classified == len(exception_queue_df):
            exception_classification_check = "PASS"
            exception_message = f"All {len(exception_queue_df)} exceptions classified: Multiple Candidates ({multiple_cand}), Review Required ({review_req}), Low Confidence ({low_conf})"
        else:
            exception_classification_check = "PARTIAL"
            exception_message = f"Only {total_classified}/{len(exception_queue_df)} exceptions classified"

qa_tests.append({
    "Metric": "Exception Queue Classification Coverage",
    "Expected": "100% classified",
    "Actual": exception_message,
    "Status": exception_classification_check,
    "Affected Records": unclassified_exceptions
})

# SECTION HEADER: Separate validation failures, coverage limitations, and pending reviews
qa_tests.append({"Metric": "", "Expected": "", "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "VALIDATION FAILURES (Critical Issues)", "Expected": "", "Actual": "", "Status": "", "Affected Records": ""})

# Test 13: Address Unverified (Pending Manual Review - Not a failure)
address_unverified = len(qa_issues_df[qa_issues_df["Issue Type"].str.contains("Address Verification Required", case=False, na=False)])
qa_tests.append({
    "Metric": "  Address Comparisons Requiring Manual Review",
    "Expected": "0",
    "Actual": address_unverified,
    "Status": "PENDING_REVIEW" if address_unverified > 0 else "PASS",
    "Affected Records": address_unverified
})

# Blank separator
qa_tests.append({"Metric": "", "Expected": "", "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "COVERAGE LIMITATIONS (Data Availability Issues)", "Expected": "", "Actual": "", "Status": "", "Affected Records": ""})

qa_tests.append({
    "Metric": "  CMS Match Completion (Records with zero CMS candidates)",
    "Expected": "0",
    "Actual": cms_no_match,
    "Status": "COVERAGE_LIMITATION" if cms_no_match > 0 else "PASS",
    "Affected Records": cms_no_match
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
    match_rate = 100 * cms_matched / len(spec_df) if len(spec_df) > 0 else 0
    
    # Calculate actual specialty count instead of hard-coded text
    actual_count = len(spec_df)
    qa_tests.append({
        "Metric": f"  {specialty}",
        "Expected": "100 providers",
        "Actual": f"{actual_count} providers (Matched: {cms_matched}, Unmatched: {cms_unmatched})",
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

# Count test results (excluding headers, blank rows, and specialty stats)
# Include core validation tests that determine pass/fail status
# Separate from coverage limitations and pending reviews
test_results = [t for t in qa_tests if t.get("Metric") in [
    "Provider Count",
    "Provider Count per Specialty",
    "Duplicate NPIs",
    "NPI Check Digit Valid",
    "Practice State is Georgia",
    "Address Completeness",
    "Practice ZIP5 Format",
    "No Missing NPIs",
    "CMS Record Count Validity (No Missing/Negative/Nonnumeric)",
    "BEST_MATCHES Integrity",
    "ALL_SCORED_CANDIDATES Integrity",
    "EXCEPTION_QUEUE Integrity (135 expected)",
    "Reconciliation Consistency Checks",
    "Exception Queue Classification Coverage"
]]

passed_count = len([t for t in test_results if t.get("Status") == "PASS"])
failed_count = len([t for t in test_results if t.get("Status") == "FAIL"])

# Coverage limitations and pending reviews are NOT counted as test failures
coverage_limitations = len([t for t in qa_tests if t.get("Status") == "COVERAGE_LIMITATION"])
pending_reviews = len([t for t in qa_tests if t.get("Status") in ["PENDING", "PENDING_REVIEW"]])
other_warnings = len([t for t in qa_tests if t.get("Status") in ["WARNING", "PARTIAL", "MISSING", "N/A", "EMPTY"]])

qa_tests.append({"Metric": "  Tests Passed", "Expected": passed_count, "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "  Tests Failed", "Expected": failed_count, "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "  Coverage Limitations", "Expected": coverage_limitations, "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "  Pending Manual Reviews", "Expected": pending_reviews, "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "  Other Warnings/Info", "Expected": other_warnings, "Actual": "", "Status": "", "Affected Records": ""})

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

# Add pending manual reviews section to qa_tests
# This must be done after review_log_df is created
qa_tests.append({"Metric": "", "Expected": "", "Actual": "", "Status": "", "Affected Records": ""})
qa_tests.append({"Metric": "PENDING MANUAL REVIEWS", "Expected": "", "Actual": "", "Status": "", "Affected Records": ""})

# CORRECTION 1: Report all 500 provider records awaiting QA decisions
# The 135 reconciliation exceptions are a SUBSET of the 500 providers, not additional
# All providers need QA decisions - both those with and without exceptions
all_providers_awaiting_qa = len(df)  # All 500 providers need QA decisions

# Count records from EXCEPTION_QUEUE (reconciliation exceptions - subset of all providers)
reconciliation_exception_count = len(exception_queue_df) if exception_queue_df is not None else 0

qa_tests.append({
    "Metric": "  500 Provider Records Awaiting QA Decisions",
    "Expected": "0",
    "Actual": all_providers_awaiting_qa,
    "Status": "PENDING" if all_providers_awaiting_qa > 0 else "PASS",
    "Affected Records": all_providers_awaiting_qa
})

qa_tests.append({
    "Metric": "    Of which: 135 Reconciliation Exceptions Requiring Investigation (subset)",
    "Expected": "0",
    "Actual": reconciliation_exception_count,
    "Status": "PENDING" if reconciliation_exception_count > 0 else "PASS",
    "Affected Records": reconciliation_exception_count
})

# NOW create qa_summary_df after PENDING MANUAL REVIEWS section is complete
qa_summary_df = pd.DataFrame(qa_tests)

# ============================================================================
# STEP 4: EXPORT TO EXCEL (5 sheets: Summary, Issues, Review Log, Reconciliation, Exception Queue)
# ============================================================================

output_file = os.path.join(OUTPUT_DIR, f"FloyData_QA_Report_Test_{PROCESSING_DATE}.xlsx")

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

print(f"\n[SUCCESS] QA Report generated: {output_file}")
print(f"\n{'='*80}")
print(f"QA SUMMARY - TEST RESULTS")
print(f"{'='*80}")

# Display key test results
key_tests = qa_summary_df[qa_summary_df["Metric"].isin([
    "Provider Count",
    "Provider Count per Specialty",
    "NPI Check Digit Valid",
    "Address Completeness",
    "Practice ZIP5 Format",
    "BEST_MATCHES Integrity",
    "ALL_SCORED_CANDIDATES Integrity",
    "EXCEPTION_QUEUE Integrity (135 expected)",
    "Reconciliation Consistency Checks"
])]

print(key_tests[["Metric", "Expected", "Actual", "Status"]].to_string(index=False))

print(f"\n{'='*80}")
print(f"ISSUE SUMMARY")
print(f"{'='*80}")
print(f"Total QA Issues Found: {len(qa_issues_df)}")
if exception_queue_df is not None:
    print(f"\nException Queue Entries: {len(exception_queue_df)}")
    print(f"  Review Status Distribution:")
    # Count by Review Status / Issue Type classification
    multiple_cand = len(qa_issues_df[qa_issues_df["Issue Type"] == "Exception: Multiple Match Candidates"])
    review_req = len(qa_issues_df[qa_issues_df["Issue Type"] == "Exception: Requires Manual Review"])
    low_conf = len(qa_issues_df[qa_issues_df["Issue Type"] == "Exception: Low Confidence Match"])
    unclassified = len(qa_issues_df[qa_issues_df["Issue Type"] == "Exception: Unclassified"])
    
    if multiple_cand > 0:
        print(f"    - Multiple Match Candidates: {multiple_cand}")
    if review_req > 0:
        print(f"    - Requires Manual Review: {review_req}")
    if low_conf > 0:
        print(f"    - Low Confidence Match: {low_conf}")
    if unclassified > 0:
        print(f"    - Unclassified (needs attention): {unclassified}")
    
    total_classified = multiple_cand + review_req + low_conf
    if total_classified == len(exception_queue_df):
        print(f"  [PASS] All {len(exception_queue_df)} exceptions are properly classified")
    else:
        print(f"  [WARNING] Classification coverage: {total_classified}/{len(exception_queue_df)}")

print(f"Reconciliation Issues: {len(reconciliation_issues_df)}")
print(f"Records Requiring Review: {len(review_log_df)}")

print(f"\n{'='*80}")
print(f"OUTPUT SUMMARY")
print(f"{'='*80}")
print(f"Report File: {output_file}")
print(f"Output Directory: {OUTPUT_DIR}")
print(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print(f"\nWorksheets Exported:")
print(f"  1. QA_SUMMARY - Main test results and statistics")
print(f"  2. QA_ISSUES - Detailed issue list with locations")
print(f"  3. QA_REVIEW_LOG - Records requiring review (with exception queue integration)")
if len(reconciliation_issues_df) > 0:
    print(f"  4. RECONCILIATION_ISSUES - Cross-worksheet validation results")
if best_matches_df is not None:
    print(f"  5. BEST_MATCHES - Validation results from BEST_MATCHES worksheet")
if all_scored_candidates_df is not None:
    print(f"  6. ALL_SCORED_CANDIDATES - Validation results from ALL_SCORED_CANDIDATES worksheet")
if exception_queue_df is not None:
    print(f"  7. EXCEPTION_QUEUE - {len(exception_queue_df)} reconciliation exceptions with review status preserved")
if exceptions_df is not None:
    print(f"  8. EXCEPTION_LOG - Legacy exception tracking")
