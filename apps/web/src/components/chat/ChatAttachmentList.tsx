import { FileText, X } from 'lucide-react'
import { normalizeChatAssetUrl } from '../../lib/chatAssets'
import type { AgentAttachment } from '../../lib/useAgentChat'

interface ChatAttachmentListProps {
  attachments?: AgentAttachment[]
  composer?: boolean
  onRemove?: (id: string) => void
}

function attachmentHref(item: AgentAttachment) {
  const fallbackName = item.path.match(/(?:^|[/\\])chat_uploads[/\\]([^/\\]+)$/)?.[1]
  const rawUrl = item.url || (fallbackName ? `/api/chat/attachments/${encodeURIComponent(fallbackName)}` : '')
  return normalizeChatAssetUrl(rawUrl)
}

function renderAttachment(item: AgentAttachment, composer: boolean) {
  const href = attachmentHref(item)
  if (item.kind === 'image') {
    const image = <img src={href} alt={item.filename} className="chat-attachment-thumb" />
    return href ? (
      <a
        href={href}
        target="_blank"
        rel="noreferrer"
        className="chat-attachment-image-link"
        aria-label={`查看图片 ${item.filename}`}
      >
        {image}
      </a>
    ) : image
  }

  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className={`chat-attachment-file ${composer ? 'chat-attachment-file-preview' : ''}`}
    >
      <FileText className="h-4 w-4" />
      <span className="chat-attachment-file-name">{item.filename}</span>
    </a>
  )
}

export default function ChatAttachmentList({ attachments = [], composer = false, onRemove }: ChatAttachmentListProps) {
  if (!attachments.length) return null

  return (
    <div className={`chat-attachment-grid ${composer ? 'chat-attachment-grid-composer' : ''}`}>
      {attachments.map((item) => (
        composer ? (
          <div key={item.id} className="chat-attachment-preview">
            {renderAttachment(item, composer)}
            {onRemove ? (
              <button
                type="button"
                className="chat-attachment-remove"
                onClick={() => onRemove(item.id)}
                aria-label={`移除 ${item.filename || '附件'}`}
              >
                <X className="h-3 w-3" />
              </button>
            ) : null}
          </div>
        ) : (
          <div key={item.id} className="chat-attachment-item">
            {renderAttachment(item, composer)}
          </div>
        )
      ))}
    </div>
  )
}
