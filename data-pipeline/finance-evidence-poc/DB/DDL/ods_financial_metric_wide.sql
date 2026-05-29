-- 财务指标宽表，一行表示一份财报在某个期间、某个报表口径下的一组指标值
DROP TABLE IF EXISTS ai_platform.ods_financial_metric_wide CASCADE;
CREATE TABLE IF NOT EXISTS ai_platform.ods_financial_metric_wide (
    wide_id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- 宽表记录ID，主键

    report_id                BIGINT NOT NULL,                                 -- 报告ID，关联 ods_financial_report.report_id
    task_id                  VARCHAR(100),                                    -- 解析任务ID
    doc_id                   VARCHAR(100),                                    -- 财报编号
    filename                 TEXT,                                            -- 原始PDF文件名

    company_name             TEXT,                                            -- 公司名称
    company_name_canonical   TEXT,                                            -- 标准公司名称
    stock_code               VARCHAR(20),                                     -- 股票代码
    stock_name               TEXT,                                            -- 股票简称

    report_year              INT,                                             -- 报告年度
    report_kind              VARCHAR(100),                                    -- 报告类型
    industry_profile         VARCHAR(100),                                    -- 行业适配类型

    fact_type                VARCHAR(50) NOT NULL,                            -- 指标类型：statement_item-三大表科目，key_metric-主要财务指标
    statement_id             VARCHAR(100),                                    -- 报表ID，如 balance_sheet:consolidated
    statement_type           VARCHAR(100),                                    -- 报表类型：balance_sheet、income_statement、cash_flow_statement
    statement_name           VARCHAR(100),                                    -- 报表中文名称
    scope                    VARCHAR(100),                                    -- 报表口径：consolidated、parent_company
    scope_name               VARCHAR(100),                                    -- 报表口径中文名称
    title                    TEXT,                                            -- 来源报表标题

    period_label             VARCHAR(100) NOT NULL,                           -- 原始期间标签，如 2025、2025-12-31
    period_label_canonical   VARCHAR(100),                                    -- 标准化期间标签
    column_label             TEXT,                                            -- 原始列标题，如 期末余额、本年金额

    unit                     VARCHAR(100),                                    -- 默认单位
    scale                    NUMERIC(24, 6),                                  -- 默认单位倍率
    currency                 VARCHAR(50),                                     -- 默认币种

    value1                   NUMERIC(38, 6),
    value2                   NUMERIC(38, 6),
    value3                   NUMERIC(38, 6),
    value4                   NUMERIC(38, 6),
    value5                   NUMERIC(38, 6),
    value6                   NUMERIC(38, 6),
    value7                   NUMERIC(38, 6),
    value8                   NUMERIC(38, 6),
    value9                   NUMERIC(38, 6),
    value10                  NUMERIC(38, 6),
    value11                  NUMERIC(38, 6),
    value12                  NUMERIC(38, 6),
    value13                  NUMERIC(38, 6),
    value14                  NUMERIC(38, 6),
    value15                  NUMERIC(38, 6),
    value16                  NUMERIC(38, 6),
    value17                  NUMERIC(38, 6),
    value18                  NUMERIC(38, 6),
    value19                  NUMERIC(38, 6),
    value20                  NUMERIC(38, 6),
    value21                  NUMERIC(38, 6),
    value22                  NUMERIC(38, 6),
    value23                  NUMERIC(38, 6),
    value24                  NUMERIC(38, 6),
    value25                  NUMERIC(38, 6),
    value26                  NUMERIC(38, 6),
    value27                  NUMERIC(38, 6),
    value28                  NUMERIC(38, 6),
    value29                  NUMERIC(38, 6),
    value30                  NUMERIC(38, 6),
    value31                  NUMERIC(38, 6),
    value32                  NUMERIC(38, 6),
    value33                  NUMERIC(38, 6),
    value34                  NUMERIC(38, 6),
    value35                  NUMERIC(38, 6),
    value36                  NUMERIC(38, 6),
    value37                  NUMERIC(38, 6),
    value38                  NUMERIC(38, 6),
    value39                  NUMERIC(38, 6),
    value40                  NUMERIC(38, 6),
    value41                  NUMERIC(38, 6),
    value42                  NUMERIC(38, 6),
    value43                  NUMERIC(38, 6),
    value44                  NUMERIC(38, 6),
    value45                  NUMERIC(38, 6),
    value46                  NUMERIC(38, 6),
    value47                  NUMERIC(38, 6),
    value48                  NUMERIC(38, 6),
    value49                  NUMERIC(38, 6),
    value50                  NUMERIC(38, 6),
    value51                  NUMERIC(38, 6),
    value52                  NUMERIC(38, 6),
    value53                  NUMERIC(38, 6),
    value54                  NUMERIC(38, 6),
    value55                  NUMERIC(38, 6),
    value56                  NUMERIC(38, 6),
    value57                  NUMERIC(38, 6),
    value58                  NUMERIC(38, 6),
    value59                  NUMERIC(38, 6),
    value60                  NUMERIC(38, 6),
    value61                  NUMERIC(38, 6),
    value62                  NUMERIC(38, 6),
    value63                  NUMERIC(38, 6),
    value64                  NUMERIC(38, 6),
    value65                  NUMERIC(38, 6),
    value66                  NUMERIC(38, 6),
    value67                  NUMERIC(38, 6),
    value68                  NUMERIC(38, 6),
    value69                  NUMERIC(38, 6),
    value70                  NUMERIC(38, 6),
    value71                  NUMERIC(38, 6),
    value72                  NUMERIC(38, 6),
    value73                  NUMERIC(38, 6),
    value74                  NUMERIC(38, 6),
    value75                  NUMERIC(38, 6),
    value76                  NUMERIC(38, 6),
    value77                  NUMERIC(38, 6),
    value78                  NUMERIC(38, 6),
    value79                  NUMERIC(38, 6),
    value80                  NUMERIC(38, 6),
    value81                  NUMERIC(38, 6),
    value82                  NUMERIC(38, 6),
    value83                  NUMERIC(38, 6),
    value84                  NUMERIC(38, 6),
    value85                  NUMERIC(38, 6),
    value86                  NUMERIC(38, 6),
    value87                  NUMERIC(38, 6),
    value88                  NUMERIC(38, 6),
    value89                  NUMERIC(38, 6),
    value90                  NUMERIC(38, 6),
    value91                  NUMERIC(38, 6),
    value92                  NUMERIC(38, 6),
    value93                  NUMERIC(38, 6),
    value94                  NUMERIC(38, 6),
    value95                  NUMERIC(38, 6),
    value96                  NUMERIC(38, 6),
    value97                  NUMERIC(38, 6),
    value98                  NUMERIC(38, 6),
    value99                  NUMERIC(38, 6),
    value100                 NUMERIC(38, 6),
    value101                 NUMERIC(38, 6),
    value102                 NUMERIC(38, 6),
    value103                 NUMERIC(38, 6),
    value104                 NUMERIC(38, 6),
    value105                 NUMERIC(38, 6),
    value106                 NUMERIC(38, 6),
    value107                 NUMERIC(38, 6),
    value108                 NUMERIC(38, 6),
    value109                 NUMERIC(38, 6),
    value110                 NUMERIC(38, 6),
    value111                 NUMERIC(38, 6),
    value112                 NUMERIC(38, 6),
    value113                 NUMERIC(38, 6),
    value114                 NUMERIC(38, 6),
    value115                 NUMERIC(38, 6),
    value116                 NUMERIC(38, 6),
    value117                 NUMERIC(38, 6),
    value118                 NUMERIC(38, 6),
    value119                 NUMERIC(38, 6),
    value120                 NUMERIC(38, 6),
    value121                 NUMERIC(38, 6),
    value122                 NUMERIC(38, 6),
    value123                 NUMERIC(38, 6),
    value124                 NUMERIC(38, 6),
    value125                 NUMERIC(38, 6),
    value126                 NUMERIC(38, 6),
    value127                 NUMERIC(38, 6),
    value128                 NUMERIC(38, 6),
    value129                 NUMERIC(38, 6),
    value130                 NUMERIC(38, 6),
    value131                 NUMERIC(38, 6),
    value132                 NUMERIC(38, 6),
    value133                 NUMERIC(38, 6),
    value134                 NUMERIC(38, 6),
    value135                 NUMERIC(38, 6),
    value136                 NUMERIC(38, 6),
    value137                 NUMERIC(38, 6),
    value138                 NUMERIC(38, 6),
    value139                 NUMERIC(38, 6),
    value140                 NUMERIC(38, 6),
    value141                 NUMERIC(38, 6),
    value142                 NUMERIC(38, 6),
    value143                 NUMERIC(38, 6),
    value144                 NUMERIC(38, 6),
    value145                 NUMERIC(38, 6),
    value146                 NUMERIC(38, 6),
    value147                 NUMERIC(38, 6),
    value148                 NUMERIC(38, 6),
    value149                 NUMERIC(38, 6),
    value150                 NUMERIC(38, 6),
    value151                 NUMERIC(38, 6),
    value152                 NUMERIC(38, 6),
    value153                 NUMERIC(38, 6),
    value154                 NUMERIC(38, 6),
    value155                 NUMERIC(38, 6),
    value156                 NUMERIC(38, 6),
    value157                 NUMERIC(38, 6),
    value158                 NUMERIC(38, 6),
    value159                 NUMERIC(38, 6),
    value160                 NUMERIC(38, 6),
    value161                 NUMERIC(38, 6),
    value162                 NUMERIC(38, 6),
    value163                 NUMERIC(38, 6),
    value164                 NUMERIC(38, 6),
    value165                 NUMERIC(38, 6),
    value166                 NUMERIC(38, 6),
    value167                 NUMERIC(38, 6),
    value168                 NUMERIC(38, 6),
    value169                 NUMERIC(38, 6),
    value170                 NUMERIC(38, 6),
    value171                 NUMERIC(38, 6),
    value172                 NUMERIC(38, 6),
    value173                 NUMERIC(38, 6),
    value174                 NUMERIC(38, 6),
    value175                 NUMERIC(38, 6),
    value176                 NUMERIC(38, 6),
    value177                 NUMERIC(38, 6),
    value178                 NUMERIC(38, 6),
    value179                 NUMERIC(38, 6),
    value180                 NUMERIC(38, 6),
    value181                 NUMERIC(38, 6),
    value182                 NUMERIC(38, 6),
    value183                 NUMERIC(38, 6),
    value184                 NUMERIC(38, 6),
    value185                 NUMERIC(38, 6),
    value186                 NUMERIC(38, 6),
    value187                 NUMERIC(38, 6),
    value188                 NUMERIC(38, 6),
    value189                 NUMERIC(38, 6),
    value190                 NUMERIC(38, 6),
    value191                 NUMERIC(38, 6),
    value192                 NUMERIC(38, 6),
    value193                 NUMERIC(38, 6),
    value194                 NUMERIC(38, 6),
    value195                 NUMERIC(38, 6),
    value196                 NUMERIC(38, 6),
    value197                 NUMERIC(38, 6),
    value198                 NUMERIC(38, 6),
    value199                 NUMERIC(38, 6),
    value200                 NUMERIC(38, 6),

    raw_values               JSONB,                                           -- 原始值映射，键为 value1/value2 等
    sources                  JSONB,                                           -- 来源映射，键为 value1/value2 等，值含 table_index、line、page、bbox
    table_indexes            JSONB,                                           -- 本宽表行涉及的 table_index 列表
    pdf_page_numbers         JSONB,                                           -- 本宽表行涉及的PDF页码列表
    source_evidence          JSONB,                                           -- 本宽表行涉及的 table_index.json 证据，按 valueN 保存
    raw_row                  JSONB,                                           -- 该宽表行对应的原始聚合数据

    record_hash              VARCHAR(64),                                     -- 记录唯一哈希，用于幂等写入
    created_at               TIMESTAMP NOT NULL DEFAULT NOW(),                -- 创建时间
    updated_at               TIMESTAMP NOT NULL DEFAULT NOW()                 -- 更新时间
);

CREATE UNIQUE INDEX IF NOT EXISTS uk_ods_financial_metric_wide
    ON ai_platform.ods_financial_metric_wide (
        report_id,
        fact_type,
        COALESCE(statement_id, ''),
        COALESCE(scope, ''),
        period_label
    );

CREATE INDEX IF NOT EXISTS idx_ods_financial_metric_wide_report
    ON ai_platform.ods_financial_metric_wide (report_id);

CREATE INDEX IF NOT EXISTS idx_ods_financial_metric_wide_lookup
    ON ai_platform.ods_financial_metric_wide (company_name_canonical, report_year, fact_type, statement_type, scope, period_label);

CREATE INDEX IF NOT EXISTS idx_ods_financial_metric_wide_stock_lookup
    ON ai_platform.ods_financial_metric_wide (stock_code, report_year, fact_type, statement_type, scope, period_label);
