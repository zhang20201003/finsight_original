#!/usr/bin/env python3
"""
模块6: 合并HTML报告生成器
将五大模块的输出合并为单个HTML文件。
命名格式: <stock_code>-<company_short_name>-跟踪报告-<date>.html

样式规则（已固化）：
- 背景色：白色 (#ffffff)，确保打印和屏幕阅读的高可读性
- 文本色：深灰 (#1f2328)，对比度符合 WCAG AA 标准
- 辅助色：GitHub Light 主题色系，蓝色 #0969da、红色 #cf222e 等
- 禁止：深色/暗色主题，避免在白色背景上使用低对比度文字
"""

import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict

WIKISET_DIR = Path("/home/maoyd/wiki/wikiset")
if str(WIKISET_DIR) not in sys.path:
    sys.path.insert(0, str(WIKISET_DIR))

from company_identity import company_dir_path, generated_report_filename
from finsight_tracking_rules import write_report_manifest


def markdown_to_html(md: str) -> str:
    """简易 Markdown 转 HTML"""
    html = md
    
    # 转义HTML特殊字符
    html = html.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    
    # 代码块
    html = re.sub(r'```json\n(.*?)```', r'<pre class="code-block json"><code>\1</code></pre>', html, flags=re.DOTALL)
    html = re.sub(r'```\n(.*?)```', r'<pre class="code-block"><code>\1</code></pre>', html, flags=re.DOTALL)
    
    # 标题
    html = re.sub(r'^###### (.*?)$', r'<h6>\1</h6>', html, flags=re.MULTILINE)
    html = re.sub(r'^##### (.*?)$', r'<h5>\1</h5>', html, flags=re.MULTILINE)
    html = re.sub(r'^#### (.*?)$', r'<h4>\1</h4>', html, flags=re.MULTILINE)
    html = re.sub(r'^### (.*?)$', r'<h3>\1</h3>', html, flags=re.MULTILINE)
    html = re.sub(r'^## (.*?)$', r'<h2>\1</h2>', html, flags=re.MULTILINE)
    html = re.sub(r'^# (.*?)$', r'<h1>\1</h1>', html, flags=re.MULTILINE)
    
    # 粗体/斜体
    html = re.sub(r'\*\*\*(.*?)\*\*\*', r'<strong><em>\1</em></strong>', html)
    html = re.sub(r'\*\*(.*?)\*\*', r'<strong>\1</strong>', html)
    html = re.sub(r'\*(.*?)\*', r'<em>\1</em>', html)
    
    # 行内代码
    html = re.sub(r'`(.*?)`', r'<code>\1</code>', html)
    
    # 引用块
    lines = html.split('\n')
    result = []
    in_quote = False
    for line in lines:
        if line.startswith('> '):
            if not in_quote:
                result.append('<blockquote>')
                in_quote = True
            result.append(line[2:] + '<br>')
        else:
            if in_quote:
                result.append('</blockquote>')
                in_quote = False
            result.append(line)
    if in_quote:
        result.append('</blockquote>')
    html = '\n'.join(result)
    
    # 表格
    lines = html.split('\n')
    result = []
    in_table = False
    for line in lines:
        if '|' in line and not line.strip().startswith('<'):
            cells = [c.strip() for c in line.split('|') if c.strip()]
            if cells and all(c.replace('-', '').replace(':', '') == '' for c in cells):
                # 分隔行，跳过
                continue
            if not in_table:
                result.append('<table>')
                in_table = True
            result.append('<tr><td>' + '</td><td>'.join(cells) + '</td></tr>')
        else:
            if in_table:
                result.append('</table>')
                in_table = False
            result.append(line)
    if in_table:
        result.append('</table>')
    html = '\n'.join(result)
    
    # 列表
    lines = html.split('\n')
    result = []
    in_ul = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith('- ') or stripped.startswith('* '):
            if not in_ul:
                result.append('<ul>')
                in_ul = True
            content = stripped[2:]
            result.append(f'<li>{content}</li>')
        else:
            if in_ul and stripped and not stripped.startswith('<'):
                result.append('</ul>')
                in_ul = False
            result.append(line)
    if in_ul:
        result.append('</ul>')
    html = '\n'.join(result)
    
    # 水平线
    html = re.sub(r'^---+$', '<hr>', html, flags=re.MULTILINE)
    
    # 段落（简单处理：空行分隔）
    paragraphs = html.split('\n\n')
    new_paragraphs = []
    for p in paragraphs:
        p = p.strip()
        if not p:
            continue
        if p.startswith('<') and not p.startswith('<blockquote>'):
            new_paragraphs.append(p)
        else:
            new_paragraphs.append(f'<p>{p}</p>')
    html = '\n\n'.join(new_paragraphs)
    
    return html


def read_markdown_file(path: str) -> str:
    """读取 Markdown 文件内容"""
    if not path or not os.path.exists(path):
        return "<p><em>文件不存在或暂不可用</em></p>"
    with open(path, 'r', encoding='utf-8') as f:
        return f.read()


def parse_tracking_items(content: str) -> Dict:
    """解析 tracking-items.md 为结构化数据"""
    items = {
        "summary": {},
        "high_priority": [],
        "all_items": []
    }
    
    # 提取分类汇总
    summary_match = re.search(r'## 分类汇总\n\n(.*?)(?=\n## )', content, re.DOTALL)
    if summary_match:
        summary_text = summary_match.group(1)
        for line in summary_text.split('\n'):
            match = re.search(r'\*\*(.*?)\*\*:\s*(\d+)\s*项', line)
            if match:
                items["summary"][match.group(1)] = int(match.group(2))
    
    # 提取高优先级事项
    item_blocks = re.split(r'\n---\n', content)
    for block in item_blocks:
        if '🔴' in block or 'high' in block:
            title_match = re.search(r'### .*?\| (.*?)(?:\n|$)', block)
            desc_match = re.search(r'\*\*描述\*\*:\s*(.*?)(?:\n|$)', block)
            if title_match and desc_match:
                items["high_priority"].append({
                    "title": title_match.group(1).strip(),
                    "description": desc_match.group(1).strip()
                })
    
    return items


def generate_html_report(
    stock_code: str,
    company_name: str,
    wiki_base: str = "/home/maoyd/wiki",
    report_date: str = None,
) -> str:
    """
    生成合并HTML报告
    
    命名格式: <stock_code>-<company_short_name>-跟踪报告-<date>.html
    """
    if report_date is None:
        report_date = datetime.now().strftime("%Y-%m-%d")
    
    company_dir = str(company_dir_path(wiki_base, stock_code, company_name))
    tracking_dir = os.path.join(company_dir, "tracking")
    
    # 读取各模块数据
    tracking_items_path = os.path.join(tracking_dir, "tracking-items.md")
    sentiment_dir = os.path.join(tracking_dir, "sentiment")
    metrics_dir = os.path.join(tracking_dir, "metrics")
    alerts_dir = os.path.join(tracking_dir, "alerts")
    updates_dir = os.path.join(tracking_dir, "updates")
    
    # 读取 tracking-items
    tracking_items_content = read_markdown_file(tracking_items_path)
    tracking_items_html = markdown_to_html(tracking_items_content)
    tracking_items_data = parse_tracking_items(tracking_items_content)
    
    # 读取最新舆情
    sentiment_files = sorted([f for f in os.listdir(sentiment_dir) if f.endswith('.md')], reverse=True) if os.path.exists(sentiment_dir) else []
    sentiment_content = read_markdown_file(os.path.join(sentiment_dir, sentiment_files[0])) if sentiment_files else ""
    sentiment_html = markdown_to_html(sentiment_content) if sentiment_content else "<p><em>暂无舆情数据</em></p>"
    
    # 读取最新指标
    metrics_files = sorted([f for f in os.listdir(metrics_dir) if f.endswith('.md')], reverse=True) if os.path.exists(metrics_dir) else []
    metrics_content = read_markdown_file(os.path.join(metrics_dir, metrics_files[0])) if metrics_files else ""
    metrics_html = markdown_to_html(metrics_content) if metrics_content else "<p><em>暂无指标数据</em></p>"
    
    # 读取最新预警
    alert_files = sorted([f for f in os.listdir(alerts_dir) if f.endswith('.md')], reverse=True) if os.path.exists(alerts_dir) else []
    alerts_content = read_markdown_file(os.path.join(alerts_dir, alert_files[0])) if alert_files else ""
    alerts_html = markdown_to_html(alerts_content) if alerts_content else "<p><em>当前无活跃预警</em></p>"
    
    # 读取最新更新记录
    update_files = sorted([f for f in os.listdir(updates_dir) if f.endswith('.md') and not os.path.isdir(os.path.join(updates_dir, f))], reverse=True) if os.path.exists(updates_dir) else []
    update_content = read_markdown_file(os.path.join(updates_dir, update_files[0])) if update_files else ""
    update_html = markdown_to_html(update_content) if update_content else ""
    
    # 计算统计
    total_items = sum(tracking_items_data.get("summary", {}).values())
    high_priority_count = len(tracking_items_data.get("high_priority", []))
    alert_count = len(alert_files)
    
    # 构建HTML
    html = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{company_name} ({stock_code}) 跟踪报告 - {report_date}</title>
    <style>
        :root {{
            color-scheme: light;
            --bg-primary: #ffffff;
            --bg-readable: #fafafa;
            --bg-secondary: #f6f8fa;
            --bg-tertiary: #eaeef2;
            --border-color: #d0d7de;
            --text-primary: #1f2328;
            --text-secondary: #656d76;
            --text-muted: #8c959f;
            --accent-blue: #0969da;
            --accent-green: #1a7f37;
            --accent-yellow: #9a6700;
            --accent-orange: #bc4c00;
            --accent-red: #cf222e;
            --accent-purple: #8250df;
        }}
        
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans SC', sans-serif;
            background: var(--bg-primary);
            background-color: #ffffff;
            color: var(--text-primary);
            line-height: 1.6;
            min-height: 100vh;
        }}
        
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
        }}
        
        /* 头部 */
        .header {{
            background: linear-gradient(135deg, var(--bg-secondary) 0%, var(--bg-tertiary) 100%);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 32px;
            margin-bottom: 24px;
            position: relative;
            overflow: hidden;
        }}
        
        .header::before {{
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 3px;
            background: linear-gradient(90deg, var(--accent-blue), var(--accent-purple), var(--accent-red));
        }}
        
        .header h1 {{
            font-size: 28px;
            font-weight: 700;
            margin-bottom: 8px;
            color: var(--text-primary);
        }}
        
        .header .subtitle {{
            color: var(--text-secondary);
            font-size: 16px;
        }}
        
        .header .meta {{
            margin-top: 16px;
            display: flex;
            gap: 24px;
            flex-wrap: wrap;
        }}
        
        .header .meta-item {{
            display: flex;
            align-items: center;
            gap: 6px;
            color: var(--text-muted);
            font-size: 14px;
        }}
        
        .header .meta-item .icon {{
            font-size: 16px;
        }}
        
        /* 统计卡片 */
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }}
        
        .stat-card {{
            background: var(--bg-secondary);
            border: 1px solid var(--border-color);
            border-radius: 10px;
            padding: 20px;
            text-align: center;
            transition: transform 0.2s, border-color 0.2s;
        }}
        
        .stat-card:hover {{
            transform: translateY(-2px);
            border-color: var(--accent-blue);
        }}
        
        .stat-card .number {{
            font-size: 32px;
            font-weight: 700;
            margin-bottom: 4px;
        }}
        
        .stat-card .label {{
            color: var(--text-secondary);
            font-size: 14px;
        }}
        
        .stat-card.blue .number {{ color: var(--accent-blue); }}
        .stat-card.yellow .number {{ color: var(--accent-yellow); }}
        .stat-card.orange .number {{ color: var(--accent-orange); }}
        .stat-card.red .number {{ color: var(--accent-red); }}
        .stat-card.green .number {{ color: var(--accent-green); }}
        
        /* 内容区块 */
        .section {{
            background: var(--bg-secondary);
            border: 1px solid var(--border-color);
            border-radius: 10px;
            margin-bottom: 20px;
            overflow: hidden;
        }}
        
        .section-header {{
            background: var(--bg-tertiary);
            padding: 16px 24px;
            border-bottom: 1px solid var(--border-color);
            display: flex;
            align-items: center;
            gap: 10px;
            cursor: pointer;
            user-select: none;
        }}
        
        .section-header:hover {{
            background: #d0d7de;
        }}
        
        .section-header .icon {{
            font-size: 20px;
        }}
        
        .section-header h2 {{
            font-size: 18px;
            font-weight: 600;
            flex: 1;
        }}
        
        .section-header .badge {{
            background: var(--bg-primary);
            color: var(--text-secondary);
            padding: 2px 10px;
            border-radius: 12px;
            font-size: 12px;
            border: 1px solid var(--border-color);
        }}
        
        .section-header .badge.alert {{
            background: rgba(207, 34, 46, 0.10);
            color: var(--accent-red);
            border-color: rgba(207, 34, 46, 0.25);
        }}
        
        .section-header .badge.warning {{
            background: rgba(188, 76, 0, 0.10);
            color: var(--accent-orange);
            border-color: rgba(188, 76, 0, 0.25);
        }}
        
        .section-content {{
            padding: 24px;
            max-height: 600px;
            overflow-y: auto;
        }}
        
        .section-content.collapsed {{
            display: none;
        }}
        
        /* Markdown 样式 */
        .section-content h1 {{
            font-size: 22px;
            margin-bottom: 16px;
            color: var(--text-primary);
        }}
        
        .section-content h2 {{
            font-size: 18px;
            margin: 20px 0 12px;
            color: var(--accent-blue);
            border-bottom: 1px solid var(--border-color);
            padding-bottom: 8px;
        }}
        
        .section-content h3 {{
            font-size: 16px;
            margin: 16px 0 10px;
            color: var(--text-primary);
        }}
        
        .section-content p {{
            margin-bottom: 12px;
            color: var(--text-secondary);
        }}
        
        .section-content strong {{
            color: var(--text-primary);
        }}
        
        .section-content blockquote {{
            border-left: 3px solid var(--accent-blue);
            padding-left: 16px;
            margin: 12px 0;
            color: var(--text-muted);
            font-style: italic;
        }}
        
        .section-content ul {{
            margin: 12px 0 12px 20px;
            color: var(--text-secondary);
        }}
        
        .section-content li {{
            margin-bottom: 6px;
        }}
        
        .section-content table {{
            width: 100%;
            border-collapse: collapse;
            margin: 16px 0;
            font-size: 14px;
        }}
        
        .section-content th,
        .section-content td {{
            padding: 10px 12px;
            text-align: left;
            border: 1px solid var(--border-color);
        }}
        
        .section-content th {{
            background: var(--bg-tertiary);
            font-weight: 600;
            color: var(--text-primary);
        }}
        
        .section-content td {{
            color: var(--text-secondary);
        }}
        
        .section-content tr:hover td {{
            background: rgba(88, 166, 255, 0.05);
        }}
        
        .section-content code {{
            background: var(--bg-tertiary);
            padding: 2px 6px;
            border-radius: 4px;
            font-family: 'SF Mono', Monaco, monospace;
            font-size: 13px;
            color: var(--accent-purple);
        }}
        
        .section-content pre {{
            background: var(--bg-primary);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 16px;
            overflow-x: auto;
            margin: 12px 0;
        }}
        
        .section-content pre code {{
            background: none;
            padding: 0;
            color: var(--text-secondary);
        }}
        
        .section-content hr {{
            border: none;
            border-top: 1px solid var(--border-color);
            margin: 20px 0;
        }}
        
        /* 优先级标签 */
        .priority-high {{
            display: inline-block;
            background: rgba(207, 34, 46, 0.10);
            color: var(--accent-red);
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 12px;
            font-weight: 600;
        }}
        
        .priority-medium {{
            display: inline-block;
            background: rgba(188, 76, 0, 0.10);
            color: var(--accent-orange);
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 12px;
            font-weight: 600;
        }}
        
        .priority-low {{
            display: inline-block;
            background: rgba(9, 105, 218, 0.10);
            color: var(--accent-blue);
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 12px;
            font-weight: 600;
        }}
        
        /* 滚动条 */
        ::-webkit-scrollbar {{
            width: 8px;
            height: 8px;
        }}
        
        ::-webkit-scrollbar-track {{
            background: var(--bg-primary);
        }}
        
        ::-webkit-scrollbar-thumb {{
            background: var(--border-color);
            border-radius: 4px;
        }}
        
        ::-webkit-scrollbar-thumb:hover {{
            background: var(--text-muted);
        }}
        
        /* 响应式 */
        @media (max-width: 768px) {{
            .container {{
                padding: 12px;
            }}
            
            .header {{
                padding: 20px;
            }}
            
            .header h1 {{
                font-size: 22px;
            }}
            
            .stats-grid {{
                grid-template-columns: repeat(2, 1fr);
            }}
            
            .section-content {{
                padding: 16px;
            }}
        }}
        
        /* 展开/收起箭头 */
        .toggle-arrow {{
            transition: transform 0.3s;
            font-size: 14px;
            color: var(--text-muted);
        }}
        
        .toggle-arrow.collapsed {{
            transform: rotate(-90deg);
        }}
    </style>
</head>
<body>
    <div class="container">
        <!-- 头部 -->
        <div class="header">
            <h1>{company_name} ({stock_code})</h1>
            <div class="subtitle">金融跟踪与预警系统 · 合并跟踪报告</div>
            <div class="meta">
                <div class="meta-item">
                    <span class="icon">📅</span>
                    <span>报告日期: {report_date}</span>
                </div>
                <div class="meta-item">
                    <span class="icon">🔄</span>
                    <span>生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</span>
                </div>
                <div class="meta-item">
                    <span class="icon">🤖</span>
                    <span>来源: finsight_tracking 系统自动生成</span>
                </div>
            </div>
        </div>
        
        <!-- 统计卡片 -->
        <div class="stats-grid">
            <div class="stat-card blue">
                <div class="number">{total_items}</div>
                <div class="label">跟踪事项</div>
            </div>
            <div class="stat-card red">
                <div class="number">{high_priority_count}</div>
                <div class="label">高优先级</div>
            </div>
            <div class="stat-card yellow">
                <div class="number">{len(metrics_files)}</div>
                <div class="label">指标面板</div>
            </div>
            <div class="stat-card {'red' if alert_count > 0 else 'green'}">
                <div class="number">{alert_count}</div>
                <div class="label">活跃预警</div>
            </div>
            <div class="stat-card purple">
                <div class="number">{len(sentiment_files)}</div>
                <div class="label">舆情日报</div>
            </div>
        </div>
        
        <!-- 跟踪事项 -->
        <div class="section">
            <div class="section-header" onclick="toggleSection(this)">
                <span class="icon">📋</span>
                <h2>跟踪事项清单</h2>
                <span class="badge{' alert' if high_priority_count > 0 else ''}">{total_items} 项</span>
                <span class="toggle-arrow">▼</span>
            </div>
            <div class="section-content">
                {tracking_items_html}
            </div>
        </div>
        
        <!-- 指标追踪 -->
        <div class="section">
            <div class="section-header" onclick="toggleSection(this)">
                <span class="icon">📊</span>
                <h2>指标追踪面板</h2>
                <span class="badge">{metrics_files[0] if metrics_files else '暂无'}</span>
                <span class="toggle-arrow">▼</span>
            </div>
            <div class="section-content">
                {metrics_html}
            </div>
        </div>
        
        <!-- 舆情监控 -->
        <div class="section">
            <div class="section-header" onclick="toggleSection(this)">
                <span class="icon">📰</span>
                <h2>舆情监控</h2>
                <span class="badge">{sentiment_files[0] if sentiment_files else '暂无'}</span>
                <span class="toggle-arrow">▼</span>
            </div>
            <div class="section-content">
                {sentiment_html}
            </div>
        </div>
        
        <!-- 预警状态 -->
        <div class="section">
            <div class="section-header" onclick="toggleSection(this)">
                <span class="icon">🚨</span>
                <h2>预警状态</h2>
                <span class="badge{' alert' if alert_count > 0 else ''}">{alert_count} 条活跃</span>
                <span class="toggle-arrow">▼</span>
            </div>
            <div class="section-content">
                {alerts_html}
            </div>
        </div>
        
        <!-- 更新记录 -->
        <div class="section">
            <div class="section-header" onclick="toggleSection(this)">
                <span class="icon">📝</span>
                <h2>更新记录</h2>
                <span class="badge">{update_files[0] if update_files else '暂无'}</span>
                <span class="toggle-arrow">▼</span>
            </div>
            <div class="section-content">
                {update_html}
            </div>
        </div>
        
        <!-- 页脚 -->
        <div style="text-align: center; padding: 20px; color: var(--text-muted); font-size: 12px;">
            <p>finsight_tracking 金融跟踪与预警系统 · 自动生成</p>
            <p>本报告仅供参考，不构成投资建议</p>
        </div>
    </div>
    
    <script>
        function toggleSection(header) {{
            const content = header.nextElementSibling;
            const arrow = header.querySelector('.toggle-arrow');
            content.classList.toggle('collapsed');
            arrow.classList.toggle('collapsed');
        }}
    </script>
</body>
</html>'''
    
    return html


def run_html_reporter(
    stock_code: str,
    company_name: str,
    wiki_base: str = "/home/maoyd/wiki",
    report_date: str = None,
) -> Optional[str]:
    """
    主入口：生成合并HTML报告
    
    输出: wiki/tracking/<stock>-<company>/<stock_code>-<company_short_name>-跟踪报告-<date>.html
    """
    if report_date is None:
        report_date = datetime.now().strftime("%Y-%m-%d")
    
    company_dir = str(company_dir_path(wiki_base, stock_code, company_name))
    tracking_dir = os.path.join(company_dir, "tracking")
    os.makedirs(tracking_dir, exist_ok=True)
    
    # 生成HTML内容
    html_content = generate_html_report(stock_code, company_name, wiki_base, report_date)
    
    # 保存文件
    filename = generated_report_filename(stock_code, company_name, "跟踪报告", report_date, ".html")
    output_path = os.path.join(tracking_dir, filename)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html_content)
    write_report_manifest(stock_code, company_name, output_path)
    
    print(f"✅ 合并HTML报告已生成: {output_path}")
    return output_path


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="合并HTML报告生成器")
    parser.add_argument("--stock", required=True, help="股票代码")
    parser.add_argument("--company", required=True, help="公司简称")
    parser.add_argument("--date", help="报告日期 (YYYY-MM-DD)")
    parser.add_argument("--wiki-base", default="/home/maoyd/wiki", help="wiki 根目录")
    args = parser.parse_args()
    
    run_html_reporter(args.stock, args.company, args.wiki_base, args.date)
