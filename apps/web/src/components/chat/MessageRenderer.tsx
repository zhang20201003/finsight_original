import { useState, type ReactNode } from 'react'
import { Check, Copy } from 'lucide-react'
import { isSafeChatAssetHref, normalizeChatAssetUrl } from '../../lib/chatAssets'
import { copyText } from '../../lib/clipboard'

interface MessageRendererProps {
  content: string
  streaming?: boolean
  variant?: 'assistant' | 'user'
}

type TextBlock =
  | { type: 'markdown'; lines: string[] }
  | { type: 'code'; language: string; code: string }

function splitFencedCode(content: string): TextBlock[] {
  const lines = content.replace(/\r\n?/g, '\n').split('\n')
  const blocks: TextBlock[] = []
  let markdownLines: string[] = []
  let codeLines: string[] = []
  let language = ''
  let inCode = false

  const flushMarkdown = () => {
    if (markdownLines.length) {
      blocks.push({ type: 'markdown', lines: markdownLines })
      markdownLines = []
    }
  }

  for (const line of lines) {
    const fence = line.match(/^```([\w+-]*)\s*$/)

    if (fence) {
      if (inCode) {
        blocks.push({ type: 'code', language, code: codeLines.join('\n') })
        codeLines = []
        language = ''
        inCode = false
      } else {
        flushMarkdown()
        language = fence[1] || 'text'
        inCode = true
      }
      continue
    }

    if (inCode) {
      codeLines.push(line)
    } else {
      markdownLines.push(line)
    }
  }

  if (inCode) {
    markdownLines.push(`\`\`\`${language}`)
    markdownLines.push(...codeLines)
  }
  flushMarkdown()

  return blocks
}

function splitTableRow(line: string) {
  const trimmed = line.trim().replace(/^\|/, '').replace(/\|$/, '')
  const cells: string[] = []
  let current = ''

  for (let i = 0; i < trimmed.length; i += 1) {
    const char = trimmed[i]
    const previous = trimmed[i - 1]

    if (char === '|' && previous !== '\\') {
      cells.push(current.trim().replace(/\\\|/g, '|'))
      current = ''
    } else {
      current += char
    }
  }

  cells.push(current.trim().replace(/\\\|/g, '|'))
  return cells
}

function isTableSeparator(line: string) {
  const cells = splitTableRow(line)
  return cells.length > 1 && cells.every((cell) => /^:?-{3,}:?$/.test(cell.replace(/\s/g, '')))
}

function isLikelyTableStart(lines: string[], index: number) {
  return Boolean(lines[index]?.includes('|') && lines[index + 1]?.includes('|') && isTableSeparator(lines[index + 1]))
}

function tableAlignment(value: string): 'left' | 'center' | 'right' {
  const cell = value.replace(/\s/g, '')
  if (cell.startsWith(':') && cell.endsWith(':')) return 'center'
  if (cell.endsWith(':')) return 'right'
  return 'left'
}

function isNumericCell(value: string) {
  const normalized = value
    .trim()
    .replace(/^\((.+)\)$/, '-$1')
    .replace(/[,\s]/g, '')
    .replace(/[亿元万千%％倍次]/g, '')

  return normalized === '--' || normalized === '-' || /^[-+]?\d+(\.\d+)?$/.test(normalized)
}

function isSafeLinkHref(href: string) {
  return isSafeChatAssetHref(href)
}

function normalizeLinkHref(href: string) {
  return normalizeChatAssetUrl(href)
}

const LATEX_SYMBOLS: Record<string, string> = {
  div: '÷',
  times: '×',
  cdot: '·',
  pm: '±',
  percent: '%',
  pi: 'π',
  le: '≤',
  leq: '≤',
  ge: '≥',
  geq: '≥',
  neq: '≠',
  ne: '≠',
  approx: '≈',
  infty: '∞',
  to: '→',
  rightarrow: '→',
  longrightarrow: '→',
  leftarrow: '←',
  longleftarrow: '←',
  leftrightarrow: '↔',
  longleftrightarrow: '↔',
  uparrow: '↑',
  downarrow: '↓',
  Rightarrow: '⇒',
  Leftarrow: '⇐',
  Leftrightarrow: '⇔',
  implies: '⇒',
}

function isLikelyInlineMathExpression(value: string) {
  const trimmed = value.trim()
  if (!trimmed || trimmed.length > 160 || /[\u4e00-\u9fff]/.test(trimmed)) return false
  if (/\s/.test(trimmed) && !/[\\^_{}+\-*/=<>%()[\]!.,]/.test(trimmed)) return false
  return /^[0-9A-Za-z\\{}_^+\-*/=<>()[\].,%!| ]+$/.test(trimmed)
}

function normalizeInlineMathExpression(value: string) {
  return value
    .trim()
    .replace(/\\sqrt\[([^\]]+)\]\{([^{}]+)\}/g, '√[$1]($2)')
    .replace(/\\sqrt\{([^{}]+)\}/g, '√($1)')
    .replace(/(\d+)\^\{(st|nd|rd|th)\}/gi, '$1$2')
    .replace(/\^\{([^{}]+)\}/g, '^$1')
    .replace(/_\{([^{}]+)\}/g, '_$1')
    .replace(/\\([A-Za-z]+|[%$#&{}])/g, (match, command: string) => LATEX_SYMBOLS[command] ?? (command === '%' ? '%' : match.replace(/^\\/, '')))
    .replace(/\s+/g, ' ')
}

function renderInline(text: string, keyPrefix: string): ReactNode[] {
  const nodes: ReactNode[] = []
  let remaining = text
  let index = 0

  const patterns = [
    { type: 'code', regex: /`([^`]+)`/ },
    { type: 'image', regex: /!\[([^\]]*)\]\((https?:\/\/[^)\s]+|\/[^)\s]*|#[^)\s]*)\)/ },
    { type: 'link', regex: /\[([^\]]+)\]\((https?:\/\/[^)\s]+|\/[^)\s]*|#[^)\s]*)\)/ },
    { type: 'math', regex: /\$(?!\$)([^$\n]{1,160})\$(?!\$)/ },
    { type: 'bold', regex: /\*\*([^*]+)\*\*/ },
    { type: 'italic', regex: /(^|[^*])\*([^*\n]+)\*/ },
    { type: 'url', regex: /https?:\/\/[^\s)]+/ },
    { type: 'api-url', regex: /\/api\/[^\s)，）]+/ },
  ]

  while (remaining) {
    let earliest: { type: string; match: RegExpExecArray } | null = null

    for (const pattern of patterns) {
      const match = pattern.regex.exec(remaining)
      if (!match) continue
      if (!earliest || match.index < earliest.match.index) {
        earliest = { type: pattern.type, match }
      }
    }

    if (!earliest) {
      nodes.push(remaining)
      break
    }

    const { type, match } = earliest
    if (match.index > 0) nodes.push(remaining.slice(0, match.index))

    const key = `${keyPrefix}-${index}`
    if (type === 'code') {
      nodes.push(<code key={key} className="chat-inline-code">{match[1]}</code>)
    } else if (type === 'image') {
      const href = match[2]
      const alt = match[1] || '图片附件'
      nodes.push(isSafeLinkHref(href) ? (
        <a key={key} href={normalizeLinkHref(href)} target="_blank" rel="noreferrer" className="chat-image-link">
          <img src={normalizeLinkHref(href)} alt={alt} className="chat-inline-image" loading="lazy" decoding="async" />
        </a>
      ) : match[0])
    } else if (type === 'link') {
      const href = match[2]
      nodes.push(isSafeLinkHref(href) ? (
        <a key={key} href={normalizeLinkHref(href)} target="_blank" rel="noreferrer" className="chat-link">
          {match[1]}
        </a>
      ) : match[0])
    } else if (type === 'math') {
      nodes.push(isLikelyInlineMathExpression(match[1]) ? normalizeInlineMathExpression(match[1]) : match[0])
    } else if (type === 'bold') {
      nodes.push(<strong key={key}>{match[1]}</strong>)
    } else if (type === 'italic') {
      nodes.push(
        <span key={key}>
          {match[1]}
          <em>{match[2]}</em>
        </span>,
      )
    } else if (type === 'url') {
      nodes.push(
        <a key={key} href={normalizeLinkHref(match[0])} target="_blank" rel="noreferrer" className="chat-link">
          {match[0]}
        </a>,
      )
    } else if (type === 'api-url') {
      nodes.push(
        <a key={key} href={normalizeLinkHref(match[0])} target="_blank" rel="noreferrer" className="chat-link">
          {match[0]}
        </a>,
      )
    }

    remaining = remaining.slice(match.index + match[0].length)
    index += 1
  }

  return nodes
}

function renderTextWithBreaks(text: string, keyPrefix: string) {
  return text.split('\n').map((line, index, arr) => (
    <span key={`${keyPrefix}-${index}`}>
      {renderInline(line, `${keyPrefix}-${index}`)}
      {index < arr.length - 1 && <br />}
    </span>
  ))
}

function isMarkdownCodeLanguage(language: string) {
  return /^(?:md|markdown|gfm)$/i.test(language.trim())
}

function hasMarkdownTable(content: string) {
  const lines = content.replace(/\r\n?/g, '\n').split('\n')
  return lines.some((_, index) => isLikelyTableStart(lines, index))
}

function hasHtmlTable(content: string) {
  return /<table(?:\s|>)/i.test(content) && /<\/table>/i.test(content)
}

function normalizeHtmlText(value: string) {
  return value.replace(/\u00a0/g, ' ').replace(/\s+/g, ' ').trim()
}

function elementText(element: Element) {
  return normalizeHtmlText(element.textContent || '')
}

function htmlTableStateClasses(element: Element, text = elementText(element)) {
  const rawClass = element.getAttribute('class') || ''
  const signature = `${rawClass} ${text}`
  const classes: string[] = []

  if (/\b(?:up|positive|increase|gain|rise|red)\b/i.test(signature) || /(?:▲|增长|增加|改善|转正)/.test(signature)) {
    classes.push('is-positive')
  }
  if (/\b(?:down|negative|decrease|loss|green)\b/i.test(signature) || /(?:▼|下降|减少|转负|亏损)/.test(signature)) {
    classes.push('is-negative')
  }
  if (/\b(?:highlight|emphasis|key)\b/i.test(rawClass)) {
    classes.push('is-highlight')
  }
  if (/\b(?:total|subtotal|summary)\b/i.test(rawClass) || /(?:合计|小计|净额|整体画像)/.test(text)) {
    classes.push('is-total')
  }

  return classes
}

function htmlTextAlignment(element: Element): 'left' | 'center' | 'right' | null {
  const align = (element.getAttribute('align') || '').toLowerCase()
  if (align === 'left' || align === 'center' || align === 'right') return align

  const style = element.getAttribute('style') || ''
  const match = style.match(/text-align\s*:\s*(left|center|right)/i)
  return match ? (match[1].toLowerCase() as 'left' | 'center' | 'right') : null
}

function spanAttribute(element: Element, name: 'colspan' | 'rowspan') {
  const parsed = Number(element.getAttribute(name))
  return Number.isFinite(parsed) && parsed > 1 ? Math.min(parsed, 20) : undefined
}

function inferNumericColumns(rows: string[][], columnCount: number) {
  return new Set(
    Array.from({ length: columnCount }, (_, columnIndex) => columnIndex).filter((columnIndex) => {
      const values = rows.map((row) => row[columnIndex] ?? '').filter((value) => value.trim())
      if (!values.length) return false
      const numericCount = values.filter(isNumericCell).length
      return numericCount >= Math.max(1, Math.ceil(values.length * 0.6))
    }),
  )
}

function inferHtmlNumericColumns(rows: HTMLTableRowElement[]) {
  const columnCount = Math.max(0, ...rows.map((row) => row.cells.length))
  const textRows = rows.map((row) => Array.from(row.cells).map((cell) => elementText(cell)))
  return inferNumericColumns(textRows, columnCount)
}

function renderHtmlTableCell(cell: HTMLTableCellElement, keyPrefix: string, forceHeader = false, numericColumn = false) {
  const text = elementText(cell)
  const isHeader = forceHeader || cell.tagName.toLowerCase() === 'th'
  const alignment = htmlTextAlignment(cell)
  const numeric = isNumericCell(text)
  const classNames = [
    numeric ? 'is-number' : '',
    alignment ? `align-${alignment}` : numericColumn ? 'align-right' : '',
    ...htmlTableStateClasses(cell, text),
  ].filter(Boolean).join(' ')
  const children = text ? renderInline(text, keyPrefix) : '\u00a0'
  const colSpan = spanAttribute(cell, 'colspan')
  const rowSpan = spanAttribute(cell, 'rowspan')

  if (isHeader) {
    return (
      <th key={keyPrefix} scope="col" className={classNames || undefined} colSpan={colSpan} rowSpan={rowSpan}>
        {children}
      </th>
    )
  }

  return (
    <td key={keyPrefix} className={classNames || undefined} colSpan={colSpan} rowSpan={rowSpan}>
      {children}
    </td>
  )
}

function renderHtmlTableRows(rows: HTMLTableRowElement[], keyPrefix: string, forceHeader = false, numericColumns = new Set<number>()) {
  return rows.map((row, rowIndex) => {
    const cells = Array.from(row.cells)
    const text = normalizeHtmlText(cells.map((cell) => cell.textContent || '').join(' '))
    const rowClassName = htmlTableStateClasses(row, text).join(' ') || undefined

    return (
      <tr key={`${keyPrefix}-row-${rowIndex}`} className={rowClassName}>
        {cells.map((cell, cellIndex) => renderHtmlTableCell(cell, `${keyPrefix}-${rowIndex}-${cellIndex}`, forceHeader, numericColumns.has(cellIndex)))}
      </tr>
    )
  })
}

function renderHtmlTableElement(table: HTMLTableElement, keyPrefix: string) {
  const rows = Array.from(table.rows)
  if (!rows.length) return null

  const explicitHeadRows = table.tHead ? Array.from(table.tHead.rows) : []
  const explicitFootRows = table.tFoot ? Array.from(table.tFoot.rows) : []
  const hasExplicitHead = explicitHeadRows.length > 0
  const inferredHeadRows = hasExplicitHead || !rows[0]
    ? []
    : Array.from(rows[0].cells).some((cell) => cell.tagName.toLowerCase() === 'th')
      ? [rows[0]]
      : []
  const headRows = hasExplicitHead ? explicitHeadRows : inferredHeadRows
  const headSet = new Set(headRows)
  const footSet = new Set(explicitFootRows)
  const bodyRows = rows.filter((row) => !headSet.has(row) && !footSet.has(row))
  const numericColumns = inferHtmlNumericColumns(bodyRows)
  const caption = table.caption ? elementText(table.caption) : ''

  return (
    <div key={keyPrefix} className="chat-table-wrap chat-html-table-wrap" role="region" aria-label="消息表格" tabIndex={0}>
      <table className="chat-md-table chat-html-table">
        {caption && <caption>{renderInline(caption, `${keyPrefix}-caption`)}</caption>}
        {headRows.length > 0 && (
          <thead>{renderHtmlTableRows(headRows, `${keyPrefix}-head`, true, numericColumns)}</thead>
        )}
        <tbody>{renderHtmlTableRows(bodyRows, `${keyPrefix}-body`, false, numericColumns)}</tbody>
        {explicitFootRows.length > 0 && (
          <tfoot>{renderHtmlTableRows(explicitFootRows, `${keyPrefix}-foot`, false, numericColumns)}</tfoot>
        )}
      </table>
    </div>
  )
}

function renderSafeHtmlNode(node: ChildNode, keyPrefix: string): ReactNode | ReactNode[] | null {
  if (node.nodeType === Node.TEXT_NODE) {
    const text = normalizeHtmlText(node.textContent || '')
    return text ? <p key={keyPrefix} className="chat-paragraph">{renderInline(text, keyPrefix)}</p> : null
  }

  if (node.nodeType !== Node.ELEMENT_NODE) return null

  const element = node as Element
  const tagName = element.tagName.toLowerCase()

  if (tagName === 'style' || tagName === 'script' || tagName === 'iframe' || tagName === 'svg') return null
  if (tagName === 'table') return renderHtmlTableElement(element as HTMLTableElement, keyPrefix)

  if (element.querySelector('table')) {
    return Array.from(element.childNodes)
      .map((child, index) => renderSafeHtmlNode(child, `${keyPrefix}-${index}`))
      .flat()
      .filter(Boolean)
  }

  const text = elementText(element)
  if (!text) return null

  if (/^h[1-6]$/.test(tagName) || /\b(?:fs-section|section|heading|title)\b/i.test(element.getAttribute('class') || '')) {
    return (
      <h4 key={keyPrefix} className="chat-heading chat-heading-2">
        {renderInline(text, keyPrefix)}
      </h4>
    )
  }

  return (
    <p key={keyPrefix} className="chat-paragraph">
      {renderInline(text, keyPrefix)}
    </p>
  )
}

function renderSafeHtmlFragment(content: string, keyPrefix: string) {
  if (!hasHtmlTable(content) || typeof DOMParser === 'undefined' || typeof Node === 'undefined') return null

  const document = new DOMParser().parseFromString(content, 'text/html')
  const nodes = Array.from(document.body.childNodes)
    .map((node, index) => renderSafeHtmlNode(node, `${keyPrefix}-${index}`))
    .flat()
    .filter(Boolean)

  return nodes.length ? nodes : null
}

function isCitationHeading(trimmed: string) {
  return /^(?:#{1,4}\s+)?引用来源[:：]?$/.test(trimmed)
}

function headingTone(text: string) {
  if (/(?:核心|关键|主要)?(?:结论|观点|摘要|小结|综合判断|整体画像)/.test(text)) return 'summary'
  if (/(?:风险|警示|注意|红线|异常|存疑)/.test(text)) return 'warning'
  return null
}

type CitationAction = {
  label: string
  href: string
  kind: 'pdf' | 'source' | 'table' | 'other'
}

function citationActionKind(label: string, href: string): CitationAction['kind'] {
  if (/\/api\/source\/[^/]+\/table\//.test(href) || /(?:表格|可读表格)/.test(label)) return 'table'
  if (/\/api\/source\/[^/]+\/page\//.test(href) || /(?:页来源|定位页|来源)/.test(label)) return 'source'
  if (/\/api\/pdf_page\//.test(href) || /PDF/.test(label)) return 'pdf'
  return 'other'
}

function parseCitationActions(item: string) {
  const actions: CitationAction[] = []
  const text = item.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+|\/[^)\s]*|#[^)\s]*)\)/g, (match, label, href) => {
    if (
      /\/api\/(?:pdf_page|source)\//.test(href) ||
      /(?:打开PDF|PDF页|页来源|定位页|查看表格|可读表格|查看页来源)/.test(label)
    ) {
      actions.push({ label, href, kind: citationActionKind(label, href) })
      return ''
    }
    return match
  })
    .replace(/[，,、\s]+$/g, '')
    .replace(/[，,、]\s*[，,、]+/g, '，')
    .trim()

  return { text, actions }
}

function CitationBlock({ lines, blockKey }: { lines: string[]; blockKey: string }) {
  const items = lines.map((line) => line.trim()).filter(Boolean)

  return (
    <section key={blockKey} className="chat-citation-block" aria-label="引用来源">
      <div className="chat-citation-title">引用来源</div>
      <div className="chat-citation-list">
        {items.length ? items.map((item, index) => (
          <div
            key={`${blockKey}-${index}`}
            className={`chat-citation-item ${/^\[\d+\]/.test(item) ? 'chat-citation-numbered' : ''}`}
          >
            {(() => {
              const parsed = parseCitationActions(item)
              return (
                <>
                  <div className="chat-citation-text">
                    {renderInline(parsed.text || item, `${blockKey}-${index}`)}
                  </div>
                  {parsed.actions.length > 0 && (
                    <div className="chat-citation-actions" aria-label="来源操作">
                      {parsed.actions.map((action, actionIndex) => (
                        isSafeLinkHref(action.href) ? (
                          <a
                            key={`${blockKey}-${index}-${actionIndex}`}
                            href={normalizeLinkHref(action.href)}
                            target="_blank"
                            rel="noreferrer"
                            className={`chat-citation-action chat-citation-action-${action.kind}`}
                          >
                            {action.label}
                          </a>
                        ) : null
                      ))}
                    </div>
                  )}
                </>
              )
            })()}
          </div>
        )) : (
          <div className="chat-citation-item">未提供引用来源。</div>
        )}
      </div>
    </section>
  )
}

function matchCjkHeading(trimmed: string) {
  return (
    trimmed.match(/^([一二三四五六七八九十百]+)[、.．]\s*(.+)$/) ||
    trimmed.match(/^[(（]([一二三四五六七八九十百]+)[)）]\s*(.+)$/)
  )
}

function isMarkdownBoundary(lines: string[], index: number) {
  const trimmed = lines[index]?.trim() || ''
  return (
    !trimmed ||
    isLikelyTableStart(lines, index) ||
    /^(#{1,4})\s+/.test(trimmed) ||
    /^[-*_]{3,}$/.test(trimmed) ||
    /^>\s?/.test(trimmed) ||
    /^◆\s+/.test(trimmed) ||
    /^[▸›]\s+/.test(trimmed) ||
    /^[-*+]\s+/.test(trimmed) ||
    /^\d+\.\s+/.test(trimmed) ||
    Boolean(matchCjkHeading(trimmed))
  )
}

function normalizeParagraph(lines: string[]) {
  const compactLines = lines.map((line) => line.trim()).filter(Boolean)
  if (compactLines.length <= 1) return compactLines.join('\n')

  const shouldKeepBreaks = compactLines.some((line) => (
    /[：:]$/.test(line) ||
    /^[-*+]?\s*(?:\d+[.)、]|[A-Za-z][.)])\s+/.test(line) ||
    /\s{2,}/.test(line)
  ))

  return shouldKeepBreaks ? compactLines.join('\n') : compactLines.join(' ')
}

function MarkdownBlocks({ lines, streaming }: { lines: string[]; streaming?: boolean }) {
  const elements: ReactNode[] = []
  let i = 0

  while (i < lines.length) {
    const line = lines[i]
    const trimmed = line.trim()

    if (!trimmed) {
      i += 1
      continue
    }

    if (hasHtmlTable(lines.slice(i).join('\n')) && !streaming) {
      const htmlLines: string[] = []
      while (i < lines.length) {
        htmlLines.push(lines[i])
        const joined = htmlLines.join('\n')
        i += 1
        if (/<\/table>/i.test(joined)) break
      }

      const htmlElements = renderSafeHtmlFragment(htmlLines.join('\n'), `html-${i}`)
      if (htmlElements) {
        elements.push(...htmlElements)
        continue
      }
    }

    if (isCitationHeading(trimmed)) {
      const citationLines: string[] = []
      i += 1
      while (i < lines.length) {
        const nextTrimmed = lines[i].trim()
        if (/^(#{1,4})\s+/.test(nextTrimmed) && !isCitationHeading(nextTrimmed)) break
        citationLines.push(lines[i])
        i += 1
      }
      elements.push(<CitationBlock key={`citation-${i}`} blockKey={`citation-${i}`} lines={citationLines} />)
      continue
    }

    if (isLikelyTableStart(lines, i) && !streaming) {
      const header = splitTableRow(lines[i])
      const alignments = splitTableRow(lines[i + 1]).map(tableAlignment)
      const rows: string[][] = []
      i += 2

      while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
        rows.push(splitTableRow(lines[i]))
        i += 1
      }

      const numericColumns = inferNumericColumns(rows, header.length)

      elements.push(
        <div key={`table-${i}`} className="chat-table-wrap" role="region" aria-label="消息表格" tabIndex={0}>
          <table className="chat-md-table">
            <thead>
              <tr>
                {header.map((cell, cellIndex) => {
                  const columnNumeric = numericColumns.has(cellIndex)
                  return (
                  <th key={cellIndex} scope="col" className={`align-${columnNumeric ? 'right' : alignments[cellIndex] || 'left'}`}>
                    {renderInline(cell, `th-${i}-${cellIndex}`)}
                  </th>
                )})}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, rowIndex) => (
                <tr key={rowIndex}>
                  {header.map((_, cellIndex) => {
                    const cell = row[cellIndex] ?? ''
                    const numeric = isNumericCell(cell)
                    return (
                      <td
                        key={cellIndex}
                        className={`${numeric ? 'is-number' : ''} align-${numeric ? 'right' : alignments[cellIndex] || 'left'}`.trim()}
                      >
                        {renderInline(cell, `td-${i}-${rowIndex}-${cellIndex}`)}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      )
      continue
    }

    const heading = trimmed.match(/^(#{1,4})\s+(.+)$/)
    if (heading) {
      const level = heading[1].length
      const tone = headingTone(heading[2])
      const className = `chat-heading chat-heading-${level}${tone ? ` chat-heading-${tone}` : ''}`
      const children = renderInline(heading[2], `heading-${i}`)
      if (level === 1) {
        elements.push(<h3 key={`heading-${i}`} className={className}>{children}</h3>)
      } else if (level === 2) {
        elements.push(<h4 key={`heading-${i}`} className={className}>{children}</h4>)
      } else if (level === 3) {
        elements.push(<h5 key={`heading-${i}`} className={className}>{children}</h5>)
      } else {
        elements.push(<h6 key={`heading-${i}`} className={className}>{children}</h6>)
      }
      i += 1
      continue
    }

    if (/^[-*_]{3,}$/.test(trimmed)) {
      elements.push(<hr key={`hr-${i}`} className="chat-divider" />)
      i += 1
      continue
    }

    if (/^>\s?/.test(trimmed)) {
      const quote: string[] = []
      while (i < lines.length && /^>\s?/.test(lines[i].trim())) {
        quote.push(lines[i].trim().replace(/^>\s?/, ''))
        i += 1
      }
      elements.push(
        <blockquote key={`quote-${i}`} className="chat-quote">
          {renderTextWithBreaks(quote.join('\n'), `quote-${i}`)}
        </blockquote>,
      )
      continue
    }

    const cjkHeading = matchCjkHeading(trimmed)
    if (cjkHeading) {
      elements.push(
        <h4 key={`cjk-heading-${i}`} className="chat-heading chat-heading-2">
          {renderInline(cjkHeading[2], `cjk-heading-${i}`)}
        </h4>,
      )
      i += 1
      continue
    }

    const symbolHeading = trimmed.match(/^◆\s*(.+)$/)
    if (symbolHeading) {
      const tone = headingTone(symbolHeading[1])
      elements.push(
        <h4 key={`symbol-heading-${i}`} className={`chat-heading chat-heading-2 chat-symbol-heading${tone ? ` chat-heading-${tone}` : ''}`}>
          {renderInline(symbolHeading[1], `symbol-heading-${i}`)}
        </h4>,
      )
      i += 1
      continue
    }

    const unordered = trimmed.match(/^[-*+]\s+(.+)$/)
    const ordered = trimmed.match(/^(\d+)\.\s+(.+)$/)
    const symbolItem = trimmed.match(/^[▸›]\s+(.+)$/)
    if (unordered || ordered || symbolItem) {
      const isOrdered = Boolean(ordered)
      const isSymbolList = Boolean(symbolItem)
      const items: Array<{ text: string; value?: number }> = []
      const itemRegex = isOrdered ? /^(\d+)\.\s+(.+)$/ : isSymbolList ? /^[▸›]\s+(.+)$/ : /^[-*+]\s+(.+)$/

      while (i < lines.length) {
        const item = lines[i].trim().match(itemRegex)
        if (!item) break
        items.push({
          value: isOrdered ? Number(item[1]) : undefined,
          text: isOrdered ? item[2] : item[1],
        })
        i += 1

        while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !isMarkdownBoundary(lines, i)) {
          const last = items[items.length - 1]
          last.text = `${last.text}\n${lines[i].trim()}`
          i += 1
        }
      }

      const ListTag = isOrdered ? 'ol' : 'ul'
      const start = isOrdered ? items[0]?.value : undefined
      elements.push(
        <ListTag
          key={`list-${i}`}
          className={`chat-list ${isOrdered ? 'chat-list-ordered' : isSymbolList ? 'chat-list-symbol' : 'chat-list-unordered'}`}
          start={start}
        >
          {items.map((item, itemIndex) => (
            <li key={itemIndex} value={isOrdered ? item.value : undefined}>
              {renderTextWithBreaks(item.text, `list-${i}-${itemIndex}`)}
            </li>
          ))}
        </ListTag>,
      )
      continue
    }

    const paragraph: string[] = [line]
    i += 1
    while (
      i < lines.length &&
      lines[i].trim() &&
      !isLikelyTableStart(lines, i) &&
      !/^(#{1,4})\s+/.test(lines[i].trim()) &&
      !/^[-*_]{3,}$/.test(lines[i].trim()) &&
      !/^>\s?/.test(lines[i].trim()) &&
      !/^◆\s+/.test(lines[i].trim()) &&
      !/^[▸›]\s+/.test(lines[i].trim()) &&
      !/^[-*+]\s+/.test(lines[i].trim()) &&
      !/^\d+\.\s+/.test(lines[i].trim()) &&
      !matchCjkHeading(lines[i].trim())
    ) {
      paragraph.push(lines[i])
      i += 1
    }

    elements.push(
      <p key={`p-${i}`} className="chat-paragraph">
        {renderTextWithBreaks(normalizeParagraph(paragraph), `p-${i}`)}
      </p>,
    )
  }

  return <>{elements}</>
}

export default function MessageRenderer({ content, streaming = false, variant = 'assistant' }: MessageRendererProps) {
  const [copiedCode, setCopiedCode] = useState<string | null>(null)
  const blocks = splitFencedCode(content)

  const copyCode = async (code: string, key: string) => {
    if (await copyText(code)) {
      setCopiedCode(key)
      window.setTimeout(() => setCopiedCode(null), 1400)
    } else {
      setCopiedCode(null)
    }
  }

  return (
    <div className={`chat-rendered chat-rendered-${variant}`}>
      {blocks.map((block, index) => {
        if (block.type === 'code') {
          const codeLanguage = block.language.trim()
          if (!streaming && hasMarkdownTable(block.code) && (isMarkdownCodeLanguage(codeLanguage) || codeLanguage === 'text')) {
            return (
              <MarkdownBlocks
                key={index}
                lines={block.code.replace(/\r\n?/g, '\n').split('\n')}
                streaming={false}
              />
            )
          }

          if (!streaming && hasHtmlTable(block.code) && (/^(?:html?|xml|text)$/i.test(codeLanguage) || !codeLanguage)) {
            const htmlElements = renderSafeHtmlFragment(block.code, `html-code-${index}`)
            if (htmlElements) {
              return <div key={index} className="chat-html-fragment">{htmlElements}</div>
            }
          }

          const copied = copiedCode === String(index)
          return (
            <div key={index} className="chat-code-block">
              <div className="chat-code-toolbar">
                <span>{block.language}</span>
                <button type="button" onClick={() => copyCode(block.code, String(index))} aria-label="复制代码">
                  {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                  {copied ? '已复制' : '复制'}
                </button>
              </div>
              <pre>
                <code>{block.code}</code>
              </pre>
            </div>
          )
        }

        return <MarkdownBlocks key={index} lines={block.lines} streaming={streaming} />
      })}
    </div>
  )
}
