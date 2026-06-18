
import json
import os
import subprocess

report_md_path = '/home/maoyd/wiki/companies/600104-上汽集团/reports/2025-annual/report.md'
evidence_index_path = '/home/maoyd/wiki/companies/600104-上汽集团/evidence/evidence_index.json'

# Search for "商誉" in report.md using rg for efficiency
def search_goodwill():
    print(f"Searching for '商誉' in {report_md_path}")
    # Use rg to find the line numbers and content
    cmd = f'rg -n "商誉" {report_md_path}'
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.stdout:
        print("Found matches:")
        print(result.stdout)
    else:
        print("No direct matches for '商誉' found in report.md with rg.")

# Also, I'll look at the semantic/document_links.json or retrieval_index.json if needed
# to find where '商誉' might be discussed in a structured way.

search_goodwill()

# Let's also try to read the whole report or a large chunk to find the section
# Since report.md might be large, I'll use a script to find the context.
