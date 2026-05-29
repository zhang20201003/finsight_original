--公司股票代码-标准名称映射表 全量通过外部数据接口批量导入，低频更新
drop table if exists ai_platform.dim_company;
CREATE TABLE IF NOT EXISTS ai_platform.dim_company (
    company_id                          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- 公司ID，主键

    stock_code                          VARCHAR(20) NOT NULL,                            -- 股票代码，如 300059
    stock_name                          VARCHAR(100) NOT NULL,                           -- 股票简称，如 东方财富

    company_name_cn                     VARCHAR(255),                                    -- 公司的标准中文名称，如 东方财富信息股份有限公司

    legal_representative                VARCHAR(100),                                    -- 公司的法定代表人

    registered_address                  VARCHAR(500),                                    -- 注册地址
    registered_postal_code              VARCHAR(20),                                     -- 注册地址的邮政编码

    registered_address_history_change   TEXT,                                            -- 公司注册地址历史变更情况

    office_address                      VARCHAR(500),                                    -- 办公地址
    office_postal_code                  VARCHAR(20),                                     -- 办公地址的邮政编码

    website                             VARCHAR(255),                                    -- 公司网址
    email                               VARCHAR(255),                                    -- 电子信箱

    created_at                          TIMESTAMP NOT NULL DEFAULT NOW(),                -- 创建时间
    updated_at                          TIMESTAMP NOT NULL DEFAULT NOW(),                -- 更新时间

    CONSTRAINT uk_dim_company_stock_code UNIQUE (stock_code)
);