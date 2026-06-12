"""
Tool 2: retrieve_documents — 加载文档

从 store/parsed/{domain}/ 目录加载指定 doc_ids 的文档，
支持按关键词过滤，实现渐进式检索。
"""

import json
import logging
from pathlib import Path

from config import config

logger = logging.getLogger(__name__)


def retrieve_documents(
    domain: str,
    doc_ids: list[str],
    filter_keywords: list[str] = None,
    max_chunks_per_doc: int = None,
) -> dict:
    """
    从 store/parsed/{domain}/ 加载指定文档。

    Args:
        domain: 领域名称（文件夹名）
        doc_ids: 文档 ID 列表（对应 JSON 文件名，不含扩展名）
        filter_keywords: 可选 — 仅返回 key_summary 或 entities 命中关键词的块
        max_chunks_per_doc: 每个文档最多返回的块数

    Returns:
        {
            "loaded_docs": [
                {
                    "doc_id": str,
                    "metadata": dict,
                    "chunks": list[dict],
                }
            ],
            "load_status": {doc_id: "ok" | "not_found" | "error"}
        }
    """
    if max_chunks_per_doc is None:
        max_chunks_per_doc = config.MAX_RETRIEVE_CHUNKS

    domain_dir = config.PARSED_DIR / domain
    loaded_docs = []
    load_status = {}

    for doc_id in doc_ids:
        json_path = domain_dir / f'{doc_id}.json'

        if not json_path.exists():
            load_status[doc_id] = 'not_found'
            logger.warning(f"文档不存在: {json_path}")
            continue

        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                doc_data = json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            load_status[doc_id] = 'error'
            logger.error(f"文档加载失败: {doc_id}: {e}")
            continue

        chunks = doc_data.get('chunks', [])

        # 关键词过滤
        if filter_keywords:
            chunks = _filter_by_keywords(chunks, filter_keywords)

        # 截断
        chunks = chunks[:max_chunks_per_doc]

        loaded_docs.append({
            'doc_id': doc_id,
            'metadata': doc_data.get('metadata', {}),
            'chunks': chunks,
        })

        load_status[doc_id] = 'ok'
        logger.info(f"加载文档: {doc_id}, {len(chunks)} 个块")

    return {
        'loaded_docs': loaded_docs,
        'load_status': load_status,
    }


def retrieve_all_documents(domain: str) -> dict:
    """
    加载指定领域的所有文档。

    Returns:
        同 retrieve_documents 格式
    """
    domain_dir = config.PARSED_DIR / domain
    doc_ids = []

    for json_path in sorted(domain_dir.glob('*.json')):
        if json_path.name.endswith('_index.json'):
            continue
        doc_ids.append(json_path.stem)

    return retrieve_documents(domain, doc_ids)


def load_domain_index(domain: str) -> dict | None:
    """
    加载域级索引文件。

    Returns:
        域索引字典，或 None
    """
    index_path = config.get_domain_index_path(domain)
    if not index_path.exists():
        return None

    try:
        with open(index_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return None


def get_document_metadata(domain: str, doc_id: str) -> dict | None:
    """
    获取单个文档的元数据（不加载完整内容）。

    Returns:
        metadata 字典，或 None
    """
    json_path = config.get_parsed_path(domain, doc_id)
    if not json_path.exists():
        return None

    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            doc = json.load(f)
        return doc.get('metadata', {})
    except (json.JSONDecodeError, IOError):
        return None


def count_tokens_in_docs(loaded_docs: list[dict]) -> int:
    """
    估算加载文档的总 token 数。
    使用简单的字符数 / 2 估算（中文约 1.5 token/字，英文约 0.75 token/word）。
    """
    total_chars = 0
    for doc in loaded_docs:
        for chunk in doc.get('chunks', []):
            content = chunk.get('content', '')
            key_summary = chunk.get('key_summary', '')
            total_chars += len(content) + len(key_summary)

    # 粗略估算：中文 1.5 token/字
    return int(total_chars * 1.5)


# ── 内部辅助 ──────────────────────────────────────────────────

def _filter_by_keywords(chunks: list[dict], keywords: list[str]) -> list[dict]:
    """
    按关键词过滤文档块。

    匹配策略（按优先级）：
    1. entities 中包含关键词 → 高相关
    2. key_summary 中包含关键词 → 中相关
    3. content 中包含关键词 → 基础匹配
    """
    if not keywords:
        return chunks

    scored = []
    for chunk in chunks:
        score = 0.0
        entities = chunk.get('entities', [])
        key_summary = chunk.get('key_summary', '')
        content = chunk.get('content', '')

        for kw in keywords:
            kw_lower = kw.lower()

            # entities 匹配（权重 3）
            for entity in entities:
                if kw_lower in entity.lower():
                    score += 3.0
                    break

            # key_summary 匹配（权重 2）
            if kw_lower in key_summary.lower():
                score += 2.0

            # content 匹配（权重 1）
            if kw_lower in content.lower():
                score += 1.0

        if score > 0:
            scored.append((score, chunk))

    # 按分数降序
    scored.sort(key=lambda x: x[0], reverse=True)

    return [chunk for _, chunk in scored]
