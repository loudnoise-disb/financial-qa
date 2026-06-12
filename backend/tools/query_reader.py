"""
Tool 4: query_reader — 定向查询

回答智能体通过此工具向初读智能体发起定向查询请求。
支持三种查询类型：
  - aspect_lookup: 单维度查找
  - cross_compare: 跨文档对比
  - fact_verify: 验证某个具体论断
"""

import json
import re
import logging

from agents.llm import get_llm
from config import config

logger = logging.getLogger(__name__)

QUERY_READER_SYSTEM_PROMPT = """你是一个专业的金融文档分析助手。之前你已经阅读了相关文档并生成了结构化发现。
现在回答智能体需要你针对特定查询提供信息。

请严格按以下 JSON 格式输出：
{
    "results": [
        {
            "aspect": "查询维度",
            "findings_by_doc": {
                "doc_id1": {"value": "具体值", "evidence": "原文证据", "confidence": "high|medium|low"},
                "doc_id2": {"value": "具体值", "evidence": "原文证据", "confidence": "high|medium|low"}
            },
            "comparison": "跨文档比较结论"
        }
    ]
}

要求：
1. 基于提供的阅读报告（ReadingReport）回答，不要编造
2. 如果报告中没有相关信息，confidence 设为 "low"，value 设为 "信息不足"
3. comparison 字段在 cross_compare 类型时必须提供
4. 只返回 JSON，不要其他文字"""


def query_reader(
    reading_report: dict,
    query_type: str,
    target_aspects: list[str],
    target_docs: list[str] = None,
    verification_claim: str = None,
) -> dict:
    """
    回答智能体向初读智能体发送定向查询请求。

    Args:
        reading_report: 初读智能体的 ReadingReport
        query_type: "aspect_lookup" | "cross_compare" | "fact_verify"
        target_aspects: 查询的目标维度
        target_docs: 查询的目标文档列表
        verification_claim: 用于 fact_verify 模式，验证某条具体描述

    Returns:
        {
            "results": [
                {
                    "aspect": str,
                    "findings_by_doc": dict,
                    "comparison": str | None,
                }
            ]
        }
    """
    if query_type == 'aspect_lookup':
        return _aspect_lookup(reading_report, target_aspects, target_docs)
    elif query_type == 'cross_compare':
        return _cross_compare(reading_report, target_aspects, target_docs)
    elif query_type == 'fact_verify':
        return _fact_verify(reading_report, verification_claim, target_docs)
    else:
        logger.warning(f"未知查询类型: {query_type}")
        return {'results': []}


def query_reader_with_llm(
    reading_report: dict,
    query_type: str,
    target_aspects: list[str],
    target_docs: list[str] = None,
    verification_claim: str = None,
) -> dict:
    """
    使用 LLM 增强版本的 query_reader。
    当简单的查找不够用时，调用 LLM 做更深入的推理。
    """
    # 先做基础查找
    basic_result = query_reader(
        reading_report, query_type, target_aspects, target_docs, verification_claim
    )

    # 检查是否有 confidence 为 low 的结果，如果有则调用 LLM 补充
    needs_llm = False
    for result in basic_result.get('results', []):
        for doc_id, finding in result.get('findings_by_doc', {}).items():
            if finding.get('confidence') == 'low':
                needs_llm = True
                break

    if not needs_llm:
        return basic_result

    # 调用 LLM
    try:
        from agents.token_tracker import get_tracked_llm
        llm = get_tracked_llm(
            temperature=config.READER_TEMPERATURE,
            streaming=False,
            max_tokens=3000,
        )

        user_content = _build_query_prompt(
            reading_report, query_type, target_aspects, target_docs, verification_claim
        )

        prompt = [
            {'role': 'system', 'content': QUERY_READER_SYSTEM_PROMPT},
            {'role': 'user', 'content': user_content},
        ]
        response = llm.invoke(prompt)
        llm_result = _parse_response(response.content)

        if llm_result:
            return llm_result

    except Exception as e:
        logger.warning(f"query_reader LLM 调用失败: {e}")

    return basic_result


# ── 内部实现 ──────────────────────────────────────────────────

def _aspect_lookup(
    report: dict,
    target_aspects: list[str],
    target_docs: list[str] = None,
) -> dict:
    """单维度查找：在 ReadingReport 中查找指定维度的发现"""
    results = []
    findings = report.get('findings', [])

    for aspect in target_aspects:
        # 查找匹配的 finding
        matched_finding = None
        for f in findings:
            if f.get('aspect') == aspect:
                matched_finding = f
                break

        if matched_finding:
            by_doc = matched_finding.get('by_doc', {})

            # 如果指定了 target_docs，只返回这些文档的结果
            if target_docs:
                by_doc = {k: v for k, v in by_doc.items() if k in target_docs}

            results.append({
                'aspect': aspect,
                'findings_by_doc': by_doc,
                'comparison': None,
            })
        else:
            # 未找到
            results.append({
                'aspect': aspect,
                'findings_by_doc': {
                    doc_id: {'value': '信息不足', 'evidence': '阅读报告中未找到该维度', 'confidence': 'low'}
                    for doc_id in (target_docs or [])
                },
                'comparison': None,
            })

    return {'results': results}


def _cross_compare(
    report: dict,
    target_aspects: list[str],
    target_docs: list[str] = None,
) -> dict:
    """跨文档对比"""
    results = []
    findings = report.get('findings', [])

    for aspect in target_aspects:
        matched_finding = None
        for f in findings:
            if f.get('aspect') == aspect:
                matched_finding = f
                break

        if matched_finding:
            by_doc = matched_finding.get('by_doc', {})
            if target_docs:
                by_doc = {k: v for k, v in by_doc.items() if k in target_docs}

            # 生成比较结论
            comparison = _generate_comparison(aspect, by_doc)

            results.append({
                'aspect': aspect,
                'findings_by_doc': by_doc,
                'comparison': comparison,
            })
        else:
            results.append({
                'aspect': aspect,
                'findings_by_doc': {},
                'comparison': f'未找到关于"{aspect}"的跨文档比较信息',
            })

    return {'results': results}


def _fact_verify(
    report: dict,
    claim: str,
    target_docs: list[str] = None,
) -> dict:
    """验证某个具体论断"""
    if not claim:
        return {'results': []}

    # 在所有 findings 中搜索与 claim 相关的证据
    findings = report.get('findings', [])
    relevant_evidence = []

    for f in findings:
        by_doc = f.get('by_doc', {})
        for doc_id, info in by_doc.items():
            if target_docs and doc_id not in target_docs:
                continue
            evidence = info.get('evidence', '')
            value = info.get('value', '')
            # 简单的相关性检查
            if _text_similarity(claim, f"{evidence} {value}") > 0.3:
                relevant_evidence.append({
                    'aspect': f.get('aspect'),
                    'doc_id': doc_id,
                    'evidence': evidence,
                    'value': value,
                })

    results = [{
        'aspect': 'fact_verification',
        'findings_by_doc': {
            'claim': {'value': claim, 'evidence': '待验证论断', 'confidence': 'low'}
        },
        'comparison': f'找到 {len(relevant_evidence)} 条相关证据',
        'relevant_evidence': relevant_evidence,
    }]

    return {'results': results}


def _generate_comparison(aspect: str, by_doc: dict) -> str:
    """生成比较结论"""
    if len(by_doc) < 2:
        values = [v.get('value', '') for v in by_doc.values()]
        return f'{aspect}: {values[0] if values else "无数据"}'

    values = {}
    for doc_id, info in by_doc.items():
        values[doc_id] = info.get('value', '未知')

    # 检查是否一致
    unique_values = set(values.values())
    if len(unique_values) == 1:
        return f'各文档在"{aspect}"维度一致: {list(unique_values)[0]}'
    else:
        parts = [f'{doc_id}为{val}' for doc_id, val in values.items()]
        return f'各文档在"{aspect}"维度存在差异: {"，".join(parts)}'


def _text_similarity(text1: str, text2: str) -> float:
    """简单的文本相似度（基于共同字符比例）"""
    if not text1 or not text2:
        return 0.0

    chars1 = set(text1)
    chars2 = set(text2)
    intersection = chars1 & chars2

    return len(intersection) / max(len(chars1), len(chars2))


def _build_query_prompt(
    report: dict,
    query_type: str,
    target_aspects: list[str],
    target_docs: list[str],
    verification_claim: str,
) -> str:
    """构建 LLM 查询提示"""
    report_json = json.dumps(report, ensure_ascii=False, indent=2)[:3000]

    parts = [
        f"查询类型: {query_type}",
        f"目标维度: {', '.join(target_aspects)}",
    ]

    if target_docs:
        parts.append(f"目标文档: {', '.join(target_docs)}")
    if verification_claim:
        parts.append(f"待验证论断: {verification_claim}")

    parts.append(f"\n阅读报告:\n{report_json}")

    return '\n'.join(parts)


def _parse_response(content: str) -> dict | None:
    """解析 LLM 返回的 JSON"""
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        pass

    match = re.search(r'```(?:json)?\s*([\s\S]*?)```', content)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass

    start = content.find('{')
    end = content.rfind('}')
    if start >= 0 and end > start:
        try:
            return json.loads(content[start:end+1])
        except json.JSONDecodeError:
            pass

    return None
