--指标字典维度
drop table if exists ai_platform.dim_indicator_dict;
CREATE TABLE ai_platform.dim_indicator_dict (
    indicator_code VARCHAR(64) NOT NULL, -- '指标编码',
    indicator_name VARCHAR(128) NOT NULL, -- '指标名称',
    layer_tag  VARCHAR(1) NOT NULL, -- '层级标签：1-指标层，2-扩展层，3-长尾层',

    reserved_field_1 VARCHAR(255) DEFAULT NULL, -- '预留字段1',
    reserved_field_2 VARCHAR(255) DEFAULT NULL, -- '预留字段2',
    reserved_field_3 VARCHAR(255) DEFAULT NULL, -- '预留字段3',
    reserved_field_4 VARCHAR(255) DEFAULT NULL, -- '预留字段4',
    reserved_field_5 VARCHAR(255) DEFAULT NULL, -- '预留字段5',
    reserved_field_6 VARCHAR(255) DEFAULT NULL, -- '预留字段6',
    reserved_field_7 VARCHAR(255) DEFAULT NULL, -- '预留字段7',

    is_deleted VARCHAR(1) NOT NULL DEFAULT 0, -- '是否删除：0-否，1-是',
    created_at                          TIMESTAMP NOT NULL DEFAULT NOW(),                -- 创建时间
    updated_at                          TIMESTAMP NOT NULL DEFAULT NOW(),                -- 更新时间

    PRIMARY KEY (indicator_code)
) ;