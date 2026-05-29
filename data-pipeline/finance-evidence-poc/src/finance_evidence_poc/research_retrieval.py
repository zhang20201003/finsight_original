from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sqlite3


@dataclass
class RetrievalHit:
    record_type: str
    doc_id: str
    page_no: str
    heading_path: str
    body: str


def search_research_first(sqlite_path: Path, query: str, limit: int = 10) -> list[RetrievalHit]:
    con = sqlite3.connect(str(sqlite_path))
    rows = con.execute(
        """
        select
          record_type,
          doc_id,
          page_no,
          heading_path,
          body
        from search_records
        where search_records match ?
        order by
          case record_type
            when 'research_fact' then 1
            when 'table_chunk' then 2
            when 'content_chunk' then 3
            else 4
          end,
          length(body)
        limit ?
        """,
        (query, limit),
    ).fetchall()
    con.close()
    return [RetrievalHit(*row) for row in rows]
