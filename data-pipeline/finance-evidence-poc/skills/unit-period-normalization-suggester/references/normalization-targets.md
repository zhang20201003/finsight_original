# Normalization Targets

## Canonical unit targets

- `CNY`
- `CNY_THOUSAND`
- `CNY_TEN_THOUSAND`
- `CNY_MILLION`
- `CNY_PER_SHARE`
- `PERCENT`
- `SHARES`

## Canonical period targets

### Annual / quarter

- `2023`
- `2024`
- `2025`
- `Q1`
- `Q2`
- `Q3`
- `Q4`

### Date-like year-end

- `2023-12-31`
- `2024-12-31`
- `2025-12-31`

### Adjustment variants

- `2024_adj_before`
- `2024_adj_after`

### Buckets kept as intermediate labels

- `CURRENT_PERIOD_AMOUNT`
- `PRIOR_PERIOD_AMOUNT`
- `CURRENT_AMOUNT`
- `PRIOR_AMOUNT`
- `REPORT_PERIOD_END`
- `REPORT_PERIOD_END_DELTA`
- `YEAR_OVER_YEAR_DELTA`
- `YEAR_OVER_YEAR_DELTA_PCT`
- `PERIOD_OVER_PERIOD_DELTA_PCT`

## High-risk cases

- Unknown scale on monetary metrics in peer comparison tables
- Year vs year-end labels mixed in one comparison table
- Percent and currency units inferred from the same table without explicit unit text
- Bank / broker reports where units and period meanings differ from manufacturing templates
