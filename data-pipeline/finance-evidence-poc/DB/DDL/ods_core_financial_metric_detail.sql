
DROP TABLE IF EXISTS ai_platform.ods_core_financial_metric_detail CASCADE;

-- 4. 创建 ODS 核心财务指标明细表
CREATE TABLE IF NOT EXISTS ai_platform.ods_core_financial_metric_detail (
    fact_id                    VARCHAR(255) PRIMARY KEY,          -- 指标事实ID，主键，来自解析结果中的 fact_id

    doc_id                     VARCHAR(100) NOT NULL,             -- 财报编号
    company_name_canonical     VARCHAR(255),                      -- 标准公司名称
    report_year                INT,                               -- 报告年度
    report_type                VARCHAR(100),                      -- 报告类型，如年度报告、半年度报告、季度报告

    metric_name_raw            VARCHAR(255),                      -- 原始指标名称，来自财报原文
    metric_name_canonical      VARCHAR(255),                      -- 标准化指标名称，如营业收入、归母净利润、总资产

    period_label               VARCHAR(100),                      -- 原始期间标签，如2025年、第一季度、2025年12月31日
    period_label_canonical     VARCHAR(100),                      -- 标准化期间标签，如2025、Q1、12-31-25

    value_raw                  VARCHAR(255),                      -- 原始指标值文本，保留逗号、负号等原始格式
    value_numeric              NUMERIC(38, 6),                    -- 数值型指标值，去除逗号后的数值
    value_normalized           NUMERIC(38, 6),                    -- 标准化后的数值，统一单位后的金额

    unit                       VARCHAR(50),                       -- 原始单位，如元、万元、元/股
    unit_canonical             VARCHAR(100),                      -- 标准化单位，如CNY、CNY_TEN_THOUSAND、CNY_PER_SHARE

    currency                   VARCHAR(50),                       -- 原始币种
    currency_canonical         VARCHAR(50),                       -- 标准化币种，如CNY

    page_no                    INT,                               -- 来源页码
    table_chunk_id             VARCHAR(255),                      -- 来源表格分块ID
    source_table_evidence_id   VARCHAR(255),                      -- 来源表格证据ID

    created_at                 TIMESTAMP NOT NULL DEFAULT NOW(),  -- 创建时间
    updated_at                 TIMESTAMP NOT NULL DEFAULT NOW()  -- 更新时间

);