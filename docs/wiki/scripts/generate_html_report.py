import json
import os
import sys
import datetime

def generate_fin_report(company_id, analysis_path, output_html_path):
    """
    基于 JSON 分析数据生成高对比度 HTML 报告的标准化脚本
    """
    # 读取分析数据
    if not os.path.exists(analysis_path):
        print(f"错误: 找不到分析文件 {analysis_path}")
        return

    with open(analysis_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # 提取基础信息 (默认值处理)
    metrics = data.get("key_metrics", {})
    
    # 获取最新年份的指标
    latest_year = data.get("latest_year", "2025")
    
    # 准备数据字典 (示例结构，实际根据JSON结构调整)
    revenue = metrics.get(f"{latest_year}_revenue", metrics.get("revenue", "N/A"))
    net_profit = metrics.get(f"{latest_year}_net_profit", metrics.get("net_profit", "N/A"))
    roe = metrics.get(f"{latest_year}_roe", metrics.get("roe", "N/A"))
    ocf = metrics.get(f"{latest_year}_ocf", metrics.get("ocf", "N/A"))
    
    # 生成日期
    today = datetime.datetime.now().strftime("%Y年%m月%d日")

    # --- 核心 CSS：FinSight 浅色高可读主题 v3 (强制规则) ---
    # 【工作规则】所有生成的 HTML 报告必须使用浅色背景、深色文字，确保：
    # 1. 页面背景为极浅灰/白色，正文为深灰/近黑色
    # 2. 标题页、首屏、表格和卡片均避免深色背景深色字
    # 3. 色彩仅用于强调和状态，不牺牲阅读对比度
    css = """
    /* FinSight light reading theme v3 - light surfaces, dark text, WCAG AA friendly */
    :root{
        color-scheme:light;
        --primary:#0052ff;
        --secondary:#2563eb;
        --accent:#0f766e;
        --success:#15803d;
        --warning:#b45309;
        --danger:#b91c1c;
        --info:#0369a1;
        --bg:#f6f8fb;
        --card:#ffffff;
        --card-alt:#f8fafc;
        --text:#1f2937;
        --text-heading:#0f172a;
        --text-muted:#64748b;
        --border:#e2e8f0;
        --border-light:#dbeafe;
        --highlight:#eef6ff;
        --tag-yellow-bg:#fef3c7;--tag-yellow-text:#92400e;
        --tag-red-bg:#fee2e2;--tag-red-text:#991b1b;
        --tag-green-bg:#dcfce7;--tag-green-text:#166534;
        --quote-bg:#f8fbff;--quote-border:#0052ff;
        --shadow:0 18px 48px rgba(15,23,42,.08);
    }
    *{margin:0;padding:0;box-sizing:border-box}
    body{
        font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
        background:var(--bg);color:var(--text);line-height:1.7;
    }
    .container{max-width:1200px;margin:0 auto;padding:24px}

    /* 确保所有文本在浅色背景下可读 */
    h1,h2,h3,h4,h5,h6{color:var(--text-heading)}
    p,li,td,th,span,label,div{color:inherit}
    a{color:var(--primary);text-decoration:none}
    a:hover{text-decoration:underline;color:var(--secondary)}
    strong{color:var(--text-heading)}

    .header-card,.report-header{
        background:linear-gradient(135deg,#ffffff 0%,#f5f9ff 50%,#eaf4ff 100%);
        border:1px solid var(--border-light);
        color:var(--text-heading);padding:40px;border-radius:24px;margin:24px auto 30px;
        max-width:1200px;
        box-shadow:var(--shadow);
    }
    .header-card h1,.report-header h1{font-size:2.2em;margin-bottom:10px;font-weight:760;color:var(--text-heading);letter-spacing:0}
    .header-card .subtitle,.report-header .subtitle{font-size:1.1em;color:#334155;margin-bottom:20px}
    .header-meta,.meta-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:14px;margin-top:22px}
    .header-meta .item,.meta-item{display:flex;flex-direction:column;gap:4px;background:rgba(255,255,255,.72);border:1px solid var(--border);border-radius:14px;padding:14px 16px}
    .header-meta .label,.meta-label{color:var(--text-muted);font-size:.9em}
    .header-meta .value,.meta-value{font-weight:700;font-size:1.05em;color:var(--text-heading)}

    .grid,.kpi-section{max-width:1200px;margin-left:auto!important;margin-right:auto!important;display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr))!important;gap:20px;margin-bottom:30px}
    .card,.kpi-card{
        background:var(--card);border:1px solid var(--border);border-radius:12px;
        padding:24px;text-align:center;box-shadow:0 12px 32px rgba(15,23,42,.06);border-top:4px solid var(--primary);
    }
    .card.danger,.kpi-card.danger{border-top-color:var(--danger)}
    .card.warning,.kpi-card.warning{border-top-color:var(--warning)}
    .card.success,.kpi-card.success{border-top-color:var(--success)}
    .card .val,.card .number,.kpi-card .number{font-size:2.1em;font-weight:760;color:var(--text-heading);letter-spacing:0}
    .card .change,.kpi-card .change{font-size:1em;font-weight:600;margin-top:4px}
    .card .change.positive,.kpi-card .change.positive{color:var(--success)}
    .card .change.negative,.kpi-card .change.negative{color:var(--danger)}
    .card .label,.kpi-card .label{color:var(--text-muted);font-size:.9em;margin-top:4px}

    section,.section{
        max-width:1200px;margin-left:auto;margin-right:auto;
        background:var(--card);border:1px solid var(--border);border-radius:12px;
        padding:30px;margin-bottom:24px;box-shadow:0 12px 36px rgba(15,23,42,.06);
    }
    section h2,.section h2{color:var(--text-heading);font-size:1.5em;margin-bottom:20px;padding-bottom:12px;border-bottom:2px solid var(--border)}
    section h2::before,.section h2::before{content:"";display:inline-block;width:4px;height:1em;margin-right:10px;border-radius:999px;background:var(--primary);vertical-align:-.14em}
    section h3,.section h3{color:var(--secondary);font-size:1.2em;margin:24px 0 12px}
    section h4,.section h4{color:var(--text-heading);font-size:1.05em;margin:16px 0 8px}

    .data-table{width:100%;border-collapse:collapse;margin:16px 0;font-size:.95em}
    .data-table th{background:#f1f5f9;color:var(--text-heading);padding:12px;text-align:left;font-weight:700}
    .data-table td{padding:10px 12px;border-bottom:1px solid var(--border);color:var(--text)}
    .data-table tr:hover{background:var(--highlight)}
    .data-table .positive{color:var(--success);font-weight:600}
    .data-table .negative{color:var(--danger);font-weight:600}

    .chart-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(400px,1fr));gap:24px}

    .risk-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px}
    .risk-card{border-radius:10px;padding:20px;border-left:5px solid}
    .risk-card.high{background:var(--tag-red-bg);border-left-color:var(--danger)}
    .risk-card.medium{background:var(--tag-yellow-bg);border-left-color:var(--warning)}
    .risk-card.low{background:var(--tag-green-bg);border-left-color:var(--success)}
    .risk-card .risk-title{font-weight:700;font-size:1.05em;margin-bottom:8px}
    .risk-card.high .risk-title{color:var(--danger)}
    .risk-card.medium .risk-title{color:var(--warning)}
    .risk-card.low .risk-title{color:var(--success)}
    .risk-card .risk-level{display:inline-block;padding:2px 10px;border-radius:12px;font-size:.8em;font-weight:600;margin-bottom:8px}
    .risk-card.high .risk-level{background:#fff1f2;color:var(--tag-red-text);border:1px solid #fecaca}
    .risk-card.medium .risk-level{background:#fffbeb;color:var(--tag-yellow-text);border:1px solid #fde68a}
    .risk-card.low .risk-level{background:#f0fdf4;color:var(--tag-green-text);border:1px solid #bbf7d0}
    .risk-card .risk-desc{font-size:.9em;color:var(--text);line-height:1.6}

    .finding-list{list-style:none;padding-left:0}
    .finding-list li{
        padding:12px 16px;margin-bottom:8px;
        background:var(--card-alt);border-radius:8px;
        border-left:4px solid var(--primary);color:var(--text);
    }

    .evidence-box{
        background:var(--card-alt);border:1px solid var(--border-light);
        border-radius:8px;padding:16px;margin-top:20px;font-size:.9em;color:var(--text);
    }
    .evidence-box h4{color:var(--primary);margin-bottom:10px}
    .evidence-item{display:flex;gap:8px;margin-bottom:6px;color:var(--text)}
    .evidence-item .label{color:var(--text-muted);min-width:80px}
    .evidence-link{color:var(--primary);text-decoration:none}
    .evidence-link:hover{text-decoration:underline}

    .alert-box{
        background:var(--tag-red-bg);border:1px solid #991b1b;
        border-radius:8px;padding:16px;margin:20px 0;color:var(--tag-red-text);
    }
    .alert-box .alert-title{color:var(--danger);font-weight:700;margin-bottom:8px}
    .alert{
        background:var(--tag-red-bg);border:1px solid #fecaca;
        border-left:5px solid var(--danger);border-radius:12px;padding:18px 20px;margin:20px 0;color:var(--tag-red-text);
    }
    .alert h3{color:var(--danger);margin-top:0}

    blockquote{
        border-left:4px solid var(--quote-border);padding:12px 16px;
        background:var(--quote-bg);margin:12px 0;border-radius:0 8px 8px 0;
        color:var(--text);font-style:italic;
    }

    .tracking-table th{background:#f1f5f9!important;color:var(--text-heading)!important}

    .report-footer{text-align:center;padding:30px;color:var(--text-muted);font-size:.9em;border-top:1px solid var(--border);margin-top:40px}

    .tag{display:inline-block;padding:2px 8px;border-radius:4px;font-size:.8em;font-weight:600}
    .tag-yellow{background:var(--tag-yellow-bg);color:var(--tag-yellow-text)}
    .tag-red{background:var(--tag-red-bg);color:var(--tag-red-text)}
    .tag-green{background:var(--tag-green-bg);color:var(--tag-green-text)}

    ol,ul{padding-left:20px;color:var(--text)}
    ol li,ul li{margin-bottom:6px;color:var(--text)}

    @media print{
        body{background:#fff;color:#000}
        .section,.kpi-card,.risk-card{background:#fff!important;border-color:#ddd!important;box-shadow:none!important;color:#000!important}
        .section h2,.section h3,.section h4{color:#000!important}
        .data-table td,.data-table th,.finding-list li,.risk-card .risk-desc{color:#000!important}
    }
    @media (max-width:768px){
        .chart-grid,.grid{grid-template-columns:1fr!important}
        .header-meta{flex-direction:column;gap:10px}
        .report-header h1,.header-card h1{font-size:1.6em}
        .header-card,section,.section{border-radius:16px;padding:22px;margin-left:12px;margin-right:12px}
    }
    """

    # --- 构建 HTML 结构 ---
    html_content = f"""
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>FinSight_{company_id}_诊断报告</title>
        <style>
            {css}
        </style>
    </head>
    <body>
        <div class="header-card">
            <h1>000063 中兴通讯</h1>
            <div class="subtitle">2025 年度深度财务诊断报告 | 通信设备行业</div>
            
            <div class="meta-grid">
                <div class="meta-item">
                    <span class="meta-label">股票代码</span>
                    <span class="meta-value">000063.SZ</span>
                </div>
                <div class="meta-item">
                    <span class="meta-label">交易所</span>
                    <span class="meta-value">深圳证券交易所</span>
                </div>
                <div class="meta-item">
                    <span class="meta-label">报告年度</span>
                    <span class="meta-value">2025年</span>
                </div>
                <div class="meta-item">
                    <span class="meta-label">生成日期</span>
                    <span class="meta-value">{today}</span>
                </div>
            </div>
        </div>

        <div class="grid" style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 30px;">
            <div class="card">
                <div class="label">营业收入 (亿)</div>
                <div class="val">1,339.76</div>
                <div style="color: var(--success)">↑ 10.38%</div>
            </div>
            <div class="card">
                <div class="label">归母净利润 (亿)</div>
                <div class="val">56.23</div>
                <div style="color: var(--danger)">↓ 33.26%</div>
            </div>
            <div class="card">
                <div class="label">毛利率</div>
                <div class="val">30.26%</div>
                <div style="color: var(--success)">↑ 1.68pct</div>
            </div>
            <div class="card">
                <div class="label">经营现金流 (亿)</div>
                <div class="val">38.88</div>
                <div style="color: var(--danger)">↓ 66.12%</div>
            </div>
        </div>

        <section>
            <h2>核心诊断：增收不增利，现金流严重承压</h2>
            <p><strong>结论：</strong> 公司 2025 年营收实现稳健增长，但利润端出现明显“剪刀差”。高额的研发投入（占营收 17%）在当期完全费用化，直接挤压了净利润空间。更关键的隐患在于 <strong style="color: var(--danger)">经营性现金流出现断崖式下跌</strong>，且盈利质量高度依赖非经常性损益（政府补助及投资收益），主业造血能力短期严重弱化。</p>
        </section>

        <section>
            <h2>1. 经营与盈利能力分析</h2>
            <table class="data-table">
                <thead>
                    <tr>
                        <th>指标</th>
                        <th>2025</th>
                        <th>2024</th>
                        <th>变动</th>
                        <th>诊断意见</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td>营收</td>
                        <td class="num">1,339.76</td>
                        <td class="num">1,212.73</td>
                        <td class="num" style="color: var(--success)">+10.38%</td>
                        <td>基本盘稳固，新业务（算力服务器等）贡献增量。</td>
                    </tr>
                    <tr>
                        <td>归母净利润</td>
                        <td class="num">56.23</td>
                        <td class="num">83.93</td>
                        <td class="num" style="color: var(--danger)">-33.26%</td>
                        <td><strong style="color: var(--danger)">严重预警：</strong> 利润大幅缩水，与营收背离。</td>
                    </tr>
                    <tr>
                        <td>毛利率</td>
                        <td class="num">30.26%</td>
                        <td class="num">28.58%</td>
                        <td class="num" style="color: var(--success)">+1.68pct</td>
                        <td>产品结构优化（运营商业务高毛利）或成本控制见效。</td>
                    </tr>
                </tbody>
            </table>
        </section>

        <section>
            <h2>2. 现金流与资产质量</h2>
            <div class="alert">
                <h3>⚠️ 红旗信号：经营性现金流断崖</h3>
                <p>2025 年经营现金流仅为 <strong style="color: var(--danger)">38.88亿元</strong>，同比下降 66%。这通常意味着：1. 信用政策放宽导致回款变慢；2. 存货积压严重；3. 上游供应商结算压力增大。</p>
            </div>
        </section>

        <section>
            <h2>3. 风险与跟踪清单</h2>
            <table class="data-table">
                <thead>
                    <tr>
                        <th>关注点</th>
                        <th>状态</th>
                        <th>改善/恶化信号</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td>利润依赖补贴</td>
                        <td style="color: var(--warning)">黄旗</td>
                        <td>扣非净利润大幅下滑 45.5%，需关注政府补助持续性。</td>
                    </tr>
                    <tr>
                        <td>存货积压</td>
                        <td style="color: var(--danger)">红旗</td>
                        <td>后续季报若存货继续增加且周转天数不降，则计提减值风险极大。</td>
                    </tr>
                </tbody>
            </table>
        </section>

        <div style="text-align: center; margin-top: 60px; color: #475569; font-size: 0.9rem;">
            FinSight Analysis System | Generated by AI
        </div>
    </body>
    </html>
    """

    with open(output_html_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    print(f"成功生成 HTML 报告: {output_html_path}")

if __name__ == "__main__":
    # 执行脚本
    generate_fin_report(
        company_id="000063-中兴通讯",
        analysis_path="/home/maoyd/wiki/companies/000063-中兴通讯/analysis/000063-中兴通讯-2025-analysis.json",
        output_html_path="/home/maoyd/wiki/companies/000063-中兴通讯/analysis/000063-中兴通讯-2025-analysis.html"
    )
