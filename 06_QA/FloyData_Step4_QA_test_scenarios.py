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
        print(f"  ✓ Master dataset ({len(df)} records)")
        
        # Sheet 2-4: Existing worksheets (if available)
        if best_matches_df is not None:
            best_matches_df.to_excel(writer, sheet_name="BEST_MATCHES", index=False)
            print(f"  ✓ BEST_MATCHES ({len(best_matches_df)} records)")
        
        if all_scored_candidates_df is not None:
            all_scored_candidates_df.to_excel(writer, sheet_name="ALL_SCORED_CANDIDATES", index=False)
            print(f"  ✓ ALL_SCORED_CANDIDATES ({len(all_scored_candidates_df)} records)")
        
        if exception_queue_df is not None:
            exception_queue_df.to_excel(writer, sheet_name="EXCEPTION_QUEUE", index=False)
            print(f"  ✓ EXCEPTION_QUEUE ({len(exception_queue_df)} records)")
        
        # Sheet 5: Test Scenarios metadata
        scenarios_df = pd.DataFrame(test_scenarios)
        scenarios_df.to_excel(writer, sheet_name="TEST_SCENARIOS", index=False)
        print(f"  ✓ TEST_SCENARIOS ({len(test_scenarios)} scenarios)")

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

4. Expected Results:
   - Address Completeness test: FAIL (1 affected record)
   - ZIP5 Format test: FAIL (1 affected record)
   - CMS Match test: FAIL (1 affected record)
   - Total affected records across tests: 3
   - QA_ISSUES sheet should show 3 new entries with these NPIs
   - Each issue should be locatable by NPI and Provider Name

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
