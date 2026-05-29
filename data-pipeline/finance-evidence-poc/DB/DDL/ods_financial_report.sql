-- 财报解析报告主表，保存每份 financial_data.json 对应的报告级元信息
DROP TABLE IF EXISTS ai_platform.ods_financial_report CASCADE;
CREATE TABLE IF NOT EXISTS ai_platform.ods_financial_report (
    report_id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- 报告ID，主键

    task_id                  VARCHAR(100) NOT NULL,                           -- 解析任务ID，对应 results/<task_id>
    doc_id                   VARCHAR(100),                                    -- 财报编号，可与外部文档系统关联
    filename                 TEXT,                                            -- 原始PDF文件名
    source_file              TEXT,                                            -- financial_data.json 文件路径
    source_result_dir        TEXT,                                            -- results/<task_id> 目录路径

    company_name             TEXT,                                            -- 公司名称，通常从文件名或正文识别
    company_name_canonical   TEXT,                                            -- 标准公司名称
    stock_code               VARCHAR(20),                                     -- 股票代码
    stock_name               TEXT,                                            -- 股票简称

    report_year              INT,                                             -- 报告年度
    report_kind              VARCHAR(100),                                    -- 报告类型，如 annual_report、annual_summary、quarterly_report
    industry_profile         VARCHAR(100),                                    -- 行业适配类型，如 general、bank、securities

    schema_version           INT,                                             -- financial_data.json schema版本
    rule_version             VARCHAR(100),                                    -- 财务抽取规则版本
    generated_at             TIMESTAMPTZ,                                     -- financial_data.json 生成时间

    summary                  JSONB,                                           -- 抽取摘要，保留原始summary
    warnings                 JSONB,                                           -- 抽取警告信息
    table_count              INT,                                             -- table_index.json 中的表格数量
    table_index              JSONB,                                           -- 原始 table_index.json 内容，用于报告级溯源
    raw_metadata             JSONB,                                           -- 其他报告级原始元数据

    record_hash              VARCHAR(64),                                     -- 报告记录哈希，用于幂等写入
    created_at               TIMESTAMP NOT NULL DEFAULT NOW(),                -- 创建时间
    updated_at               TIMESTAMP NOT NULL DEFAULT NOW(),                -- 更新时间

    CONSTRAINT uk_ods_financial_report_task_id UNIQUE (task_id)
);

CREATE INDEX IF NOT EXISTS idx_ods_financial_report_company_year
    ON ai_platform.ods_financial_report (company_name_canonical, report_year);

CREATE INDEX IF NOT EXISTS idx_ods_financial_report_stock_year
    ON ai_platform.ods_financial_report (stock_code, report_year);
