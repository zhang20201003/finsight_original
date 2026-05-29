-- 财务指标宽表槽位维度表，保存 value1 到 value200 与具体指标名称、口径、来源的对应关系
DROP TABLE IF EXISTS ai_platform.dim_financial_metric_slot CASCADE;
CREATE TABLE IF NOT EXISTS ai_platform.dim_financial_metric_slot (
    slot_id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- 槽位ID，主键

    report_id                BIGINT NOT NULL,                                 -- 报告ID，关联 ods_financial_report.report_id
    task_id                  VARCHAR(100),                                    -- 解析任务ID，便于不关联时追溯

    fact_type                VARCHAR(50) NOT NULL,                            -- 指标类型：statement_item-三大表科目，key_metric-主要财务指标
    statement_id             VARCHAR(100),                                    -- 报表ID，如 balance_sheet:consolidated
    statement_type           VARCHAR(100),                                    -- 报表类型：balance_sheet、income_statement、cash_flow_statement
    statement_name           VARCHAR(100),                                    -- 报表中文名称
    scope                    VARCHAR(100),                                    -- 报表口径：consolidated、parent_company
    scope_name               VARCHAR(100),                                    -- 报表口径中文名称
    title                    TEXT,                                            -- 来源报表标题

    slot_no                  INT NOT NULL CHECK (slot_no BETWEEN 1 AND 200),  -- 槽位序号，对应宽表 value1 到 value200
    value_column             VARCHAR(20) GENERATED ALWAYS AS ('value' || slot_no::TEXT) STORED, -- 宽表字段名
    item_order               INT,                                             -- 指标在原始报表中的顺序

    metric_name_raw          TEXT NOT NULL,                                   -- 原始指标名称
    metric_name_canonical    TEXT,                                            -- 标准化指标名称或 canonical_name

    unit                     VARCHAR(100),                                    -- 原始单位
    scale                    NUMERIC(24, 6),                                  -- 单位倍率
    currency                 VARCHAR(50),                                     -- 币种

    table_index              INT,                                             -- 主要来源表格序号
    line                     INT,                                             -- Markdown行号
    pdf_page_index           INT,                                             -- PDF页索引，从0开始
    pdf_page_number          INT,                                             -- PDF页码，从1开始
    bbox                     JSONB,                                           -- 表格在PDF页中的bbox
    source_image_path        TEXT,                                            -- 表格或页面来源图片路径
    source_caption           JSONB,                                           -- MinerU识别的表格标题
    source_footnote          JSONB,                                           -- MinerU识别的表格脚注
    source_heading           TEXT,                                            -- table_index.json中的章节标题
    source_preview           TEXT,                                            -- table_index.json中的表格预览文本
    source_evidence          JSONB,                                           -- table_index.json中该表的完整证据信息
    source                   JSONB,                                           -- 来源信息，保留 table_index、line、page、bbox 等扩展信息
    raw_item                 JSONB,                                           -- 原始 item/metric JSON，便于二次清洗

    created_at               TIMESTAMP NOT NULL DEFAULT NOW(),                -- 创建时间
    updated_at               TIMESTAMP NOT NULL DEFAULT NOW()                 -- 更新时间
);

CREATE UNIQUE INDEX IF NOT EXISTS uk_dim_financial_metric_slot
    ON ai_platform.dim_financial_metric_slot (
        report_id,
        fact_type,
        COALESCE(statement_id, ''),
        COALESCE(scope, ''),
        slot_no
    );

CREATE INDEX IF NOT EXISTS idx_dim_financial_metric_slot_lookup
    ON ai_platform.dim_financial_metric_slot (report_id, fact_type, statement_type, scope);

CREATE INDEX IF NOT EXISTS idx_dim_financial_metric_slot_name
    ON ai_platform.dim_financial_metric_slot (metric_name_canonical);
