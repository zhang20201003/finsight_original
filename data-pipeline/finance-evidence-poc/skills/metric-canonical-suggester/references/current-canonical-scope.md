# Current Canonical Scope

## Core metrics already canonicalized

- 营业收入
- 归母净利润
- 扣非归母净利润
- 经营现金流净额
- 总资产
- 归母净资产
- 基本每股收益
- 稀释每股收益
- 加权平均净资产收益率

## Extended metrics already canonicalized

- 利润总额
- 负债总额
- 资产负债率
- 流动比率
- 速动比率
- 扣非基本每股收益
- 扣非加权平均净资产收益率
- 净利润
- 利息保障倍数
- 现金利息保障倍数

## Merge rules to keep

- Prefer legal/standard statement phrasing over short aliases.
- Preserve industry-specific meaning.
- Do not map subtotal rows such as `合计`, `其他`.
- Treat narrative labels and explanatory rows as non-metrics.

## High-priority alias families

- `归属于上市公司股东的净利润` -> `归母净利润`
- `归属于母公司所有者的净利润` -> `归母净利润`
- `归属于公司普通股股东的净利润` -> candidate for `归母净利润`, needs review
- `归属于上市公司股东的扣除非经常性损益后的净利润` -> `扣非归母净利润`
- `经营活动产生的现金流量净额` -> `经营现金流净额`
- `归属于上市公司股东的净资产` -> `归母净资产`

## Review discipline

- Core metric aliases can be promoted faster.
- Extended metrics need same-table or same-section evidence.
- Industry metrics should stay in an industry bucket unless repeated evidence supports a canonical label.
