import pandas as pd
import numpy as np
import os
from datetime import datetime, date
import re
import sys

# Install required packages
os.system(f"{sys.executable} -m pip install openpyxl")

# FloyData Project 001 — Stage 3
# Reconciliation: Match each NPPES provider to best CMS record using scoring system

print("=" * 80)
print("STAGE 3: NPPES-CMS RECONCILIATION & SCORING")
print("=" * 80)

# Load source files
nppes_file = "../02_Working Data/NPPES500.csv"
cms_file = "../04_Exception Queue/Nextstep/CMS_MATCHES_NATIONAL.xlsx"

print(f"\nLoading NPPES data from {nppes_file}...")
nppes_data = pd.read_csv(nppes_file, dtype=str)

print(f"Loading CMS matches from {cms_file}...")
cms_matches = pd.read_excel(cms_file, sheet_name="CMS_MATCHES", dtype=str)

print(f"  NPPES records: {len(nppes_data)}")
print(f"  CMS matches: {len(cms_matches)}")

def expand_name_abbreviations(nppes_name, cms_name):
    """
    Normalize abbreviations when comparing names by matching first letters.
    
    If one name has a single-letter token and the other name's corresponding
    token starts with the same letter, treat them as matching abbreviations
    without assuming what the full name is.
    
    Returns: (normalized_nppes_name, normalized_cms_name)
    """
    nppes_normalized = nppes_name
    cms_normalized = cms_name
    
    if not nppes_name or not cms_name:
        return nppes_normalized, cms_normalized
    
    nppes_tokens = nppes_name.split()
    cms_tokens = cms_name.split()
    
    # Compare first tokens: if one is single-letter, match by first letter
    if nppes_tokens and cms_tokens:
        nppes_first = nppes_tokens[0]
        cms_first = cms_tokens[0]
        
        # If one is a single letter and both start with same letter, 
        # use the longer version for comparison
        if len(nppes_first) == 1 and len(cms_first) > 1 and nppes_first == cms_first[0].upper():
            nppes_normalized = cms_first + " " + " ".join(nppes_tokens[1:])
        elif len(cms_first) == 1 and len(nppes_first) > 1 and cms_first == nppes_first[0].upper():
            cms_normalized = nppes_first + " " + " ".join(cms_tokens[1:])
    
    return nppes_normalized, cms_normalized

# ============================================================================
# NORMALIZATION FUNCTIONS
# ============================================================================

def normalize_state(state):
    """Extract state abbreviation (2 chars, uppercase)"""
    if pd.isna(state):
        return ""
    s = str(state).strip().upper()
    return s[:2] if len(s) >= 2 else ""

def normalize_zip(zipcode):
    """Extract first 5 digits of ZIP code"""
    if pd.isna(zipcode):
        return ""
    z = str(zipcode).strip()
    digits = re.sub(r"\D", "", z)
    return digits[:5] if len(digits) >= 5 else digits

def normalize_phone(phone):
    """Extract numbers only from phone"""
    if pd.isna(phone):
        return ""
    p = str(phone).strip()
    digits = re.sub(r"\D", "", p)
    return digits

def normalize_city(city):
    """Uppercase, remove punctuation, normalize spaces"""
    if pd.isna(city):
        return ""
    c = str(city).strip().upper()
    c = re.sub(r"[^\w\s]", "", c)  # Remove punctuation
    c = re.sub(r"\s+", " ", c)  # Normalize spaces
    return c.strip()

def normalize_address(address):
    """Uppercase, standardize street abbreviations, remove punctuation, normalize spaces"""
    if pd.isna(address):
        return ""
    a = str(address).strip().upper()
    
    # Standardize common street abbreviations
    abbrev_map = {
        r"\bST\b": "STREET",
        r"\bAVE\b": "AVENUE",
        r"\bRD\b": "ROAD",
        r"\bDR\b": "DRIVE",
        r"\bLN\b": "LANE",
        r"\bBLVD\b": "BOULEVARD",
        r"\bCT\b": "COURT",
        r"\bCIR\b": "CIRCLE",
        r"\bPKWY\b": "PARKWAY",
        r"\bN\b": "NORTH",
        r"\bS\b": "SOUTH",
        r"\bE\b": "EAST",
        r"\bW\b": "WEST",
        r"\bSTE\b": "SUITE",
        r"\bAPT\b": "APARTMENT",
        r"\bBLDG\b": "BUILDING",
        r"\bFLR\b": "FLOOR",
    }
    for pattern, replacement in abbrev_map.items():
        a = re.sub(pattern, replacement, a)
    
    # Remove common punctuation but preserve word boundaries
    a = re.sub(r"[^\w\s]", "", a)
    
    # Normalize multiple spaces to single space
    a = re.sub(r"\s+", " ", a)
    
    return a.strip()

def normalize_name(name):
    """Uppercase, remove punctuation and credentials, normalize spaces"""
    if pd.isna(name):
        return ""
    n = str(name).strip().upper()
    
    # Remove common credentials (MD, DO, DDS, etc.)
    n = re.sub(r"\b(MD|DO|DDS|DMD|DVM|RN|PA|NP|LP|LCSW|PhD|BS|MS|BA|MA)\b", "", n)
    
    # Remove common suffixes like "Jr", "Sr", "II", "III", etc.
    n = re.sub(r"\b(JR|JUNIOR|SR|SENIOR|II|III|IV|V)\b", "", n)
    
    n = re.sub(r"[^\w\s]", "", n)  # Remove punctuation
    n = re.sub(r"\s+", " ", n)  # Normalize spaces
    return n.strip()

# ============================================================================
# ADD NORMALIZED COLUMNS TO DATAFRAMES
# ============================================================================

print("\nNormalizing NPPES data...")
nppes_data["NPPES_STATE_NORM"] = nppes_data["Business State"].fillna("").apply(normalize_state)
nppes_data["NPPES_ZIP5_NORM"] = nppes_data["Business Zipcode"].fillna("").apply(normalize_zip)
nppes_data["NPPES_CITY_NORM"] = nppes_data["Business City"].fillna("").apply(normalize_city)
nppes_data["NPPES_PHONE_NORM"] = nppes_data["Phone"].fillna("").apply(normalize_phone)
nppes_data["NPPES_ADDRESS_NORM"] = nppes_data["Business Street Address"].fillna("").apply(normalize_address)
nppes_data["NPPES_NAME_NORM"] = nppes_data["Provider Name"].fillna("").apply(normalize_name)

# Ensure NPI is string
nppes_data["NPI"] = nppes_data["NPI"].astype(str).str.strip()

print("Normalizing CMS data...")
cms_matches["NPI"] = cms_matches["NPI"].astype(str).str.strip()
cms_matches["CMS_STATE_NORM"] = cms_matches["State"].fillna("").apply(normalize_state)
cms_matches["CMS_ZIP5_NORM"] = cms_matches["ZIP Code"].fillna("").apply(normalize_zip)
cms_matches["CMS_CITY_NORM"] = cms_matches["City/Town"].fillna("").apply(normalize_city)
cms_matches["CMS_PHONE_NORM"] = cms_matches["Telephone Number"].fillna("").apply(normalize_phone)
cms_matches["CMS_ADDRESS_NORM"] = cms_matches["adr_ln_1"].fillna("").apply(normalize_address)

# Provider name from CMS: Last Name + First Name
cms_matches["CMS_NAME_NORM"] = (
    cms_matches["Provider First Name"].fillna("").astype(str) + " " + 
    cms_matches["Provider Last Name"].fillna("").astype(str)
).apply(normalize_name)

def score_address(nppes_addr, cms_addr):
    """
    Score address agreement as a secondary sorting criterion.
    Returns 0-100, but this is for sorting only, not primary scoring.
    
    - Exact match: 100
    - 3+ tokens overlap: 75
    - 1-2 tokens overlap: 25
    - No overlap: 0
    """
    if not nppes_addr or not cms_addr:
        return 0  # Can't evaluate if either is missing
    
    nppes_tokens = set(nppes_addr.split())
    cms_tokens = set(cms_addr.split())
    
    if not nppes_tokens or not cms_tokens:
        return 0
    
    # Exact match
    if nppes_addr == cms_addr:
        return 100
    
    # Count overlapping tokens
    overlap = len(nppes_tokens & cms_tokens)
    
    if overlap >= 3:
        return 75
    elif overlap >= 1:
        return 25
    else:
        return 0

# ============================================================================
# SCORING FUNCTION
# ============================================================================

def score_match(nppes_row, cms_row):
    """
    Score a CMS record against an NPPES record.
    Returns score 0-100.
    
    Scoring rules:
    - ZIP5 exact match: 30 points
    - State exact match: 25 points
    - City exact match: 20 points
    - Name exact match: 25 points
    
    NPI is the primary provider identity key. Name and location are used to 
    measure agreement/confidence in the match, not to establish identity independently.
    
    Maximum: 100 points (sum of all components)
    """
    score = 0
    
    # ZIP5: 30 points (most reliable location identifier)
    if (nppes_row["NPPES_ZIP5_NORM"] and 
        nppes_row["NPPES_ZIP5_NORM"] == cms_row.get("CMS_ZIP5_NORM", "")):
        score += 30
    
    # State: 25 points
    if (nppes_row["NPPES_STATE_NORM"] and 
        nppes_row["NPPES_STATE_NORM"] == cms_row.get("CMS_STATE_NORM", "")):
        score += 25
    
    # City: 20 points (secondary location match)
    if (nppes_row["NPPES_CITY_NORM"] and 
        nppes_row["NPPES_CITY_NORM"] == cms_row.get("CMS_CITY_NORM", "")):
        score += 20
    
    # Provider name: 0-25 points (agreement measure, not identity key)
    nppes_name = nppes_row.get("NPPES_NAME_NORM", "") if pd.notna(nppes_row.get("NPPES_NAME_NORM", "")) else ""
    cms_name = cms_row.get("CMS_NAME_NORM", "") if pd.notna(cms_row.get("CMS_NAME_NORM", "")) else ""
    if nppes_name and cms_name:
        # Expand abbreviations intelligently before comparing
        nppes_name_expanded, cms_name_expanded = expand_name_abbreviations(nppes_name, cms_name)
        
        # Exact match
        if nppes_name_expanded == cms_name_expanded:
            score += 25
        else:
            # Split both names into tokens
            nppes_tokens = set(str(nppes_name_expanded).split())
            cms_tokens = set(str(cms_name_expanded).split())
            
            # Check if all CMS tokens are in NPPES tokens (full name match)
            if cms_tokens and cms_tokens.issubset(nppes_tokens):
                score += 18
            # Check if at least first and last name tokens match (partial match)
            elif len(nppes_tokens) >= 2 and len(cms_tokens) >= 2:
                nppes_list = str(nppes_name_expanded).split()
                cms_list = str(cms_name_expanded).split()
                first_match = nppes_list[0] == cms_list[0]
                last_match = nppes_list[-1] == cms_list[-1]
                if first_match and last_match:
                    score += 12
                elif first_match or last_match:
                    score += 6
    
    return min(score, 100)  # Cap at 100

# ============================================================================
# SCORE ALL CANDIDATES
# ============================================================================

print("\nScoring all CMS candidates against NPPES records...")

scored_candidates = []
npi_best_match = {}  # Track best match for each NPI

for idx, nppes_row in nppes_data.iterrows():
    npi = nppes_row["NPI"]
    
    # Find all CMS rows for this NPI
    cms_for_npi = cms_matches[cms_matches["NPI"] == npi]
    
    if len(cms_for_npi) == 0:
        # No CMS record for this NPI
        npi_best_match[npi] = {
            "nppes_row": nppes_row,
            "best_cms_row": None,
            "best_score": 0,
            "second_score": 0,
            "all_scores": []
        }
    else:
        # Score each CMS candidate
        candidates = []
        for cms_idx, cms_row in cms_for_npi.iterrows():
            s = score_match(nppes_row, cms_row)
            
            # Calculate address agreement for secondary sorting
            nppes_addr = nppes_row.get("NPPES_ADDRESS_NORM", "") if "NPPES_ADDRESS_NORM" in nppes_row else ""
            cms_addr = cms_row.get("CMS_ADDRESS_NORM", "")
            addr_score = score_address(nppes_addr, cms_addr)
            
            candidates.append({
                "cms_row": cms_row,
                "score": s,
                "addr_score": addr_score,
                "cms_idx": cms_idx
            })
        
        # Sort by primary score (descending), then by address score (descending),
        # then by cms_idx (ascending) as stable tiebreaker for reproducibility
        candidates.sort(key=lambda x: (x["score"], x["addr_score"], -x["cms_idx"]), reverse=True)
        
        # Record scores for output
        for candidate in candidates:
            scored_candidates.append({
                "NPI": npi,
                "Score": candidate["score"],
                "CMS_idx": candidate["cms_idx"],
                "cms_data": candidate["cms_row"],
                "nppes_data": nppes_row,
                "addr_score": candidate["addr_score"]
            })
        
        # Store best and second-best
        best_score = candidates[0]["score"]
        best_addr_score = candidates[0]["addr_score"]
        second_score = candidates[1]["score"] if len(candidates) > 1 else 0
        second_addr_score = candidates[1]["addr_score"] if len(candidates) > 1 else 0
        
        npi_best_match[npi] = {
            "nppes_row": nppes_row,
            "best_cms_row": candidates[0]["cms_row"],
            "best_cms_idx": candidates[0]["cms_idx"],
            "best_score": best_score,
            "best_addr_score": best_addr_score,
            "second_score": second_score,
            "second_addr_score": second_addr_score,
            "all_scores": candidates,
            "cms_count": len(cms_for_npi)
        }

print(f"Scored {len(scored_candidates)} CMS candidates")

# ============================================================================
# ASSIGN REVIEW STATUS
# ============================================================================

def assign_status(best_score, second_score, cms_count, best_addr_score=0, second_addr_score=0):
    """
    Assign review status based on scores.
    
    AUTO_MATCH: best score 80–100, beats second by ≥10 points
               (marked as PENDING QA VERIFICATION until reviewed)
    REVIEW_REQUIRED: best score 50–79
    MULTIPLE_CANDIDATES: top two within 9 points OR genuinely ambiguous locations
    LOW_CONFIDENCE: best score < 50 but CMS records exist
    NO_CMS_RECORD: no CMS record
    
    Note: Address agreement is secondary sorting criterion, not primary decider.
    Genuinely ambiguous locations (poor address discrimination) remain MULTIPLE_CANDIDATES
    even if address score varies between candidates.
    """
    if cms_count == 0:
        return "NO_CMS_RECORD"
    
    score_diff = best_score - second_score
    
    # MULTIPLE_CANDIDATES: tied or nearly tied scores
    if score_diff <= 9 and cms_count > 1:
        return "MULTIPLE_CANDIDATES"
    
    # Check for genuinely ambiguous locations:
    # If best candidate has weak address evidence and second candidate also has weak address,
    # keep in MULTIPLE_CANDIDATES even if score difference is larger
    if (best_addr_score < 75 and second_addr_score < 75 and 
        score_diff <= 15 and cms_count > 1):
        # Both have weak/partial address matching - genuinely ambiguous
        return "MULTIPLE_CANDIDATES"
    
    if best_score >= 80 and score_diff >= 10:
        return "AUTO_MATCH"
    elif 50 <= best_score <= 79:
        return "REVIEW_REQUIRED"
    elif best_score < 50:
        return "LOW_CONFIDENCE"
    else:
        return "REVIEW_REQUIRED"

# ============================================================================
# BUILD BEST_MATCHES SHEET
# ============================================================================

print("\nBuilding BEST_MATCHES sheet...")

best_matches_rows = []

for npi, match_data in npi_best_match.items():
    nppes_row = match_data["nppes_row"]
    best_cms = match_data.get("best_cms_row")
    best_score = match_data["best_score"]
    second_score = match_data["second_score"]
    cms_count = match_data.get("cms_count", 0)
    
    # Determine match scores for each field
    state_match = "✓" if best_cms is not None and nppes_row["NPPES_STATE_NORM"] == best_cms.get("CMS_STATE_NORM", "") else ""
    zip_match = "✓" if best_cms is not None and nppes_row["NPPES_ZIP5_NORM"] == best_cms.get("CMS_ZIP5_NORM", "") else ""
    phone_match = "✓" if best_cms is not None and nppes_row["NPPES_PHONE_NORM"] == best_cms.get("CMS_PHONE_NORM", "") else ""
    city_match = "✓" if best_cms is not None and nppes_row["NPPES_CITY_NORM"] == best_cms.get("CMS_CITY_NORM", "") else ""
    
    # Address match
    addr_match = ""
    if best_cms is not None:
        nppes_addr = nppes_row["NPPES_ADDRESS_NORM"] if "NPPES_ADDRESS_NORM" in nppes_row else ""
        cms_addr = best_cms.get("CMS_ADDRESS_NORM", "")
        if nppes_addr == cms_addr:
            addr_match = "✓ STRONG"
        elif nppes_addr and cms_addr:
            nppes_tokens = nppes_addr.split()
            cms_tokens = cms_addr.split()
            matching = len(set(nppes_tokens) & set(cms_tokens))
            if matching >= 3:
                addr_match = "✓ PARTIAL"
    
    # Name match - compare full normalized names
    name_match = ""
    if best_cms is not None:
        nppes_name = nppes_row.get("NPPES_NAME_NORM", "") if pd.notna(nppes_row.get("NPPES_NAME_NORM", "")) else ""
        cms_name = best_cms.get("CMS_NAME_NORM", "") if pd.notna(best_cms.get("CMS_NAME_NORM", "")) else ""
        if nppes_name and cms_name:
            # Exact match
            if nppes_name == cms_name:
                name_match = "✓ EXACT"
            else:
                # Split both names into tokens
                nppes_tokens = set(str(nppes_name).split())
                cms_tokens = set(str(cms_name).split())
                
                # Check if all CMS tokens are in NPPES tokens (full name match)
                if cms_tokens and cms_tokens.issubset(nppes_tokens):
                    name_match = "✓ MATCH"
                # Check if at least first and last name tokens match
                elif len(nppes_tokens) >= 2 and len(cms_tokens) >= 2:
                    # Get first and last tokens from each
                    nppes_list = str(nppes_name).split()
                    cms_list = str(cms_name).split()
                    first_match = nppes_list[0] == cms_list[0]
                    last_match = nppes_list[-1] == cms_list[-1]
                    if first_match and last_match:
                        name_match = "✓ PARTIAL"
                    elif first_match or last_match:
                        name_match = "~ ONE NAME"
    
    # Assign status (pass address scores for ambiguity detection)
    best_addr_score = match_data.get("best_addr_score", 0)
    second_addr_score = match_data.get("second_addr_score", 0)
    status = assign_status(best_score, second_score, cms_count, best_addr_score, second_addr_score)
    score_diff = best_score - second_score
    
    # Generate review notes
    review_notes = []
    
    # Check if automatch - if so, add "Pending QA verification"
    if status == "AUTO_MATCH":
        review_notes.append("Pending QA verification")
    
    # FLAG: Perfect primary score (100) but zero address score - needs location verification
    if best_score == 100 and best_addr_score == 0:
        review_notes.append("⚠️ PRACTICE LOCATION VERIFICATION NEEDED: Perfect name/ID match but no address confirmation")
    
    # Check if multiple candidates - ensure consistent classification
    if status == "MULTIPLE_CANDIDATES":
        reason = ""
        if score_diff <= 9:
            reason = f"Top scores within 9 points ({best_score} vs {second_score})"
        elif best_addr_score < 75 and second_addr_score < 75:
            reason = f"Genuinely ambiguous locations (both weak address evidence)"
        else:
            reason = f"Ambiguous match evidence"
        review_notes.append(f"MULTIPLE CANDIDATES: {reason}")
    
    # Check for missing CMS record
    if cms_count == 0:
        review_notes.append("NO CMS RECORD FOUND")
    elif best_cms is None:
        review_notes.append("MISSING CMS DATA")
    
    # Check for state mismatch (gap in records)
    if best_cms is not None and cms_count > 0:
        nppes_state = nppes_row.get("Business State", "").strip()
        cms_state = best_cms.get("State", "").strip() if best_cms is not None else ""
        if nppes_state and cms_state and nppes_state != cms_state:
            review_notes.append(f"STATE MISMATCH: NPPES={nppes_state} vs CMS={cms_state}")
    
    # Check for missing match fields
    match_fields_missing = []
    if best_cms is not None:
        if not state_match:
            match_fields_missing.append("State")
        if not zip_match:
            match_fields_missing.append("ZIP")
        if not phone_match:
            match_fields_missing.append("Phone")
    
    if match_fields_missing:
        review_notes.append(f"GAPS IN MATCHES: {', '.join(match_fields_missing)}")
    
    # Check for address mismatch or blank
    if best_cms is not None:
        nppes_addr = nppes_row["NPPES_ADDRESS_NORM"] if "NPPES_ADDRESS_NORM" in nppes_row else ""
        cms_addr = best_cms.get("CMS_ADDRESS_NORM", "")
        if not addr_match:  # No match, or blank, or partial
            if not nppes_addr or not cms_addr:
                review_notes.append("ADDRESS BLANK: Missing address in NPPES or CMS")
            else:
                review_notes.append("ADDRESS NO MATCH: Addresses do not match")
    
    # Check for low confidence
    if best_score < 50 and cms_count > 0:
        review_notes.append(f"LOW CONFIDENCE SCORE: {best_score}")
    
    # Check for multiple candidates
    if score_diff <= 9 and cms_count > 1:
        review_notes.append(f"MULTIPLE CANDIDATES WITHIN 9 POINTS: {cms_count} CMS records")
    
    # Check for name mismatch or partial match
    if best_cms is not None:
        if name_match == "~ ONE NAME":
            review_notes.append("NAME MISMATCH: Only one name component matches")
        elif name_match == "" and best_cms is not None:
            nppes_name = nppes_row.get("Provider Name", "").strip()
            cms_first = best_cms.get("Provider First Name", "").strip()
            cms_last = best_cms.get("Provider Last Name", "").strip()
            cms_full = f"{cms_last} {cms_first}".strip()
            review_notes.append(f"NAME MISMATCH: NPPES='{nppes_name}' vs CMS='{cms_full}'")
        elif name_match == "✓ PARTIAL":
            review_notes.append("NAME PARTIAL MATCH: First and last names match but may differ in middle names")
    
    notes_text = "; ".join(review_notes) if review_notes else ""
    
    best_matches_rows.append({
        "NPI": npi,
        "Provider Name": nppes_row.get("Provider Name", ""),
        "NPPES Specialty": nppes_row.get("Specialty", ""),
        "NPPES Address": nppes_row.get("Business Street Address", ""),
        "NPPES City": nppes_row.get("Business City", ""),
        "NPPES State": nppes_row.get("Business State", ""),
        "NPPES ZIP5": nppes_row.get("NPPES_ZIP5_NORM", ""),
        "NPPES Phone": nppes_row.get("Phone", ""),
        "CMS Match Count": cms_count,
        "Best CMS Address": best_cms.get("adr_ln_1", "") if best_cms is not None else "",
        "Best CMS City": best_cms.get("City/Town", "") if best_cms is not None else "",
        "Best CMS State": best_cms.get("State", "") if best_cms is not None else "",
        "Best CMS ZIP5": best_cms.get("CMS_ZIP5_NORM", "") if best_cms is not None else "",
        "Best CMS Phone": best_cms.get("Telephone Number", "") if best_cms is not None else "",
        "CMS Primary Specialty": best_cms.get("pri_spec", "") if best_cms is not None else "",
        "State Match": state_match,
        "ZIP Match": zip_match,
        "Phone Match": phone_match,
        "City Match": city_match,
        "Address Match": addr_match,
        "Name Match": name_match,
        "Best Match Score": best_score,
        "Best Address Score": best_addr_score,
        "Second Best Score": second_score,
        "Second Address Score": second_addr_score,
        "Score Difference": score_diff,
        "Review Status": status,
        "Review Notes": notes_text
    })

best_matches_df = pd.DataFrame(best_matches_rows)

# ============================================================================
# BUILD ALL_SCORED_CANDIDATES SHEET
# ============================================================================

print("Building ALL_SCORED_CANDIDATES sheet...")

all_scored_rows = []
for candidate in scored_candidates:
    nppes = candidate["nppes_data"]
    cms = candidate["cms_data"]
    
    all_scored_rows.append({
        "NPI": candidate["NPI"],
        "NPPES Provider": nppes.get("Provider Name", ""),
        "CMS Provider": cms.get("Provider First Name", "") + " " + cms.get("Provider Last Name", ""),
        "CMS Address": cms.get("adr_ln_1", ""),
        "CMS City": cms.get("City/Town", ""),
        "CMS State": cms.get("State", ""),
        "CMS ZIP": cms.get("ZIP Code", ""),
        "CMS Phone": cms.get("Telephone Number", ""),
        "CMS Specialty": cms.get("pri_spec", ""),
        "Score": candidate["Score"],
        "Address Score": candidate.get("addr_score", 0),
        "NPPES Address": nppes.get("Business Street Address", ""),
        "NPPES City": nppes.get("Business City", ""),
        "NPPES State": nppes.get("Business State", ""),
        "NPPES ZIP": nppes.get("Business Zipcode", ""),
        "NPPES Phone": nppes.get("Phone", ""),
    })

all_scored_df = pd.DataFrame(all_scored_rows)
# Sort by NPI and Score (descending), then by Address Score (descending)
# This ensures reproducible ranking
all_scored_df = all_scored_df.sort_values(
    ["NPI", "Score", "Address Score"], 
    ascending=[True, False, False]
)

# Add candidate rank within each NPI
all_scored_df["Candidate Rank"] = all_scored_df.groupby("NPI").cumcount() + 1

# Reorder columns to show rank early
columns_order = [
    "NPI", "Candidate Rank", "Score", "Address Score",
    "NPPES Provider", "CMS Provider",
    "NPPES Address", "CMS Address",
    "NPPES City", "CMS City",
    "NPPES State", "CMS State",
    "NPPES ZIP", "CMS ZIP",
    "NPPES Phone", "CMS Phone",
    "CMS Specialty"
]
all_scored_df = all_scored_df[columns_order]

# ============================================================================
# BUILD EXCEPTION_QUEUE SHEET
# ============================================================================

print("Building EXCEPTION_QUEUE sheet...")

exception_statuses = ["REVIEW_REQUIRED", "MULTIPLE_CANDIDATES", "LOW_CONFIDENCE", "OUT_OF_STATE_REVIEW"]
exception_queue_df = best_matches_df[best_matches_df["Review Status"].isin(exception_statuses)].copy()

# ============================================================================
# BUILD NO_CMS_RECORD SHEET
# ============================================================================

print("Building NO_CMS_RECORD sheet...")

no_cms_df = best_matches_df[best_matches_df["Review Status"] == "NO_CMS_RECORD"].copy()

# ============================================================================
# CALCULATE STATISTICS
# ============================================================================

print("\n" + "=" * 80)
print("RECONCILIATION COMPLETE — SUMMARY STATISTICS")
print("=" * 80)

total_providers = len(best_matches_df)
auto_match = len(best_matches_df[best_matches_df["Review Status"] == "AUTO_MATCH"])
review_required = len(best_matches_df[best_matches_df["Review Status"] == "REVIEW_REQUIRED"])
multiple_candidates = len(best_matches_df[best_matches_df["Review Status"] == "MULTIPLE_CANDIDATES"])
low_confidence = len(best_matches_df[best_matches_df["Review Status"] == "LOW_CONFIDENCE"])
out_of_state = len(best_matches_df[best_matches_df["Review Status"] == "OUT_OF_STATE_REVIEW"])
no_cms = len(best_matches_df[best_matches_df["Review Status"] == "NO_CMS_RECORD"])

# Calculate statistics on non-zero scores
scored_df = best_matches_df[best_matches_df["Best Match Score"] > 0]
avg_best_score = scored_df["Best Match Score"].mean() if len(scored_df) > 0 else 0
perfect_scores = len(best_matches_df[best_matches_df["Best Match Score"] == 100])
multi_candidate = len(best_matches_df[best_matches_df["CMS Match Count"] > 1])

# Count perfect primary scores with zero address scores (location verification needed)
perfect_no_addr = len(best_matches_df[
    (best_matches_df["Best Match Score"] == 100) & 
    (best_matches_df["Best Address Score"] == 0)
])

print(f"\nTotal Providers:              {total_providers}")
print(f"  AUTO_MATCH:                {auto_match}")
print(f"  REVIEW_REQUIRED:           {review_required}")
print(f"  MULTIPLE_CANDIDATES:       {multiple_candidates}")
print(f"  LOW_CONFIDENCE:            {low_confidence}")
print(f"  OUT_OF_STATE_REVIEW:       {out_of_state}")
print(f"  NO_CMS_RECORD:             {no_cms}")
print(f"\nScoring Statistics:")
print(f"  Average Best Match Score:  {avg_best_score:.1f}")
print(f"  Perfect Scores (100):      {perfect_scores}")
print(f"  Perfect Scores (No Addr):  {perfect_no_addr} ⚠️ NEEDS LOCATION VERIFICATION")
print(f"  Providers with 2+ CMS:     {multi_candidate}")
print("\n" + "=" * 80)

# ============================================================================
# BUILD MASTER PROVIDER DATASET SHEET
# ============================================================================

print("Building MASTER_PROVIDER_DATASET sheet...")

# Determine source date from master provider dataset (CMS or NPPES)
# Try to extract date from NPPES filename first, otherwise use CMS file date
def extract_source_dates():
    """
    Extract source dates from both NPPES and CMS master provider datasets.
    NPPES filename format: npidata_pfile_YYYYMMDD-YYYYMMDD.csv
    Returns tuple: (nppes_date, cms_date)
    """
    nppes_date = None
    cms_date = None
    
    # Extract date from NPPES raw data file
    try:
        nppes_raw_pattern = r"npidata_pfile_\d+-(\d{8})"
        for file in os.listdir("../01_Raw Data"):
            match = re.search(nppes_raw_pattern, file)
            if match:
                date_str = match.group(1)  # Format: YYYYMMDD
                nppes_date = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}"
                print(f"  NPPES source date extracted: {nppes_date}")
                break
    except Exception as e:
        print(f"  Could not extract NPPES date: {e}")
    
    if not nppes_date:
        nppes_date = date.today().strftime("%Y-%m-%d")
        print(f"  NPPES date fallback to current date: {nppes_date}")
    
    # Extract date from CMS file modification date
    try:
        cms_file = "../04_Exception Queue/Nextstep/CMS_MATCHES_NATIONAL.xlsx"
        if os.path.exists(cms_file):
            cms_mtime = os.path.getmtime(cms_file)
            cms_datetime = datetime.fromtimestamp(cms_mtime)
            cms_date = cms_datetime.strftime("%Y-%m-%d")
            print(f"  CMS source date extracted: {cms_date}")
        else:
            print(f"  CMS file not found at {cms_file}")
    except Exception as e:
        print(f"  Could not extract CMS file date: {e}")
    
    if not cms_date:
        cms_date = ""
        print(f"  CMS date not available")
    
    return nppes_date, cms_date

nppes_source_date, cms_source_date = extract_source_dates()

master_provider_rows = []

for npi, match_data in npi_best_match.items():
    nppes_row = match_data["nppes_row"]
    best_cms = match_data.get("best_cms_row")
    best_score = match_data["best_score"]
    best_addr_score = match_data.get("best_addr_score", 0)
    cms_count = match_data.get("cms_count", 0)
    
    # Determine status from best_matches_df
    status = ""
    if best_cms is not None:
        status_series = best_matches_df[best_matches_df["NPI"] == npi]["Review Status"]
        if not status_series.empty:
            status = status_series.iloc[0]
    else:
        status = "NO_CMS_RECORD"
    
    master_provider_rows.append({
        "NPI": npi,
        "Provider Name": nppes_row.get("Provider Name", ""),
        "Specialty": nppes_row.get("Specialty", ""),
        "Practice Street": nppes_row.get("Business Street Address", ""),
        "Practice City": nppes_row.get("Business City", ""),
        "Practice State": nppes_row.get("Business State", ""),
        "Practice ZIP5": nppes_row.get("NPPES_ZIP5_NORM", ""),
        "Practice Phone": nppes_row.get("Phone", ""),
        "CMS Record Count": cms_count,
        "Selected CMS Address": best_cms.get("adr_ln_1", "") if best_cms is not None else "",
        "Match Score": best_score,
        "Address Score": best_addr_score,
        "Match Status": status,
        "QA Decision": "",  # Empty for manual completion
        "Resolution Resource": "",  # Empty for manual completion
        "Reviewer": "",  # Manual Completion
        "Review Date": "",  # Manual Completion
        "Resolution Reason": "",  # Manual Completion
        "Processing Date": "",
        "NPPES Source Date": nppes_source_date,
        "CMS Source Date": cms_source_date,
        
    })

master_provider_df = pd.DataFrame(master_provider_rows)

# ============================================================================
# SAVE TO EXCEL
# ============================================================================

output_dir = "./output"
os.makedirs(output_dir, exist_ok=True)

output_file = os.path.join(output_dir, "FloyData_Step3_Reconciliation.xlsx")

print(f"\nSaving reconciliation file: {output_file}")

with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
    master_provider_df.to_excel(writer, sheet_name="MASTER_PROVIDER_DATASET", index=False)
    best_matches_df.to_excel(writer, sheet_name="BEST_MATCHES", index=False)
    all_scored_df.to_excel(writer, sheet_name="ALL_SCORED_CANDIDATES", index=False)
    exception_queue_df.to_excel(writer, sheet_name="EXCEPTION_QUEUE", index=False)
    no_cms_df.to_excel(writer, sheet_name="NO_CMS_RECORD", index=False)

print("✓ Reconciliation file saved successfully")
print("\nSheets created:")
print(f"  MASTER_PROVIDER_DATASET ({len(master_provider_df)} rows)")
print(f"  BEST_MATCHES ({len(best_matches_df)} rows)")
print(f"  ALL_SCORED_CANDIDATES ({len(all_scored_df)} rows)")
print(f"  EXCEPTION_QUEUE ({len(exception_queue_df)} rows)")
print(f"  NO_CMS_RECORD ({len(no_cms_df)} rows)")

print("\n" + "=" * 80)
print("STAGE 3 COMPLETE - Ready for manual review")
print("=" * 80)
