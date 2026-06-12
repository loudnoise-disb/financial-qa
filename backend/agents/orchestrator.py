"""
Orchestrator — 三阶段流水线编排器

驱动多智能体协作的核心调度模块：
  阶段一：问题解析（Parser）
  阶段二：文档初读（Reader）
  阶段三：推理回答（Answerer）

每个阶段 yield SSE 事件，由 message_service 转发到前端。
"""

import json
import logging
import threading

from agents.llm import get_llm
from tools.parse_question import parse_question
from tools.retrieve_documents import (
    retrieve_documents,
    load_domain_index,
    count_tokens_in_docs,
)
from tools.deep_read import deep_read
from tools.query_reader import query_reader_with_llm
from agents.token_counter import count_tokens
from config import config

logger = logging.getLogger(__name__)

# ── 回答智能体提示词 ──────────────────────────────────────────

ANSWER_SYSTEM_PROMPT = """你是一个专业的金融文档问答助手。基于提供的文档分析结果回答用户的问题。

要求：
1. 回答必须基于提供的文档证据，不能编造信息
2. 对于多选题，请逐选项验证并给出结论
3. 在回答中引用具体的文档来源（文档ID、页码）
4. 使用 Markdown 格式组织回答
5. 使用中文回答

对话历史：
{history}

当前用户问题：{question}"""

ANSWER_WITH_OPTIONS_PROMPT = """你是一个专业的金融文档问答助手。请基于初读智能体的分析报告，对以下多选题进行逐选项验证。

分析报告：
{reading_report}

对话历史：
{history}

当前用户问题：{question}

选项：
{options}

请逐选项分析，最后给出正确答案（如 ACD）和每个选项的判断理由。
使用 Markdown 格式，先给出分析过程，最后明确标注"答案：XXX"。"""

ANSWER_WITH_FINDINGS_PROMPT = """你是一个专业的金融文档问答助手。基于以下文档分析发现回答用户的问题。

分析发现：
{findings}

对话历史：
{history}

当前用户问题：{question}

请基于上述发现进行推理，给出准确、有证据支撑的回答。
使用 Markdown 格式，引用具体的文档来源。"""


# ── 状态定义 ──────────────────────────────────────────────────

class OrchestratorState:
    """编排过程中的状态"""
    def __init__(self):
        self.domain: str = ''
        self.doc_ids: list[str] = []
        self.parsed_question: dict = {}
        self.retrieved_docs: list[dict] = []
        self.reading_report: dict = {}
        self.cancel_event: threading.Event = threading.Event()


# ── 编排器 ────────────────────────────────────────────────────

def run_orchestrator(
    question: str,
    history: list[dict] = None,
    domain: str = None,
    doc_ids: list[str] = None,
    options: dict = None,
    deep_thinking: bool = False,
    cancel_event: threading.Event = None,
):
    """
    运行三阶段编排流程。

    这是 message_service.py 调用的核心入口。

    Args:
        question: 用户问题
        history: 对话历史
        domain: 领域名称（可选）
        doc_ids: 文档 ID 列表（可选）
        options: 选项字典（可选，用于多选题）
        deep_thinking: 是否启用深度思考模式
        cancel_event: 取消事件

    Yields:
        (event_type, event_data) 元组
    """
    history = history or []
    if cancel_event is None:
        cancel_event = threading.Event()

    state = OrchestratorState()
    state.cancel_event = cancel_event

    # ════════════════════════════════════════════════════════
    # 阶段一：问题解析
    # ════════════════════════════════════════════════════════

    if deep_thinking:
        yield ('thinking', {'chunk': '## 阶段一：问题解析\n\n'})

    # 解析问题
    parsed = parse_question(question, options)
    state.parsed_question = parsed

    query_focus = parsed.get('query_focus', [])
    retrieval_keywords = parsed.get('retrieval_keywords', [])
    question_type = parsed.get('question_type', 'open_ended')

    if deep_thinking:
        yield ('thinking', {'chunk': f'问题类型: {question_type}\n'})
        yield ('thinking', {'chunk': f'关注维度: {", ".join(query_focus)}\n'})
        yield ('thinking', {'chunk': f'检索关键词: {", ".join(retrieval_keywords[:10])}\n\n'})

    # 检查取消
    if cancel_event.is_set():
        return

    # ════════════════════════════════════════════════════════
    # 阶段二：文档检索与初读
    # ════════════════════════════════════════════════════════

    if deep_thinking:
        yield ('thinking', {'chunk': '## 阶段二：文档检索与初读\n\n'})

    # 确定 domain 和 doc_ids
    if not domain:
        domain = _infer_domain(question, retrieval_keywords)
    state.domain = domain

    if not doc_ids:
        # 如果没有指定 doc_ids，尝试从域索引中查找
        doc_ids = _find_relevant_docs(domain, retrieval_keywords)
    state.doc_ids = doc_ids

    if not doc_ids:
        yield ('thinking', {'chunk': '⚠ 未找到相关文档，将尝试基于通用知识回答\n\n'})
        # 降级为直接回答
        for event in _direct_answer(question, history, [], options, deep_thinking, cancel_event):
            yield event
        return

    if deep_thinking:
        yield ('thinking', {'chunk': f'领域: {domain}\n'})
        yield ('thinking', {'chunk': f'目标文档: {", ".join(doc_ids)}\n'})

    # 检索文档
    retrieve_result = retrieve_documents(
        domain=domain,
        doc_ids=doc_ids,
        filter_keywords=retrieval_keywords if retrieval_keywords else None,
    )

    loaded_docs = retrieve_result.get('loaded_docs', [])
    load_status = retrieve_result.get('load_status', {})

    # 报告加载状态
    for doc_id, status in load_status.items():
        if status == 'ok':
            doc_chunks = next(
                (d for d in loaded_docs if d['doc_id'] == doc_id), None
            )
            chunk_count = len(doc_chunks['chunks']) if doc_chunks else 0
            if deep_thinking:
                yield ('thinking', {'chunk': f'  ✓ {doc_id}: 加载 {chunk_count} 个块\n'})
        elif status == 'not_found':
            if deep_thinking:
                yield ('thinking', {'chunk': f'  ✗ {doc_id}: 未找到\n'})

    if not loaded_docs:
        yield ('thinking', {'chunk': '⚠ 所有目标文档加载失败\n\n'})
        for event in _direct_answer(question, history, [], options, deep_thinking, cancel_event):
            yield event
        return

    # Token 计数
    estimated_tokens = count_tokens_in_docs(loaded_docs)
    if deep_thinking:
        yield ('thinking', {'chunk': f'估算 Token 数: ~{estimated_tokens}\n\n'})

    if cancel_event.is_set():
        return

    # 深度阅读：对每个文档执行 deep_read
    all_findings = []  # list of (doc_id, finding)
    all_cross_refs = []

    for doc_info in loaded_docs:
        doc_id = doc_info['doc_id']
        chunks = doc_info['chunks']

        if deep_thinking:
            yield ('thinking', {'chunk': f'正在深度阅读: {doc_id} ({len(chunks)} 块)...\n'})

        # 构建其他文档的上下文（用于交叉比对）
        other_context = None
        if len(loaded_docs) > 1:
            other_docs = [d for d in loaded_docs if d['doc_id'] != doc_id]
            other_context = _summarize_other_docs(other_docs)

        findings_result = deep_read(
            doc_chunks=chunks,
            doc_id=doc_id,
            focus_aspects=query_focus if query_focus else ['基本信息'],
            other_doc_context=other_context,
        )

        findings = findings_result.get('findings', [])
        cross_refs = findings_result.get('cross_references', [])

        # 记录每个 finding 的 doc_id
        for f in findings:
            all_findings.append((doc_id, f))
        all_cross_refs.extend(cross_refs)

        if deep_thinking:
            yield ('thinking', {'chunk': f'  发现 {len(findings)} 条结构化信息\n'})
            for f in findings[:3]:
                yield ('thinking', {'chunk': f'  - [{f.get("aspect", "")}] {f.get("evidence", "")[:80]}...\n'})

    # 汇总为 ReadingReport
    reading_report = _build_reading_report(all_findings, all_cross_refs, doc_ids)
    state.reading_report = reading_report

    if deep_thinking:
        yield ('thinking', {'chunk': f'\n初读完成: 共 {len(all_findings)} 条发现\n\n'})

    yield ('thinking_done', {})

    if cancel_event.is_set():
        return

    # ════════════════════════════════════════════════════════
    # 阶段三：推理回答
    # ════════════════════════════════════════════════════════

    if deep_thinking:
        yield ('thinking', {'chunk': '## 阶段三：推理回答\n\n'})

    # 构建回答 prompt
    history_text = _format_history(history)

    if options:
        # 有选项：使用多选题模板
        options_text = '\n'.join(f"{k}. {v}" for k, v in sorted(options.items()))
        report_text = json.dumps(reading_report, ensure_ascii=False, indent=2)[:5000]

        prompt = [
            {'role': 'system', 'content': '你是一个专业的金融文档问答助手。'},
            {'role': 'user', 'content': ANSWER_WITH_OPTIONS_PROMPT.format(
                reading_report=report_text,
                history=history_text,
                question=question,
                options=options_text,
            )}
        ]
    else:
        # 无选项：使用 findings 模板
        findings_text = _format_findings(all_findings)  # list of (doc_id, finding)
        prompt = [
            {'role': 'system', 'content': '你是一个专业的金融文档问答助手。'},
            {'role': 'user', 'content': ANSWER_WITH_FINDINGS_PROMPT.format(
                findings=findings_text,
                history=history_text,
                question=question,
            )}
        ]

    # 流式生成回答
    from agents.token_tracker import get_tracked_llm
    llm = get_tracked_llm(temperature=config.ANSWERER_TEMPERATURE, streaming=True)
    for chunk in llm.stream(prompt):
        if cancel_event.is_set():
            return
        if chunk.content:
            yield ('content', {'chunk': chunk.content})

    # 收集引用来源
    sources = _collect_sources(loaded_docs)
    if sources:
        yield ('sources', {'sources': sources})


def _direct_answer(
    question: str,
    history: list[dict],
    retrieved_docs: list[dict],
    options: dict,
    deep_thinking: bool,
    cancel_event: threading.Event,
):
    """降级路径：直接基于 LLM 知识回答"""
    history_text = _format_history(history)

    prompt = [
        {'role': 'system', 'content': '你是一个专业的金融文档问答助手。'},
        {'role': 'user', 'content': ANSWER_SYSTEM_PROMPT.format(
            history=history_text,
            question=question,
        )}
    ]

    from agents.token_tracker import get_tracked_llm
    llm = get_tracked_llm(temperature=config.ANSWERER_TEMPERATURE, streaming=True)
    for chunk in llm.stream(prompt):
        if cancel_event.is_set():
            return
        if chunk.content:
            yield ('content', {'chunk': chunk.content})


# ── 辅助函数 ──────────────────────────────────────────────────

def _infer_domain(question: str, keywords: list[str]) -> str:
    """根据问题和关键词推断领域"""
    domain_signals = {
        'financial_contracts': ['募集说明书', '债券', '发行人', '发行规模', '票面利率', '受托管理'],
        'financial_reports': ['年度报告', '营业收入', '净利润', '总资产', '年报', '财务指标'],
        'insurance': ['保险', '保费', '赔付', '保额', '保单', '费率'],
        'regulatory': ['监管', '规定', '法规', '合规', '反洗钱', '管理办法'],
        'research': ['研究', '行业分析', '市场预测', '券商', '行业报告'],
    }

    all_text = question + ' ' + ' '.join(keywords)
    scores = {}

    for domain, signals in domain_signals.items():
        score = sum(1 for s in signals if s in all_text)
        if score > 0:
            scores[domain] = score

    if scores:
        return max(scores.items(), key=lambda x: x[1])[0]

    # 默认
    return 'financial_contracts'


def _find_relevant_docs(domain: str, keywords: list[str]) -> list[str]:
    """从域索引中查找相关文档"""
    index = load_domain_index(domain)
    if not index:
        return []

    docs = index.get('docs', [])
    scored = []

    for doc_info in docs:
        score = 0
        entities = doc_info.get('key_entities', [])
        title = doc_info.get('title', '')

        for kw in keywords:
            if kw in title:
                score += 2
            for entity in entities:
                if kw in entity or entity in kw:
                    score += 1

        scored.append((score, doc_info['doc_id']))

    scored.sort(key=lambda x: x[0], reverse=True)

    # 返回得分最高的文档（至少 1 个，最多 5 个）
    result = [doc_id for _, doc_id in scored[:5] if _ > 0]
    if not result and scored:
        result = [scored[0][1]]

    return result


def _summarize_other_docs(other_docs: list[dict]) -> str:
    """简要概括其他文档的内容"""
    parts = []
    for doc_info in other_docs:
        doc_id = doc_info['doc_id']
        metadata = doc_info.get('metadata', {})
        title = metadata.get('title', doc_id)
        chunk_count = len(doc_info.get('chunks', []))
        parts.append(f"- {doc_id}: {title} ({chunk_count} 个内容块)")

    return '\n'.join(parts)


def _build_reading_report(
    findings_with_doc: list[tuple],
    cross_refs: list[str],
    doc_ids: list[str],
) -> dict:
    """
    构建 ReadingReport。

    Args:
        findings_with_doc: [(doc_id, finding_dict), ...] 元组列表
        cross_refs: 交叉引用列表
        doc_ids: 所有文档 ID
    """
    # 按 aspect 聚合 findings，保留 doc_id 映射
    by_aspect = {}
    for doc_id, f in findings_with_doc:
        aspect = f.get('aspect', '其他')
        if aspect not in by_aspect:
            by_aspect[aspect] = {}

        # 同一个 aspect 下，同一个 doc_id 只保留第一个 finding
        if doc_id not in by_aspect[aspect]:
            by_aspect[aspect][doc_id] = {
                'value': f.get('evidence', '')[:200],
                'evidence': f.get('evidence', ''),
                'confidence': f.get('confidence', 'medium'),
                'source_chunk': f.get('source_chunk', 0),
            }

    report_findings = []
    for aspect, by_doc in by_aspect.items():
        report_findings.append({
            'aspect': aspect,
            'by_doc': by_doc,
        })

    return {
        'report_type': 'ReadingReport',
        'doc_ids': doc_ids,
        'findings': report_findings,
        'cross_references': cross_refs,
    }


def _format_history(history: list[dict]) -> str:
    """格式化对话历史"""
    if not history:
        return '无历史对话'

    parts = []
    for msg in history[-10:]:
        role = '用户' if msg['role'] == 'user' else '助手'
        parts.append(f"{role}：{msg['content'][:500]}")
    return '\n'.join(parts)


def _format_findings(findings_with_doc: list[tuple]) -> str:
    """格式化 findings 为可读文本"""
    parts = []
    for doc_id, f in findings_with_doc:
        aspect = f.get('aspect', '其他')
        evidence = f.get('evidence', '')
        confidence = f.get('confidence', '')
        source = f.get('source_chunk', '')
        parts.append(f"- [{doc_id}][{aspect}] {evidence} (置信度: {confidence}, 来源块: {source})")

    return '\n'.join(parts) if parts else '无分析发现'


def _collect_sources(loaded_docs: list[dict]) -> list[dict]:
    """收集引用来源"""
    sources = []
    for doc_info in loaded_docs:
        metadata = doc_info.get('metadata', {})
        sources.append({
            'doc': metadata.get('title', doc_info['doc_id']),
            'doc_id': doc_info['doc_id'],
            'doc_type': metadata.get('doc_type', ''),
        })
    return sources
