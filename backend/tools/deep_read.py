"""
Tool 3: deep_read — 深度阅读

初读智能体的核心工具，对指定文档块做深度阅读，
按关注维度（focus_aspects）输出结构化发现。
"""

import json
import re
import logging

from agents.llm import get_llm
from config import config

logger = logging.getLogger(__name__)

DEEP_READ_SYSTEM_PROMPT = """你是一个专业的金融文档分析助手。你的任务是对文档内容进行深度阅读，
并按照指定的关注维度提取结构化发现。

请严格按以下 JSON 格式输出：
{
    "findings": [
        {
            "aspect": "关注维度名称",
            "evidence": "原文中的具体证据",
            "source_chunk": 块索引号,
            "confidence": "high | medium | low"
        }
    ],
    "cross_references": ["跨文档的交叉比对发现"]
}

要求：
1. 每条 finding 必须引用原文中的具体证据（evidence），不能概括
2. confidence 判断标准：
   - high: 原文有明确的数据/描述直接支持
   - medium: 原文有相关信息但需要推理
   - low: 原文信息不足，仅为推测
3. 如果某个维度在文档中找不到信息，仍需输出一条 finding，evidence 为"未找到相关信息"，confidence 为 "low"
4. cross_references 用于多文档场景，列出跨文档的比较发现
5. 只返回 JSON，不要其他文字"""


def deep_read(
    doc_chunks: list[dict],
    doc_id: str,
    focus_aspects: list[str],
    other_doc_context: str = None,
) -> dict:
    """
    对文档块进行深度阅读，生成面向问题的结构化发现。

    Args:
        doc_chunks: 文档内容块列表（来自 retrieve_documents）
        doc_id: 文档 ID
        focus_aspects: 关注的维度列表（如 ["发行主体", "发行规模"]）
        other_doc_context: 其他文档的上下文（用于 cross_references）

    Returns:
        {
            "doc_id": str,
            "findings": list[dict],
            "cross_references": list[str],
        }
    """
    # 组装文档内容
    doc_text = _assemble_chunks(doc_chunks)

    # 构建提示
    aspects_text = '、'.join(focus_aspects)
    user_content = f"文档 ID: {doc_id}\n关注维度: {aspects_text}\n\n文档内容:\n{doc_text}"

    if other_doc_context:
        user_content += f"\n\n其他文档上下文（用于交叉比对）:\n{other_doc_context}"

    try:
        from agents.token_tracker import get_tracked_llm
        llm = get_tracked_llm(
            temperature=config.READER_TEMPERATURE,
            streaming=False,
            max_tokens=4000,
        )
        prompt = [
            {'role': 'system', 'content': DEEP_READ_SYSTEM_PROMPT},
            {'role': 'user', 'content': user_content},
        ]
        response = llm.invoke(prompt)
        result = _parse_response(response.content)

        if result:
            return {
                'doc_id': doc_id,
                'findings': result.get('findings', []),
                'cross_references': result.get('cross_references', []),
            }

    except Exception as e:
        logger.error(f"deep_read LLM 调用失败: {e}")

    # 降级：基于规则提取
    return _rule_based_read(doc_chunks, doc_id, focus_aspects)


def deep_read_stream(
    doc_chunks: list[dict],
    doc_id: str,
    focus_aspects: list[str],
    other_doc_context: str = None,
):
    """
    流式版本的 deep_read。

    Yields:
        (event_type, data) 元组：
        - ('reading_progress', {'chunk': '正在阅读...'})
        - ('finding', {'aspect': '...', 'evidence': '...'})
        - ('reading_done', {'findings': [...], 'cross_references': [...]})
    """
    yield ('reading_progress', {'chunk': f'正在深度阅读文档 {doc_id}...'})

    result = deep_read(doc_chunks, doc_id, focus_aspects, other_doc_context)

    for finding in result.get('findings', []):
        yield ('finding', finding)

    yield ('reading_done', {
        'findings': result['findings'],
        'cross_references': result['cross_references'],
    })


# ── 内部函数 ──────────────────────────────────────────────────

def _assemble_chunks(chunks: list[dict]) -> str:
    """将文档块组装为可读文本"""
    parts = []
    for chunk in chunks:
        idx = chunk.get('chunk_index', '?')
        section = chunk.get('section', '')
        content = chunk.get('content', '')
        key_summary = chunk.get('key_summary', '')

        header = f"[块{idx}]"
        if section:
            header += f" {section}"

        part = f"{header}\n{content}"
        if key_summary and key_summary != content[:len(key_summary)]:
            part += f"\n[摘要: {key_summary}]"

        parts.append(part)

    return '\n\n'.join(parts)


def _parse_response(content: str) -> dict | None:
    """解析 LLM 返回的 JSON"""
    # 直接解析
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        pass

    # 从 markdown 代码块提取
    match = re.search(r'```(?:json)?\s*([\s\S]*?)```', content)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass

    # 找到 JSON 边界
    start = content.find('{')
    end = content.rfind('}')
    if start >= 0 and end > start:
        try:
            return json.loads(content[start:end+1])
        except json.JSONDecodeError:
            pass

    return None


def _rule_based_read(
    chunks: list[dict],
    doc_id: str,
    focus_aspects: list[str],
) -> dict:
    """基于规则的降级阅读（当 LLM 不可用时）"""
    findings = []

    for aspect in focus_aspects:
        best_evidence = None
        best_chunk_idx = 0
        best_score = 0

        for chunk in chunks:
            content = chunk.get('content', '')
            key_summary = chunk.get('key_summary', '')
            text = f"{key_summary} {content}"

            # 简单的关键词匹配
            score = 0
            for char_ngram in _aspect_to_keywords(aspect):
                if char_ngram in text:
                    score += 1

            if score > best_score:
                best_score = score
                best_evidence = key_summary or content[:200]
                best_chunk_idx = chunk.get('chunk_index', 0)

        findings.append({
            'aspect': aspect,
            'evidence': best_evidence or '未找到相关信息',
            'source_chunk': best_chunk_idx,
            'confidence': 'medium' if best_score > 0 else 'low',
        })

    return {
        'doc_id': doc_id,
        'findings': findings,
        'cross_references': [],
    }


def _aspect_to_keywords(aspect: str) -> list[str]:
    """将关注维度转换为检索关键词"""
    mapping = {
        '发行主体': ['发行人', '公司名称', '主体'],
        '发行规模': ['发行规模', '金额', '亿元', '总额'],
        '信用评级': ['评级', '信用', 'AAA', 'AA'],
        '中介机构': ['承销', '管理人', '审计', '律师'],
        '利率': ['利率', '票面', '年利'],
        '期限': ['期限', '存续', '到期'],
        '营业收入': ['营业收入', '收入', '营收'],
        '净利润': ['净利润', '利润'],
        '总资产': ['总资产', '资产总额'],
        '负债率': ['负债率', '资产负债率'],
    }
    return mapping.get(aspect, [aspect])
