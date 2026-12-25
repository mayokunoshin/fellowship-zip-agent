# Fellowship ZIP assignment agent

Uses the 22 actual cluster centers and 110 unique existing ZIP codes from the fellowship files. No names, emails, phone numbers, or member-level records are included. The original fellowship roster and map are unchanged.

## Setup on Windows (PowerShell)
Extract the ZIP, open its folder in VS Code or PowerShell and run:
```powershell
conda create -n fellowship-agent python=3.12 -y
conda activate fellowship-agent
python -m pip install -r requirements.txt
python -m streamlit run app.py
```
The first lookup for an unfamiliar ZIP uses pgeocode and may download the US postal-code dataset. An internet connection may be necessary on first use, but no API key is needed. Known ZIP assignments work without geocoding. A manual coordinate option is available if lookup fails. Use verified ZIP centroid coordinates, not someone's exact home address.

## How the agent works
1. Validate the ZIP; accept five digits or ZIP+4 (normalize to five).
2. Reuse any recorded assignment or unambiguous historical ZIP.
3. For split historical assignments (19119, 19064, 19703), recommend a majority if one exists; otherwise rank tied candidates by ZIP centroid proximity. Require human confirmation.
4. For new ZIPs, look up city, state and coordinates. Match the existing geographic region, then rank eligible cluster centers by haversine distance. Cluster 19 can serve both Delaware and Pennsylvania suburbs.
5. Auto-record the closest eligible center if it is within 30 miles and at least 2 miles closer than the next eligible center. Otherwise request confirmation. These conservative thresholds are heuristics, not calibrated model probabilities.
6. Store unique records in local SQLite; repeat submissions do not duplicate them. Download a CSV from the app. No automatic modifications to member-level data or regenerating maps.

These are straight-line ZIP-centroid distances, not road travel time. Existing centers are fixed; this is a nearest-centroid decision agent, not a refit of the original KMeans estimator. pgeocode's location may differ from an exact residence, postal city may differ from municipal boundary, and service-area decisions should be confirmed when uncertain. Member counts in the reference file are historical and don't change by adding ZIP codes.

## CLI (automate from an existing workflow)
From the extracted folder:
```powershell
python agent.py assign 19036
python agent.py recommend 19036
python agent.py review 19119 5
python agent.py batch new_zips.csv --output batch_results.csv
python agent.py export --output zip_assignments.csv
```
The batch input must have a header called Zip (save ZIPs as text to preserve leading zeros). It saves confident assignments automatically and outputs review/error rows for exceptions. On a ZIP requiring review, use the app or `review` after verifying your choice. The review example is illustrative, not an instruction to change the split historical ZIP. With verified coordinates, supply `--location CITY STATE LAT LON` to assign or recommend. The batch commands are designed for automation; the Streamlit app is for interactive entry. Keep the generated zip_assignments.sqlite3 file to retain decisions between sessions, and back it up.

## Tests
```powershell
python -m unittest -v test_agent
```
Core tests use a mocked lookup and manual locations, so no internet access is needed.
