
import json

path = '/home/maoyd/wiki/companies/600104-上汽集团/reports/2025-annual/report.md'
with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

keyword = "商誉"
for i, line in enumerate(lines):
    if keyword in line:
        start = max(0, i - 50)
        end = min(len(lines), i + 50)
        print(f"--- Match at line {i+1} ---")
        for j in range(start, end):
            print(f"{j+1}|{lines[j].strip()}")
