-- 创建前十大股东信息表
DROP TABLE IF EXISTS ai_platform.annual_report_top10_shareholders;
CREATE TABLE IF NOT EXISTS ai_platform.annual_report_top10_shareholders (

    report_year             SMALLINT,                       -- 报告年度，例如2025
    company_name            TEXT NOT NULL,                  -- 公司名称，通常从年报标题、文件名或正文中识别
    stock_code              VARCHAR(16),                    -- 股票代码，例如002594、300059、601138等
    stock_name              TEXT,                           -- 股票简称，例如比亚迪、东方财富、工业富联等
    report_file             TEXT NOT NULL,                  -- 来源财报文件名，用于追溯数据来源

    shareholder_rank        INT NOT NULL CHECK (
                                shareholder_rank BETWEEN 1 AND 10
                            ),                              -- 股东排名，取值范围为1至10
    shareholder_name        TEXT NOT NULL,                  -- 股东名称，即前十大股东中的股东名称
    shareholder_nature      TEXT,                           -- 股东性质或股东类别，例如境内非国有法人、国有法人、境外法人、自然人等
    share_class             TEXT,                           -- 股份种类或股份类别，例如人民币普通股、H股等

    shares_held             NUMERIC(24, 2),                 -- 持股数量，单位通常为股
    shareholding_ratio      NUMERIC(10, 4),                 -- 持股比例，单位为百分比数值，例如12.34表示12.34%
    restricted_shares       NUMERIC(24, 2),                 -- 持有有限售条件股份数量，单位通常为股
    unrestricted_shares     NUMERIC(24, 2),                 -- 持有无限售条件股份数量，单位通常为股
    pledged_shares          NUMERIC(24, 2),                 -- 质押股份数量，单位通常为股
    frozen_shares           NUMERIC(24, 2),                 -- 冻结股份数量，单位通常为股
    marked_shares           NUMERIC(24, 2),                 -- 标记股份数量，部分年报会披露

    change_amount           NUMERIC(24, 2),                 -- 报告期内持股增减变动数量，正数表示增加，负数表示减少
    change_reason           TEXT,                           -- 持股增减变动原因，例如二级市场买卖、协议转让等
    acting_in_concert       TEXT,                           -- 一致行动关系或关联关系说明
    is_controller           BOOLEAN,                        -- 是否为控股股东，TRUE表示是，FALSE表示否，NULL表示暂未识别

    raw_columns             JSONB,                          -- 原始表格行字段，JSONB格式保存，便于追溯和二次清洗
    raw_row_text            TEXT,                           -- 原始行文本或原始行JSON字符串，用于人工核验

    record_hash             VARCHAR(64) NOT NULL UNIQUE,    -- 记录唯一哈希值，用于去重和幂等写入
    extracted_at            TIMESTAMPTZ DEFAULT NOW(),      -- 数据首次抽取入库时间
    updated_at              TIMESTAMPTZ DEFAULT NOW()       -- 数据最近一次更新时间
);