# note_links 补齐审计

## 结论

上游 `/home/maoyd/pdf2md_web/results` 已补齐 schema 8 增强索引后，wiki 已重新拉取并补充正式入库主体的附注对应关系。

- 正式入库公司数：167
- `note_links=0` 公司数：0
- `note_links` 总数：3658
- 语义抽取失败数：0

因此，之前部分公司 `semantic/note_links.json` 为空的问题已经解决。

## 本轮同步边界

本轮只更新已经进入正式 wiki 的 167 家公司。上游新增公司暂不进入正式 wiki，等待后续定期同步规则处理。

暂缓纳入的新公司：

- `000877-天山股份`
- `002466-天齐锂业`
- `600419-天润乳业`

## 审计口径

智能体判断附注对应关系时，应以单家公司目录下的文件为准：

```text
companies/<company_id>/semantic/note_links.json
```

每条关系应继续回溯：

- 报表项目、报表行号、报表 PDF 页码
- 附注编号、附注标题、附注行号、附注 PDF 页码
- `amount_check` 状态
- `evidence_ids`
- `open_pdf_page_url` 或 `open_source_page_url`

`amount_check.status = unverified` 不代表附注关系无效，只代表金额尚未通过强校验；报告写作时应如实标注校验状态。
