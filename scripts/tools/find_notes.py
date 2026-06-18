
import subprocess

report_path = '/home/maoyd/wiki/companies/600104-上汽集团/reports/2025-annual/report.md'

def find_goodwill_notes():
    # Search for "商誉" with context to find the note section
    cmd = f'rg -C 5 "商誉" {report_path}'
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.stdout:
        print("Matches found:")
        print(result.stdout)
    else:
        # If '商誉' doesn't work, try '商 誉' or look for the note numbering
        # Most notes are numbered, e.g., "X. 商誉"
        print("No direct match for '商誉'. Searching for potential section headers...")
        cmd2 = f'rg -i "goodwill" {report_path}'
        result2 = subprocess.run(cmd2, shell=True, capture_output=True, text=True)
        print(result2.stdout)

find_goodwill_notes()
