
import sys
path = '/home/maoyd/wiki/companies/600104-上汽集团/reports/2025-annual/report.md'
term = '商誉'
try:
    with open(path, 'r', encoding='utf-8') as f:
        for i, line in enumerate(f):
            if term in line:
                print(f'LINE:{i+1}|{line.strip()}')
except Exception as e:
    print(f'ERROR:{e}')
