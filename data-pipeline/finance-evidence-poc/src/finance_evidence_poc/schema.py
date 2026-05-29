from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


AnchorLevel = Literal["A", "B", "C", "D", "E"]
AnchorType = Literal["page_block", "table", "heading_span", "line_span", "document"]
SourceKind = Literal["structured_result", "legacy_md"]
ChunkType = Literal[
    "text",
    "list",
    "table",
    "toc",
    "cover",
    "audit_text",
    "company_info",
    "financial_summary",
    "financial_statement",
    "shareholder_info",
    "risk_text",
    "noise",
    "weak_text",
    "financial_table_candidate",
]


class DocumentRecord(BaseModel):
    doc_id: str
    source_kind: SourceKind
    source_root: str
    source_md_path: str
    result_dir: Optional[str] = None
    filename_hint: Optional[str] = None
    company_name: Optional[str] = None
    report_year: Optional[int] = None
    report_type: Optional[str] = None
    content_sha256: str
    markdown_chars: int
    markdown_lines: int
    page_count_md: Optional[int] = None
    page_count_blocks: Optional[int] = None
    has_page_tags: bool = False
    has_content_list: bool = False
    has_table_index: bool = False
    has_middle_json: bool = False
    evidence_quality: str = "basic"


class EvidenceBlockRecord(BaseModel):
    evidence_id: str
    doc_id: str
    anchor_level: AnchorLevel
    anchor_type: AnchorType
    block_type: str
    page_no: Optional[int] = None
    page_idx: Optional[int] = None
    line_start: Optional[int] = None
    line_end: Optional[int] = None
    heading_path: Optional[str] = None
    text_excerpt: Optional[str] = None
    text_sha256: str
    bbox_json: Optional[str] = None
    source_ref: str
    metadata_json: str = Field(default="{}")


class TableEvidenceRecord(BaseModel):
    table_evidence_id: str
    doc_id: str
    table_index: int
    anchor_level: AnchorLevel
    page_no: Optional[int] = None
    page_idx: Optional[int] = None
    line_start: Optional[int] = None
    line_end: Optional[int] = None
    heading_path: Optional[str] = None
    matched_financial_names_json: str = "[]"
    bbox_json: Optional[str] = None
    source_image_path: Optional[str] = None
    source_ref: str
    preview: Optional[str] = None
    preview_sha256: str
    metadata_json: str = Field(default="{}")


class ContentChunkRecord(BaseModel):
    chunk_id: str
    doc_id: str
    chunk_type: ChunkType
    semantic_role: str
    anchor_level: AnchorLevel
    page_no: Optional[int] = None
    page_idx: Optional[int] = None
    heading_path: Optional[str] = None
    line_start: Optional[int] = None
    line_end: Optional[int] = None
    source_evidence_ids_json: str
    text_content: str
    text_sha256: str
    quality_score: float = 0.0
    is_searchable: bool = True
    needs_review: bool = False
    metadata_json: str = Field(default="{}")


class TableChunkRecord(BaseModel):
    table_chunk_id: str
    doc_id: str
    table_index: int
    chunk_type: ChunkType = "table"
    semantic_role: str
    anchor_level: AnchorLevel
    page_no: Optional[int] = None
    page_idx: Optional[int] = None
    heading_path: Optional[str] = None
    line_start: Optional[int] = None
    line_end: Optional[int] = None
    source_table_evidence_id: str
    table_html: Optional[str] = None
    table_text: str
    table_sha256: str
    unit: Optional[str] = None
    matched_financial_names_json: str = "[]"
    quality_score: float = 0.0
    is_searchable: bool = True
    needs_review: bool = False
    metadata_json: str = Field(default="{}")


class FinancialFactRecord(BaseModel):
    fact_id: str
    doc_id: str
    company_name: Optional[str] = None
    company_name_canonical: Optional[str] = None
    report_year: Optional[int] = None
    report_type: Optional[str] = None
    page_no: Optional[int] = None
    table_chunk_id: str
    source_table_evidence_id: str
    heading_path: Optional[str] = None
    metric_name_raw: str
    metric_name_canonical: Optional[str] = None
    period_label: str
    period_label_canonical: Optional[str] = None
    value_raw: str
    value_kind: str
    unit: Optional[str] = None
    unit_canonical: Optional[str] = None
    currency: Optional[str] = None
    currency_canonical: Optional[str] = None
    value_numeric: Optional[float] = None
    value_normalized: Optional[float] = None
    row_index: int
    col_index: int
    confidence: float = 0.0
    needs_review: bool = False
    metadata_json: str = Field(default="{}")


class CompanyEntityRecord(BaseModel):
    company_id: str
    canonical_name: str
    display_name: str
    legal_name: Optional[str] = None
    alias_count: int = 0
    aliases_json: str = "[]"
    source_doc_count: int = 0
    source_docs_json: str = "[]"
    source_paths_json: str = "[]"
    evidence_refs_json: str = "[]"
    report_years_json: str = "[]"
    review_status: str = "needs_review"
    confidence: float = 0.0
    notes: Optional[str] = None


class CompanyAliasRecord(BaseModel):
    company_id: str
    alias: str
    alias_type: str
    source_doc_count: int = 0
    source_docs_json: str = "[]"
    evidence_refs_json: str = "[]"
    confidence: float = 0.0


class EvidenceCardRecord(BaseModel):
    card_id: str
    fact_id: str
    dataset_name: str
    company_id: Optional[str] = None
    company_name_canonical: str
    company_display_name: Optional[str] = None
    company_legal_name: Optional[str] = None
    metric_name_canonical: str
    period_label_canonical: str
    period_grain: str
    value_raw: str
    value_numeric: Optional[float] = None
    value_normalized: Optional[float] = None
    unit_canonical: Optional[str] = None
    currency_canonical: Optional[str] = None
    page_no: Optional[int] = None
    report_year: Optional[int] = None
    report_type: Optional[str] = None
    heading_path: Optional[str] = None
    doc_id: str
    source_md_path: Optional[str] = None
    table_chunk_id: Optional[str] = None
    source_table_evidence_id: Optional[str] = None
    table_preview: Optional[str] = None
    raw_markdown_excerpt: Optional[str] = None
    confidence: float = 0.0
    review_status: str = "reviewed"
