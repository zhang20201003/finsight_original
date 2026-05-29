"""
行业特有规则包。

设计原则：
- 每个行业包包含该行业财报特有的指标归一规则和SKIP规则
- 通用规则（common）所有行业都加载
- 行业规则只在匹配到对应行业时加载
"""
from __future__ import annotations

import re
from typing import Optional

# ─────────────────────────────────────────────
# 通用规则（所有行业都适用）
# ─────────────────────────────────────────────

COMMON_INCLUDE_RULES = [
    # 核心财务指标
    (re.compile(r"^营业收入(\(元\))?$"), "营业收入"),
    (re.compile(r"^归属于上市公司股东的净利润(\(元\))?$"), "归母净利润"),
    (re.compile(r"^归属于上市公司股东的扣除非经常性损益的净利润(\(元\))?$"), "扣非归母净利润"),
    (re.compile(r"^归属于上市公司股东的扣除非经常性损益后的净利润(\(元\))?$"), "扣非归母净利润"),
    (re.compile(r"^经营活动产生的现金流量净额(\(元\))?$"), "经营现金流净额"),
    (re.compile(r"^总资产(\(元\))?$"), "总资产"),
    (re.compile(r"^资产总额(\(元\))?$"), "总资产"),
    (re.compile(r"^负债总额(\(元\))?$"), "负债总额"),
    (re.compile(r"^归属于上市公司股东的净资产(\(元\))?$"), "归母净资产"),
    (re.compile(r"^基本每股收益(\(元/股\))?$"), "基本每股收益"),
    (re.compile(r"^扣除非经常性损益后的基本每股收益(\(元/股\))?$"), "扣非基本每股收益"),
    (re.compile(r"^稀释每股收益(\(元/股\))?$"), "稀释每股收益"),
    (re.compile(r"^加权平均净资产收益率(\(%\))?$"), "加权平均净资产收益率"),
    (re.compile(r"^扣除非经常性损益后的加权平均净资产收益率(\(%\))?$"), "扣非加权平均净资产收益率"),
    (re.compile(r"^利润总额(\(元\))?$"), "利润总额"),
    (re.compile(r"^净利润(\(元\))?$"), "净利润"),
    (re.compile(r"^资产负债率(\(%\))?$"), "资产负债率"),
    (re.compile(r"^流动比率(\(%\))?$"), "流动比率"),
    (re.compile(r"^流动比率$"), "流动比率"),
    (re.compile(r"^速动比率(\(%\))?$"), "速动比率"),
    (re.compile(r"^速动比率$"), "速动比率"),
    (re.compile(r"^利息保障倍数$"), "利息保障倍数"),
    (re.compile(r"^现金利息保障倍数$"), "现金利息保障倍数"),
    # 归属变体
    (re.compile(r"^归属于公司普通股股东的净利润(\(元\))?"), "归母净利润"),
    (re.compile(r"^归属于母公司股东的净利润(\(元\))?"), "归母净利润"),
    (re.compile(r"^归属于母公司普通股股东的净利润(\(元\))?"), "归母净利润"),
    (re.compile(r"^归属于本行股东的净利润(\(元\))?"), "归母净利润"),
    (re.compile(r"^净利润\(归属于母公司股东\)(\(元\))?"), "归母净利润"),
    (re.compile(r"^扣除非经常性损益后归属于公司普通股股东的净利润(\(元\))?"), "扣非归母净利润"),
    (re.compile(r"^归属于母公司股东的扣除非经常性损益的净利润(\(元\))?"), "扣非归母净利润"),
    (re.compile(r"^扣除非经常性损益后归属于母公司普通股股东的净利润(\(元\))?"), "扣非归母净利润"),
    (re.compile(r"^扣除非经常性损益后归属于本行股东的净利润(\(元\))?"), "扣非归母净利润"),
    (re.compile(r"^归属于母公司股东的权益(\(元\))?"), "归母净资产"),
    (re.compile(r"^营业利润(\(元\))?"), "营业利润"),
    (re.compile(r"^其他综合收益(\(元\))?"), "其他综合收益"),
    (re.compile(r"^每股经营活动产生的现金流量净额(\(元/股\))?"), "每股经营现金流"),
    (re.compile(r"^研发投入占营业收入的比例(\(%\))?"), "研发收入比"),
    (re.compile(r"^扣除股份支付影响后的净利润(\(元\))?"), "扣非归母净利润"),
    # 本行/本集团变体
    (re.compile(r"^归属于本行普通股股东的基本每股收益(\(元/股\))?"), "基本每股收益"),
    (re.compile(r"^归属于本行普通股股东的净利润(\(元\))?"), "归母净利润"),
    (re.compile(r"^归属于本行普通股股东的平均净资产收益率(\(%\))?"), "加权平均净资产收益率"),
    (re.compile(r"^归属于本行普通股股东的每股净资产(\(人民币元\))?"), "归母净资产"),
        (re.compile(r"^所有者权益总额(\(元\))?"), "归母净资产"),
    (re.compile(r"^归属于上市公司普通股股东的净资产(\(元\))?"), "归母净资产"),
    (re.compile(r"^归属于上市公司普通股股东的每股净资产"), "每股净资产"),
    (re.compile(r"^归属于本行股东权益(\(元\))?"), "归母净资产"),
    (re.compile(r"^股东权益\(归属于母公司股东\)(\(元\))?"), "归母净资产"),
    (re.compile(r"^投资活动产生的现金流量净额(\(元\))?"), "投资现金流净额"),
    (re.compile(r"^筹资活动产生的现金流量净额(\(元\))?"), "筹资现金流净额"),
    (re.compile(r"^营业成本(\(元\))?"), "营业成本"),
    (re.compile(r"^财务费用(\(元\))?"), "财务费用"),
    (re.compile(r"^管理费用(\(元\))?"), "管理费用"),
    (re.compile(r"^销售费用(\(元\))?"), "销售费用"),
    (re.compile(r"^研发费用(\(元\))?"), "研发费用"),
    (re.compile(r"^投资收益(\(元\))?"), "投资收益"),
    (re.compile(r"^公允价值变动收益(\(元\))?"), "公允价值变动收益"),
    (re.compile(r"^总负债(\(元\))?"), "负债总额"),
    (re.compile(r"^总股本(\(股\))?"), "总股本"),
    (re.compile(r"^基本及稀释每股收益(\(元/股\))?"), "基本每股收益"),
    (re.compile(r"^归属于本行普通股股东的稀释每股收益(\(元/股\))?"), "稀释每股收益"),
    (re.compile(r"^扣除非经常性损益后归属于本行普通股股东的基本每股收益(\(元/股\))?"), "扣非基本每股收益"),
    (re.compile(r"^扣除非经常性损益后归属于本行普通股股东的加权平均净资产收益率(\(%\))?"), "扣非加权平均净资产收益率"),
    (re.compile(r"^扣除非经常性损益后的净利润\(归属于母公司股东\)(\(元\))?"), "扣非归母净利润"),
    (re.compile(r"^扣除非经常性损益后的净利润\(归属于母公司股东\)"), "扣非归母净利润"),
    (re.compile(r"^扣除非经常性损益后净利润(\(元\))?"), "扣非归母净利润"),
    # 新增：带单位后缀的变体（所有行业通用）
    (re.compile(r"^加权平均净资产收益率[-\-]?%?$"), "加权平均净资产收益率"),
    (re.compile(r"^基本每股收益[-\-]?人民币元/股$"), "基本每股收益"),
    (re.compile(r"^稀释每股收益[-\-]?人民币元/股$"), "稀释每股收益"),
    (re.compile(r"^扣除非经常性损益后的基本每股收益[-\-]?人民币元/股$"), "扣非基本每股收益"),
    (re.compile(r"^扣除非经常性损益后的加权平均净资产收益率[-\-]?%$"), "扣非加权平均净资产收益率"),
]

COMMON_SKIP_PATTERNS = [
    # 脚注/元数据行
    re.compile(r"^\(人民币百万元,特别注明除外\)"),
    re.compile(r"^\d{4}年\d{1,2}月\d{1,2}日"),
    # 非经常性损益明细（噪音）
    re.compile(r"^非经常性损益的所得税影响$"),
    re.compile(r"^影响少数股东净利润的非经常性损益$"),
    re.compile(r"^归属于公司普通股股东的非经常性损益$"),
    re.compile(r"^归属于公司普通股股东的非经常性损益合计$"),
    re.compile(r"^非经常性损益净额$"),
    re.compile(r"^非经常性损益总额$"),
    re.compile(r"^归属于少数股东的非经常性损益$"),
    re.compile(r"^归属于母公司普通股股东的非经常性损益合计$"),
    re.compile(r"^固定资产处置收益$"),
    re.compile(r"^处置固定资产净损益$"),
    re.compile(r"^其他净损益$"),
    re.compile(r"^赔款$"),
    # 政府补助明细
    re.compile(r"^与收益相关的政府补助"),
    re.compile(r"^与资产相关的政府补助$"),
    re.compile(r"^与企业日常活动无关的政府补助$"),
    re.compile(r"^政府补助\(注\)$"),
    # 营业外收支明细
    re.compile(r"^营业外支出$"),
    re.compile(r"^营业外收入$"),
    re.compile(r"^公益性捐赠支出$"),
    re.compile(r"^债务重组损失$"),
    re.compile(r"^违约金$"),
    re.compile(r"^罚款及滞纳金$"),
    re.compile(r"^罚款滞纳金$"),
    re.compile(r"^赔偿金、违约金及罚款支出$"),
    re.compile(r"^违约金和罚款收入$"),
    re.compile(r"^赔偿支出$"),
    re.compile(r"^收赔偿款$"),
    re.compile(r"^理赔及赔偿款$"),
    re.compile(r"^诉讼赔偿$"),
    re.compile(r"^违约赔偿$"),
    re.compile(r"^违约赔偿收入$"),
    re.compile(r"^捐赠利得$"),
    re.compile(r"^捐赠及其他$"),
    re.compile(r"^盘盈利得$"),
    re.compile(r"^非常损失$"),
    re.compile(r"^非货币性资产交换损失$"),
    re.compile(r"^非货币性资产交换利得$"),
    re.compile(r"^资产报废损失$"),
    re.compile(r"^非流动资产报废损失$"),
    re.compile(r"^非流动资产损毁报废利得$"),
    re.compile(r"^非流动资产损坏报废损失$"),
    re.compile(r"^非流动资产报废利得$"),
    re.compile(r"^无需支付的款项$"),
    re.compile(r"^无需支付款项$"),
    re.compile(r"^核销无需支付的款项$"),
    re.compile(r"^债务重组利得$"),
    re.compile(r"^债务重组收益$"),
    re.compile(r"^罚款及滞纳金支出$"),
    re.compile(r"^税收滞纳金及罚款支出$"),
    re.compile(r"^罚没利得$"),
    re.compile(r"^罚没利得$"),
    re.compile(r"^罚款滞纳金$"),
    re.compile(r"^采暖费等滞纳金收入$"),
    re.compile(r"^废品收入$"),
    re.compile(r"^持有其他非流动金融资产期间取得的分红收益收益$"),
    re.compile(r"^其他权益工具投资在持有期间取得的股利收入$"),
    re.compile(r"^碳排放交易收入$"),
    re.compile(r"^远期结售汇盈亏$"),
    re.compile(r"^理财产品$"),
    re.compile(r"^自主就业退役士兵税收优惠$"),
    re.compile(r"^小规模纳税人增值税减免$"),
    re.compile(r"^客户品质扣款$"),
    re.compile(r"^往来款核销$"),
    re.compile(r"^子公司分红$"),
    re.compile(r"^结算准备金额$"),
    re.compile(r"^业务类赔款及损失收回$"),
    re.compile(r"^接受捐赠$"),
    re.compile(r"^长期待摊费用处置利得$"),
    re.compile(r"^其他支出$"),
    re.compile(r"^其他资产$"),
    re.compile(r"^流动资产与流动负债的比例"),
    re.compile(r"^净资本与净资产的比例"),
    re.compile(r"^净资本与风险资本准备总额的比例"),
    re.compile(r"^净资本$"),
    re.compile(r"^负债与净资产的比例"),
    re.compile(r"^营业收入扣除后金额"),
    re.compile(r"^营业收入扣除金额"),
    re.compile(r"^正常经营之外的其他业务收入"),
    re.compile(r"^企业取得子公司、联营企业及合营企业的投资成本小于取得投资时应享有被投资单位可辨认净资产公允价值产生的收益$"),
    re.compile(r"^同一控制下企业合并产生的子公司期初至合并日的当期净损益$"),
    re.compile(r"^回购或现金分红等减少的、归属于公司普通股股东的净资产$"),
    re.compile(r"^减少净资产次月起至报告期期末的累计月数$"),
    re.compile(r"^归属于公司普通股股东的期初净资产$"),
    re.compile(r"^发行在外的普通股加权平均数$"),
    re.compile(r"^期初股份总数$"),
    re.compile(r"^报告期月份数$"),
    re.compile(r"^加权平均普通股股本数"),
    re.compile(r"^归属于本行永续债投资者的净利润$"),
    re.compile(r"^归属于上市公司$"),
    re.compile(r"^经营活动产生的现金$"),
    re.compile(r"^采用公允价值模式进行后续计量$"),
    re.compile(r"^主要会计数据$"),
    re.compile(r"^资产摊销费用$"),
    re.compile(r"^折旧费用$"),
    re.compile(r"^利息支出$"),
    re.compile(r"^金融资产终止确认的投资收益$"),
    re.compile(r"^资产处置收益$"),
    re.compile(r"^汇兑损益$"),
    re.compile(r"^应收账款保理支出$"),
    re.compile(r"^应收款项融资$"),
    re.compile(r"^债权投资在持有期间取得的利息收入$"),
    re.compile(r"^其他流动负债$"),
    re.compile(r"^交易性金融负债$"),
    re.compile(r"^处置交易性金融资产取得的投资收益$"),
    re.compile(r"^处置其他非流动金融资产取得的投资收益$"),
    re.compile(r"^其他非流动金融资产$"),
    re.compile(r"^人员人工费用$"),
]


# ─────────────────────────────────────────────
# 银行业规则包
# ─────────────────────────────────────────────

BANKING_INCLUDE_RULES = [
    (re.compile(r"^净利差(\(%\))?"), "净利差"),
    (re.compile(r"^净利息收益率(\(%\))?"), "净利息收益率"),
    (re.compile(r"^平均总资产回报率(\(%\))?"), "平均总资产回报率"),
    (re.compile(r"^平均资产回报率(\(%\))?"), "平均总资产回报率"),  # 别名
    (re.compile(r"^成本占收入比率(\(%\))?"), "成本占收入比率"),
    (re.compile(r"^成本收入比(\(%\))?"), "成本占收入比率"),
    (re.compile(r"^利息净收入(\(元\))?"), "利息净收入"),
    (re.compile(r"^手续费及佣金净收入占营业收入比率(\(%\))?"), "手续费及佣金净收入占营业收入比率"),
    (re.compile(r"^风险加权资产(\(元\))?"), "风险加权资产"),
    (re.compile(r"^贷款和垫款总额(\(元\))?"), "贷款和垫款总额"),
    (re.compile(r"^客户存款总额(\(元\))?"), "客户存款总额"),
    (re.compile(r"^不良贷款率(\(%\))?"), "不良贷款率"),
    (re.compile(r"^拨备覆盖率(\(%\))?"), "拨备覆盖率"),
    (re.compile(r"^拨备率(\(%\))?"), "拨备率"),
    (re.compile(r"^资本充足率(\(%\))?"), "资本充足率"),
    (re.compile(r"^一级资本充足率(\(%\))?"), "一级资本充足率"),
    (re.compile(r"^核心一级资本充足率(\(%\))?"), "核心一级资本充足率"),
    (re.compile(r"^资本净额(\(元\))?"), "资本净额"),
    (re.compile(r"^净息差(\(%\))?"), "净利息收益率"),  # 别名
    (re.compile(r"^非利息收入(\(元\))?"), "非利息收入"),
    (re.compile(r"^非利息净收入(\(元\))?"), "非利息收入"),  # 别名
    (re.compile(r"^手续费及佣金净收入(\(元\))?"), "手续费及佣金净收入"),
    (re.compile(r"^归属于本行普通股股东的加权平均净资产收益率(\(%\))?"), "加权平均净资产收益率"),
    (re.compile(r"^归属于本行股东的平均总资产收益率(\(%\))?"), "平均总资产回报率"),
    (re.compile(r"^正常贷款(\(元\))?"), "正常贷款"),
    (re.compile(r"^不良贷款(\(元\))?"), "不良贷款"),
    (re.compile(r"^贷款拨备率(\(%\))?"), "贷款拨备率"),
    (re.compile(r"^资本利润率(\(%\))?"), "资本利润率"),
    (re.compile(r"^杠杆率(\(%\))?"), "杠杆率"),
    (re.compile(r"^客户存款(\(元\))?"), "客户存款"),
    (re.compile(r"^客户贷款(\(元\))?"), "客户贷款"),
    (re.compile(r"^二级资本净额(\(元\))?"), "二级资本净额"),
    (re.compile(r"^其他一级资本净额(\(元\))?"), "其他一级资本净额"),
]

BANKING_SKIP_PATTERNS = [
    # 银行业特有噪音
    re.compile(r"^信用减值损失"),
    re.compile(r"^贷款减值准备"),
    re.compile(r"^一级资本净额$"),
    re.compile(r"^核心一级资本净额$"),
    re.compile(r"^利息偿付率"),
    re.compile(r"^贷款偿还率"),
    # 存款结构细分（不是核心财务指标）
    re.compile(r"^公司活期存款$"),
    re.compile(r"^公司定期存款$"),
    re.compile(r"^零售活期存款$"),
    re.compile(r"^零售定期存款$"),
    re.compile(r"^同业及其他金融机构存放款项$"),
    re.compile(r"^业务及管理费$"),
    re.compile(r"^贷款损失准备"),
]


# ─────────────────────────────────────────────
# 证券/期货规则包
# ─────────────────────────────────────────────

SECURITIES_INCLUDE_RULES = [
    (re.compile(r"^手续费及佣金净收入(\(元\))?"), "手续费及佣金净收入"),
    (re.compile(r"^投资银行业务收入(\(元\))?"), "投资银行业务收入"),
    (re.compile(r"^资产管理业务收入(\(元\))?"), "资产管理业务收入"),
    (re.compile(r"^经纪业务手续费净收入(\(元\))?"), "经纪业务手续费净收入"),
    (re.compile(r"^投资收益(\(元\))?"), "投资收益"),
    (re.compile(r"^公允价值变动收益(\(元\))?"), "公允价值变动收益"),
]

SECURITIES_SKIP_PATTERNS = []


# ─────────────────────────────────────────────
# 食品饮料规则包
# ─────────────────────────────────────────────

FOOD_BEVERAGE_INCLUDE_RULES = [
    (re.compile(r"^销售量$"), "销售量"),
    (re.compile(r"^产量$"), "产量"),
    (re.compile(r"^产能利用率$"), "产能利用率"),
    (re.compile(r"^市场份额$"), "市场份额"),
]

FOOD_BEVERAGE_SKIP_PATTERNS = [
    # 产品线名称（不是财务指标）
    re.compile(r"^榨菜$"),
    re.compile(r"^泡菜$"),
    re.compile(r"^萝卜$"),
    re.compile(r"^酱油$"),
    re.compile(r"^醋$"),
    re.compile(r"^其他产品$"),   # 产品线汇总
    re.compile(r"^其他业务$"),   # 业务描述
    re.compile(r"^主营业务$"),   # 业务描述
    re.compile(r"^其他业务收入$"),  # 业务细分
    # 食品行业年报中常出现的非财务行
    re.compile(r"^鲜脆菜丝$"),
    re.compile(r"^脆口榨菜芯$"),
]


# ─────────────────────────────────────────────
# 规则包注册表
# ─────────────────────────────────────────────

INDUSTRY_RULE_PACKAGES = {
    "banking": {
        "include": BANKING_INCLUDE_RULES,
        "skip": BANKING_SKIP_PATTERNS,
    },
    "securities": {
        "include": SECURITIES_INCLUDE_RULES,
        "skip": SECURITIES_SKIP_PATTERNS,
    },
    "food_beverage": {
        "include": FOOD_BEVERAGE_INCLUDE_RULES,
        "skip": FOOD_BEVERAGE_SKIP_PATTERNS,
    },
    # 其他行业暂无特有规则，只用通用规则
    "insurance": {"include": [], "skip": []},
    "automotive": {"include": [], "skip": []},
    "pharma": {"include": [], "skip": []},
    "software_it": {"include": [], "skip": []},
    "semiconductor": {"include": [], "skip": []},
    "power_energy": {"include": [], "skip": []},
    "chemicals": {"include": [], "skip": []},
    "environmental": {"include": [], "skip": []},
    "telecom_electronics": {"include": [], "skip": []},
    "home_appliances": {"include": [], "skip": []},
    "aerospace": {"include": [], "skip": []},
    "new_materials": {"include": [], "skip": []},
}


def get_rules_for_industry(industry_alias: Optional[str]) -> tuple[list, list]:
    """
    根据行业别名获取该行业的规则包。
    
    返回: (include_rules, skip_patterns)
    通用规则始终排在最前面，行业规则排在后面（优先级更高，可覆盖通用规则）。
    """
    include = list(COMMON_INCLUDE_RULES)
    skip = list(COMMON_SKIP_PATTERNS)
    
    if industry_alias and industry_alias in INDUSTRY_RULE_PACKAGES:
        pkg = INDUSTRY_RULE_PACKAGES[industry_alias]
        include.extend(pkg.get("include", []))
        skip.extend(pkg.get("skip", []))
    
    return include, skip
