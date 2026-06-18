
import json
import os

catalog_path = '/home/maoyd/wiki/_meta/company_catalog.json'
if os.path.exists(catalog_path):
    with open(catalog_path, 'r') as f:
        catalog = json.load(f)
    
    # Search for 上汽集团 or 600109 (typical code for SAIC Motor)
    found = False
    for company_id, info in catalog.items():
        name = info.get('name', '')
        if '上汽集团' in name or '600109' in str(info.get('code', '')):
            print(f"FOUND: {company_id} | Name: {name} | Path: {info.get('company_path')}")
            found = True
            # We might need to look into the company_path for reports
            # Let's just print the info for now.
    if not found:
        print("NOT FOUND in catalog.")
else:
    print("Catalog not found.")
