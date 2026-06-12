"""
LangGraph 主流程编排

使用 LangGraph 定义有向图，编排双智能体协作流程：
  检索 → Token 计数判断 → (初读智能体压缩 | 直接回答) → 回答智能体 → 输出
"""

import threading
from typing import TypedDict, Annotated

from langgraph.graph import StateGraph, END

from agents.answer_agent import AnswerAgent
from agents.tools import retrieve_documents
from agents.token_counter import count_tokens
from config import config


# ── 状态定义 ──────────────────────────────────────────────

class AgentState(TypedDict):
    question: str
    history: list
    deep_thinking: bool
    file_ids: list
    retrieved_docs: list
    token_count: int
    cancel_event: threading.Event


# ── 图节点函数 ────────────────────────────────────────────

def retrieve_node(state: AgentState) -> dict:
    """检索节点：从解析后的文档中检索相关内容"""
    docs = retrieve_documents(state['question'], state.get('file_ids'))
    return {'retrieved_docs': docs}


def check_tokens_node(state: AgentState) -> dict:
    """Token 计数节点：计算检索结果的总 Token 数"""
    all_text = ' '.join(doc.get('content', '') for doc in state.get('retrieved_docs', []))
    token_count = count_tokens(all_text)
    return {'token_count': token_count}


def route_by_token_count(state: AgentState) -> str:
    """条件路由：根据 Token 数量决定走哪条路径"""
    if state.get('token_count', 0) >= config.TOKEN_THRESHOLD:
        return 'need_compress'
    return 'direct_answer'


def answer_node(state: AgentState) -> dict:
    """回答节点：此节点仅作为图的结构标记，实际流式输出在 run_agent_graph 中处理"""
    return {}


# ── 构建 LangGraph ────────────────────────────────────────

def build_graph() -> StateGraph:
    """构建智能体协作流程图"""
    graph = StateGraph(AgentState)

    # 添加节点
    graph.add_node('retrieve', retrieve_node)
    graph.add_node('check_tokens', check_tokens_node)
    graph.add_node('answer', answer_node)

    # 设置入口
    graph.set_entry_point('retrieve')

    # 添加边
    graph.add_edge('retrieve', 'check_tokens')
    graph.add_conditional_edges(
        'check_tokens',
        route_by_token_count,
        {
            'need_compress': 'answer',   # 需要压缩，answer_node 中会调用初读智能体
            'direct_answer': 'answer',   # 直接回答
        }
    )
    graph.add_edge('answer', END)

    return graph.compile()


# 编译图（全局单例）
compiled_graph = build_graph()


# ── 对外接口：运行智能体流程并生成 SSE 事件 ────────────────

def run_agent_graph(
    question: str,
    history: list[dict],
    deep_thinking: bool = False,
    file_ids: list[str] = None,
    cancel_event: threading.Event = None,
):
    """
    运行智能体流程，逐条 yield SSE 事件。

    这是 message_service.py 调用的核心入口。

    Yields:
        (event_type, event_data) 元组，如：
        ('thinking', {'chunk': '...'})
        ('thinking_done', {})
        ('content', {'chunk': '...'})
        ('sources', {'sources': [...]})
    """
    file_ids = file_ids or []

    if cancel_event is None:
        cancel_event = threading.Event()

    # 构建初始状态
    initial_state = {
        'question': question,
        'history': history,
        'deep_thinking': deep_thinking,
        'file_ids': file_ids,
        'retrieved_docs': [],
        'token_count': 0,
        'cancel_event': cancel_event,
    }

    # 1. 使用 LangGraph 执行检索和 Token 判断
    # （这部分不需要流式输出，直接执行到 answer 节点前）
    final_state = initial_state.copy()

    # 手动执行检索
    retrieved = retrieve_documents(question, file_ids)
    final_state['retrieved_docs'] = retrieved

    # 检查取消
    if cancel_event.is_set():
        return

    # Token 计数
    all_text = ' '.join(doc.get('content', '') for doc in retrieved)
    token_count = count_tokens(all_text)
    final_state['token_count'] = token_count

    # 2. 深度思考模式：输出思考过程
    if deep_thinking:
        yield ('thinking', {'chunk': f'检索到 {len(retrieved)} 个相关文档片段，'})
        yield ('thinking', {'chunk': f'总 Token 数约 {token_count}。'})

        if token_count >= config.TOKEN_THRESHOLD:
            yield ('thinking', {'chunk': f'超过 {config.TOKEN_THRESHOLD} Token 阈值，将调用初读智能体进行压缩分析。'})
        else:
            yield ('thinking', {'chunk': '在上下文窗口范围内，将直接进行回答。'})

    # 检查取消
    if cancel_event.is_set():
        return

    # 3. 调用回答智能体（流式）
    answer_agent = AnswerAgent()
    for event_type, event_data in answer_agent.answer_stream(
        question=question,
        history=history,
        retrieved_docs=retrieved,
        token_count=token_count,
    ):
        if cancel_event.is_set():
            return
        yield (event_type, event_data)
