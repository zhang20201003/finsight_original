
import os

report_path = '/home/maoyd/wiki/companies/600104-上汽集团/reports/2025-annual/report.md'

def search_with_python(path, keyword):
    matches = []
    try:
        with open(path, 'r', encoding='utf-8') as f:
            for i, line in enumerate(f):
                if keyword in line:
                    matches.append((i + 1, line.strip()))
        return matches
    except Exception as e:
        return str(e)

print("Searching for '商誉' using Python...")
matches = search_with_python(report_path, '商誉')
if isinstance(matches, list):
    if matches:
        print(f"Found {len(matches)} matches:")
        for line_num, content in matches:
            print(f"Line {line_num}: {content}")
    else:
        print("No matches found.")
else:
    print(matches)

# Since '商誉' is a key item, let's also search for '商' and '誉' separately if needed, 
# but the balance sheet shows it clearly.
# It's possible the '附注' section uses a slightly different term or is further down.
# I'll also search for '构成' (composition) to find the note section.
print("\nSearching for '构成'...")
matches_comp = search_with_python(report_path, '构成')
if isinstance(matches_comp, list):
    for line_num, content in matches_comp:
        print(f"Line {line_num}: {content}")

