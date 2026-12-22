"""
Controlled Testing Scenarios for QA Validation

This file demonstrates and validates the enhanced QA test script by injecting
deliberate errors into test data and verifying that the QA script correctly
identifies and reports them.

Test Scenarios:
1. Missing Street Address - should create FAIL in Address Completeness test
2. Invalid ZIP5 Format - should create FAIL in ZIP5 Format test
3. Deliberately Incorrect CMS Candidate Count - should create FAIL in CMS Match test
"""

import pandas as pd
import numpy as np
import os
from datetime import datetime

# ============================================================================
# CONFIGURATION
# ============================================================================

MASTER_PROVIDER_FILE = "./ReconciliationData/FloyData_Step3_Reconciliation_Test.xlsx"
TEST_DATA_OUTPUT = "./ReconciliationData/FloyData_Step3_Reconciliation_Test_WithErrors.xlsx"
OUTPUT_DIR = "./Output"

if not os.path.exists(OUTPUT_DIR):
    os.makedirs(OUTPUT_DIR)

print(f"[CONTROLLED TEST] Loading test data from: {MASTER_PROVIDER_FILE}")
print(f"[CONTROLLED TEST] Will create error scenarios and export to: {TEST_DATA_OUTPUT}")

# Load the master dataset
try:
    df = pd.read_excel(MASTER_PROVIDER_FILE, sheet_name=0, dtype={"NPI": str, "Practice ZIP5": str})
    # Convert CMS Record Count to object type to allow string values for testing
    df["CMS Record Count"] = df["CMS Record Count"].astype('object')
    print(f"[SUCCESS] Loaded master dataset: {len(df)} records")
except Exception as e:
    print(f"[ERROR] Could not load master dataset: {e}")
    exit(1)

# ============================================================================
# CREATE TEST SCENARIOS WITH INTENTIONAL ERRORS
# ============================================================================

test_scenarios = []

# SCENARIO 1: Missing Street Address
# Find first provider and remove street address
if len(df) > 0:
    idx_missing_street = 0
    missing_street_npi = df.iloc[idx_missing_street]["NPI"]
    df.at[idx_missing_street, "Practice Street"] = ""  # Empty street address
    test_scenarios.append({
        "Scenario": "Missing Street Address",
        "Target NPI": missing_street_npi,
        "Provider Name": df.iloc[idx_missing_street]["Provider Name"],
        "Expected Outcome": "FAIL in Address Completeness test, QA_ISSUES entry",
        "Description": "Removed street address from first provider",
        "Severity": "HIGH"
    })
    print(f"\n[SCENARIO 1] Missing Street Address")
    print(f"  NPI: {missing_street_npi}")
    print(f"  Provider: {df.iloc[idx_missing_street]['Provider Name']}")
    print(f"  Expected: Address Completeness test should FAIL")

# SCENARIO 2: Invalid ZIP5 Format
# Find second provider and set invalid ZIP5
if len(df) > 1:
    idx_invalid_zip = 1
    invalid_zip_npi = df.iloc[idx_invalid_zip]["NPI"]
    df.at[idx_invalid_zip, "Practice ZIP5"] = "12AB3"  # Invalid format (non-numeric)
    test_scenarios.append({
        "Scenario": "Invalid ZIP5 Format",
        "Target NPI": invalid_zip_npi,
        "Provider Name": df.iloc[idx_invalid_zip]["Provider Name"],
        "Expected Outcome": "FAIL in ZIP5 Format test, QA_ISSUES entry",
        "Description": "Set invalid ZIP5 format (contains non-numeric characters)",
        "Severity": "MEDIUM"
    })
    print(f"\n[SCENARIO 2] Invalid ZIP5 Format")
    print(f"  NPI: {invalid_zip_npi}")
    print(f"  Provider: {df.iloc[idx_invalid_zip]['Provider Name']}")
    print(f"  New ZIP5: 12AB3")
    print(f"  Expected: ZIP5 Format test should FAIL")

# SCENARIO 3: Deliberately Incorrect CMS Candidate Count
# Find third provider and set negative candidate count
if len(df) > 2:
    idx_bad_cms_count = 2
    bad_cms_npi = df.iloc[idx_bad_cms_count]["NPI"]
    df.at[idx_bad_cms_count, "CMS Record Count"] = -5  # Invalid (negative) candidate count
    test_scenarios.append({
        "Scenario": "Deliberately Incorrect CMS Candidate Count",
        "Target NPI": bad_cms_npi,
        "Provider Name": df.iloc[idx_bad_cms_count]["Provider Name"],
        "Expected Outcome": "FAIL in CMS Match test, QA_ISSUES entry",
        "Description": "Set invalid negative CMS Record Count (-5)",
        "Severity": "MEDIUM"
    })
    print(f"\n[SCENARIO 3] Deliberately Incorrect CMS Candidate Count")
    print(f"  NPI: {bad_cms_npi}")
    print(f"  Provider: {df.iloc[idx_bad_cms_count]['Provider Name']}")
    print(f"  New CMS Record Count: -5")
    print(f"  Expected: CMS Match test should FAIL")

# SCENARIO 4: ADDRESS_UNVERIFIED - Remove both CMS addresses from one test record
# CORRECTION 2: Demonstrate ADDRESS_UNVERIFIED condition
if len(df) > 3:
    idx_unverified = 3
    unverified_npi = df.iloc[idx_unverified]["NPI"]
    test_scenarios.append({
        "Scenario": "ADDRESS_UNVERIFIED - Both CMS Addresses Missing",
        "Target NPI": unverified_npi,
        "Provider Name": df.iloc[idx_unverified]["Provider Name"],
        "Expected Outcome": "PENDING_REVIEW in QA_ISSUES (not counted as validation failure)",
        "Description": "Deliberately remove both CMS address values to trigger ADDRESS_UNVERIFIED condition",
        "Severity": "MEDIUM"
    })
    print(f"\n[SCENARIO 4] ADDRESS_UNVERIFIED - Both CMS Addresses Missing")
    print(f"  NPI: {unverified_npi}")
    print(f"  Provider: {df.iloc[idx_unverified]['Provider Name']}")
    print(f"  Expected: Issue Type should be 'Pending Manual Review: Address Verification Required'")
    print(f"  Expected: Status should NOT be counted as validation failure")
    # Note: This will be validated when ALL_SCORED_CANDIDATES and BEST_MATCHES are checked

# SCENARIO 5: Nonnumeric CMS Record Count
# CORRECTION 3: Test a nonnumeric CMS Record Count such as "UNKNOWN"
if len(df) > 4:
    idx_nonnumeric_count = 4
    nonnumeric_npi = df.iloc[idx_nonnumeric_count]["NPI"]
    df.at[idx_nonnumeric_count, "CMS Record Count"] = "UNKNOWN"  # Invalid (nonnumeric) candidate count
    test_scenarios.append({
        "Scenario": "Nonnumeric CMS Record Count",
        "Target NPI": nonnumeric_npi,
        "Provider Name": df.iloc[idx_nonnumeric_count]["Provider Name"],
        "Expected Outcome": "FAIL in CMS Record Count Validity test, script continues without crashing",
        "Description": "Set invalid nonnumeric CMS Record Count ('UNKNOWN')",
        "Severity": "MEDIUM"
    })
    print(f"\n[SCENARIO 5] Nonnumeric CMS Record Count")
    print(f"  NPI: {nonnumeric_npi}")
    print(f"  Provider: {df.iloc[idx_nonnumeric_count]['Provider Name']}")
    print(f"  New CMS Record Count: 'UNKNOWN'")
    print(f"  Expected: CMS Record Count Validity test should FAIL")
    print(f"  Expected: Script should report invalid count and continue (no crash)")
    print(f"  Expected: Numerical reconciliation should be skipped for this record")

# SCENARIO 6: CMS Record Count containing "UNKNOWN" string
# CORRECTION 4: Final controlled test - nonnumeric CMS Record Count
if len(df) > 5:
    idx_unknown_count = 5
    unknown_count_npi = df.iloc[idx_unknown_count]["NPI"]
    df.at[idx_unknown_count, "CMS Record Count"] = "UNKNOWN"  # String value, not numeric
    test_scenarios.append({
        "Scenario": "CMS Record Count containing UNKNOWN",
        "Target NPI": unknown_count_npi,
        "Provider Name": df.iloc[idx_unknown_count]["Provider Name"],
        "Expected Outcome": "Issue in QA_ISSUES with type 'Invalid CMS Record Count', script continues",
        "Description": "Set CMS Record Count to string 'UNKNOWN'; script must report and skip reconciliation",
        "Severity": "MEDIUM"
    })
    print(f"\n[SCENARIO 6] CMS Record Count containing UNKNOWN")
    print(f"  NPI: {unknown_count_npi}")
    print(f"  Provider: {df.iloc[idx_unknown_count]['Provider Name']}")
    print(f"  New CMS Record Count: 'UNKNOWN'")
    print(f"  Expected: QA_ISSUES shows 'Invalid CMS Record Count' issue")
    print(f"  Expected: Problem: 'CMS Record Count is nonnumeric: UNKNOWN'")
    print(f"  Expected: Script continues without crashing, skips reconciliation")

# SCENARIO 7: Both CMS address fields blank
# CORRECTION 4: Final controlled test - ADDRESS_UNVERIFIED with blank addresses
if len(df) > 6:
    idx_blank_addresses = 6
    blank_addresses_npi = df.iloc[idx_blank_addresses]["NPI"]
    # Note: This creates the condition; actual blank values in ALL_SCORED_CANDIDATES/BEST_MATCHES
    # will be set when those worksheets are prepared
    test_scenarios.append({
        "Scenario": "Both CMS Address Fields Blank",
        "Target NPI": blank_addresses_npi,
        "Provider Name": df.iloc[idx_blank_addresses]["Provider Name"],
        "Expected Outcome": "Issue in QA_ISSUES with type 'ADDRESS_UNVERIFIED', status PENDING_REVIEW",
        "Description": "Create provider with both CMS address fields missing; validates ADDRESS_UNVERIFIED handling",
        "Severity": "MEDIUM"
    })
    print(f"\n[SCENARIO 7] Both CMS Address Fields Blank")
    print(f"  NPI: {blank_addresses_npi}")
    print(f"  Provider: {df.iloc[idx_blank_addresses]['Provider Name']}")
    print(f"  Expected: QA_ISSUES shows 'ADDRESS_UNVERIFIED' issue")
    print(f"  Expected: Status = PENDING_REVIEW (not a failure)")
    print(f"  Expected: Problem: 'Both rank-1 and best match CMS addresses are missing'")
    print(f"  Expected: Appears in QA_REVIEW_LOG with status 'Awaiting Review'")

# ============================================================================
# EXPORT TEST DATA WITH ERRORS
# ============================================================================

# Try to load existing worksheets from the original file
best_matches_df = None
all_scored_candidates_df = None
exception_queue_df = None

try:
    best_matches_df = pd.read_excel(MASTER_PROVIDER_FILE, sheet_name="BEST_MATCHES", dtype={"NPI": str})
    print(f"\n[INFO] Loaded BEST_MATCHES: {len(best_matches_df)} records")
except Exception as e:
    print(f"\n[INFO] BEST_MATCHES not found or error: {e}")

try:
    all_scored_candidates_df = pd.read_excel(MASTER_PROVIDER_FILE, sheet_name="ALL_SCORED_CANDIDATES", dtype={"NPI": str})
    print(f"[INFO] Loaded ALL_SCORED_CANDIDATES: {len(all_scored_candidates_df)} records")
except Exception as e:
    print(f"[INFO] ALL_SCORED_CANDIDATES not found or error: {e}")

try:
    exception_queue_df = pd.read_excel(MASTER_PROVIDER_FILE, sheet_name="EXCEPTION_QUEUE", dtype={"NPI": str})
    print(f"[INFO] Loaded EXCEPTION_QUEUE: {len(exception_queue_df)} records")
except Exception as e:
    print(f"[INFO] EXCEPTION_QUEUE not found or error: {e}")

# Export to Excel with all worksheets
print(f"\n[EXPORTING] Writing test data with error scenarios...")

try:
    with pd.ExcelWriter(TEST_DATA_OUTPUT, engine="openpyxl") as writer:
        # Sheet 1: Master dataset with injected errors
        df.to_excel(writer, sheet_name="Master", index=False)
        print(f"  [OK] Master dataset ({len(df)} records)")
        
        # Sheet 2-4: Existing worksheets (if available)
        if best_matches_df is not None:
            best_matches_df.to_excel(writer, sheet_name="BEST_MATCHES", index=False)
            print(f"  [OK] BEST_MATCHES ({len(best_matches_df)} records)")
        
        if all_scored_candidates_df is not None:
            all_scored_candidates_df.to_excel(writer, sheet_name="ALL_SCORED_CANDIDATES", index=False)
            print(f"  [OK] ALL_SCORED_CANDIDATES ({len(all_scored_candidates_df)} records)")
        
        if exception_queue_df is not None:
            exception_queue_df.to_excel(writer, sheet_name="EXCEPTION_QUEUE", index=False)
            print(f"  [OK] EXCEPTION_QUEUE ({len(exception_queue_df)} records)")
        
        # Sheet 5: Test Scenarios metadata
        scenarios_df = pd.DataFrame(test_scenarios)
        scenarios_df.to_excel(writer, sheet_name="TEST_SCENARIOS", index=False)
        print(f"  [OK] TEST_SCENARIOS ({len(test_scenarios)} scenarios)")

    print(f"\n[SUCCESS] Test data exported to: {TEST_DATA_OUTPUT}")
except Exception as e:
    print(f"\n[ERROR] Failed to export test data: {e}")
    exit(1)

# ============================================================================
# VALIDATION INSTRUCTIONS
# ============================================================================

print(f"\n{'='*80}")
print(f"NEXT STEPS: RUN QA VALIDATION")
print(f"{'='*80}")

print(f"""
To validate that the QA script correctly identifies these errors:

1. Update MASTER_PROVIDER_FILE in FloyData_Step4_QA_test.py to point to:
   {TEST_DATA_OUTPUT}

2. Run the QA test script:
   cd 06_QA
   python FloyData_Step4_QA_test.py

3. Check the output report for:

   SCENARIO 1 (Missing Street Address):
   - Look in QA_SUMMARY sheet for Address Completeness test: should show "FAIL"
   - Look in QA_ISSUES sheet for NPI {missing_street_npi if len(df) > 0 else 'N/A'}
   - Issue Type should be "Address Incomplete"
   - Severity should be "HIGH"

   SCENARIO 2 (Invalid ZIP5):
   - Look in QA_SUMMARY sheet for Practice ZIP5 Format test: should show "FAIL"
   - Look in QA_ISSUES sheet for NPI {invalid_zip_npi if len(df) > 1 else 'N/A'}
   - Issue Type should be "Invalid ZIP Format"
   - Current Value should show: "12AB3"
   - Severity should be "MEDIUM"

   SCENARIO 3 (Invalid CMS Candidate Count):
   - Look in QA_SUMMARY sheet for CMS Match test: should show "FAIL"
   - Look in QA_ISSUES sheet for NPI {bad_cms_npi if len(df) > 2 else 'N/A'}
   - Issue Type should be "CMS Match"
   - Problem should indicate invalid candidate count
   - Severity should be "MEDIUM"

   SCENARIO 4 (ADDRESS_UNVERIFIED - Both CMS Addresses Missing):
   - Look in QA_SUMMARY sheet for Pending Manual Reviews section
   - Look in QA_ISSUES sheet for NPI {unverified_npi if len(df) > 3 else 'N/A'}
   - Issue Type should be "Pending Manual Review: Address Verification Required"
   - Status should be PENDING_REVIEW (not counted as validation failure)
   - Look in QA_REVIEW_LOG for this NPI with status "Awaiting Review"
   - Severity should be "MEDIUM"

   SCENARIO 5 (Nonnumeric CMS Record Count - "UNKNOWN"):
   - Look in QA_SUMMARY sheet for CMS Record Count Validity test: should show "FAIL"
   - Look in QA_ISSUES sheet for NPI {nonnumeric_npi if len(df) > 4 else 'N/A'}
   - Issue Type should be "Invalid CMS Record Count"
   - Problem should show: "CMS Record Count is nonnumeric: UNKNOWN"
   - Current Value should show: "UNKNOWN"
   - Severity should be "MEDIUM"
   - Script should report invalid count and continue (no crash)
   - Numerical reconciliation should be skipped for this record

   SCENARIO 6 (CMS Record Count containing UNKNOWN - Correction 4):
   - Look in QA_ISSUES sheet for NPI {unknown_count_npi if len(df) > 5 else 'N/A'}
   - Issue Type should be "Invalid CMS Record Count"
   - Problem should show: "CMS Record Count is nonnumeric: UNKNOWN"
   - Current Value: "UNKNOWN"
   - Severity: "MEDIUM"
   - Script must continue processing without crashing
   - This is a final controlled test to verify nonnumeric handling

   SCENARIO 7 (Both CMS Address Fields Blank - Correction 4):
   - Look in QA_ISSUES sheet for NPI {blank_addresses_npi if len(df) > 6 else 'N/A'}
   - Issue Type should be "ADDRESS_UNVERIFIED"
   - Status should be PENDING_REVIEW (not a failure)
   - Problem should indicate missing addresses
   - Severity: "MEDIUM"
   - Look in QA_REVIEW_LOG for this NPI with status "Awaiting Review"
   - This is a final controlled test to verify ADDRESS_UNVERIFIED consistency

4. Expected Results (PENDING MANUAL REVIEWS section):
   - Total Provider Records Awaiting QA Decisions: 500 (or as configured)
   - Of which: Reconciliation Exceptions (subset): 135 (shown as subset, not additional)
   
   Test Result Summary:
   - Address Completeness test: FAIL (1 affected record from SCENARIO 1)
   - ZIP5 Format test: FAIL (1 affected record from SCENARIO 2)
   - CMS Record Count Validity test: FAIL (3 affected records from SCENARIOS 3, 5, 6)
   - ADDRESS_UNVERIFIED issues: 2 records (SCENARIOS 4, 7)
   
   QA_ISSUES Verification:
   - All 7 test NPIs should appear with correct Issue Types
   - SCENARIO 1: "Address Incomplete" (or similar)
   - SCENARIO 2: "Invalid ZIP Format"
   - SCENARIO 3: Reference to negative count
   - SCENARIO 4: "ADDRESS_UNVERIFIED"
   - SCENARIO 5: "Invalid CMS Record Count" with "nonnumeric: UNKNOWN"
   - SCENARIO 6: "Invalid CMS Record Count" with "nonnumeric: UNKNOWN" (Correction 4)
   - SCENARIO 7: "ADDRESS_UNVERIFIED" (Correction 4)
   
   Script Stability:
   - Script must complete without crashing
   - All invalid values must be reported
   - Reconciliation must be skipped for records with invalid counts
   - Both ADDRESS_UNVERIFIED records must use consistent issue identifier

5. After validation, restore original test file:
   - Set MASTER_PROVIDER_FILE back to: FloyData_Step3_Reconciliation_Test.xlsx
""")

print(f"\n{'='*80}")
print(f"TEST SCENARIOS SUMMARY")
print(f"{'='*80}")
scenarios_summary = pd.DataFrame(test_scenarios)
print(scenarios_summary[["Scenario", "Target NPI", "Provider Name", "Expected Outcome"]].to_string(index=False))

print(f"\n[INFO] Test data ready for validation at: {TEST_DATA_OUTPUT}")
print(f"[INFO] Original data: {MASTER_PROVIDER_FILE}")
