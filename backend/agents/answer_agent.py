"""
回答智能体 (Answer Agent)

职责：
- 接收用户问题
- 调用检索工具获取相关内容
- 判断上下文长度
- 组织最终答案
- 在信息不足时向初读智能体发起追问
"""

from agents.llm import get_llm
from agents.reading_agent import ReadingAgent
from agents.tools import retrieve_documents
from agents.token_counter import count_tokens
from config import config


# 回答智能体系统提示词
ANSWER_SYSTEM_PROMPT = """你是一个专业的金融文档问答助手。基于提供的文档内容回答用户的问题。

要求：
1. 回答必须基于提供的文档内容，不能编造信息
2. 如果文档中有相关数据，以表格形式呈现关键指标
3. 在回答末尾标注引用来源（文档名称和页码）
4. 如果文档内容不足以回答问题，请明确说明
5. 使用 Markdown 格式组织回答，使结构清晰
6. 使用中文回答

对话历史：
{history}

当前用户问题：{question}

相关文档内容：
{context}"""

ANSWER_WITH_SUMMARY_PROMPT = """你是一个专业的金融文档问答助手。由于文档内容过长，已经由初读智能体进行了压缩摘要。
请基于以下摘要内容回答用户的问题。

要求：
1. 回答必须基于摘要内容，不能编造信息
2. 如果摘要中有相关数据，以表格形式呈现关键指标
3. 在回答末尾标注引用来源
4. 如果摘要内容不足以回答问题，请明确说明
5. 使用 Markdown 格式组织回答
6. 使用中文回答

对话历史：
{history}

当前用户问题：{question}

文档摘要：
{context}"""


class AnswerAgent:
    """回答智能体：负责推理和答案生成"""

    def __init__(self):
        self.llm = get_llm(temperature=0.7)
        self.reading_agent = ReadingAgent()

    def answer_stream(self, question: str, history: list[dict], retrieved_docs: list[dict], token_count: int):
        """
        流式生成回答。

        Args:
            question: 用户问题
            history: 对话历史
            retrieved_docs: 检索到的文档片段
            token_count: 文档总 Token 数

        Yields:
            (event_type, event_data) 元组
        """
        # 格式化对话历史
        history_text = self._format_history(history)

        # 判断上下文长度
        if token_count < config.TOKEN_THRESHOLD:
            # 直接回答：使用原始文档内容
            context = self._format_documents(retrieved_docs)
            prompt_template = ANSWER_SYSTEM_PROMPT
            # 不需要 thinking 事件
        else:
            # 超长文档：先调用初读智能体压缩
            yield ('thinking', {'chunk': '文档内容较长，正在使用初读智能体进行分析压缩...'})

            summary = self.reading_agent.summarize(retrieved_docs)
            context = summary
            prompt_template = ANSWER_WITH_SUMMARY_PROMPT

            yield ('thinking', {'chunk': f'初读智能体分析完成，摘要长度约 {count_tokens(summary)} Token'})
            yield ('thinking_done', {})

        # 构建 prompt
        prompt = [
            {'role': 'system', 'content': '你是一个专业的金融文档问答助手。'},
            {'role': 'user', 'content': prompt_template.format(
                history=history_text,
                question=question,
                context=context,
            )}
        ]

        # 流式生成回答
        for chunk in self.llm.stream(prompt):
            if chunk.content:
                yield ('content', {'chunk': chunk.content})

        # 汇总引用来源
        sources = self._collect_sources(retrieved_docs)
        if sources:
            yield ('sources', {'sources': sources})

    def _format_history(self, history: list[dict]) -> str:
        """格式化对话历史为文本"""
        if not history:
            return '无历史对话'

        parts = []
        for msg in history[-10:]:  # 最近 10 条消息
            role = '用户' if msg['role'] == 'user' else '助手'
            parts.append(f"{role}：{msg['content'][:500]}")
        return '\n'.join(parts)

    def _format_documents(self, docs: list[dict]) -> str:
        """格式化文档片段为可读文本"""
        parts = []
        for i, doc in enumerate(docs[:15], 1):  # 最多使用 15 个片段
            source = doc.get('source', {})
            header = f"[片段{i}] {source.get('doc', '')}"
            if source.get('page'):
                header += f" 第{source['page']}页"
            parts.append(f"{header}\n{doc.get('content', '')[:2000]}")
        return '\n\n'.join(parts)

    def _collect_sources(self, docs: list[dict]) -> list[dict]:
        """收集并去重引用来源"""
        seen = set()
        sources = []
        for doc in docs:
            source = doc.get('source', {})
            key = f"{source.get('doc', '')}_{source.get('page', '')}"
            if key not in seen and source.get('doc'):
                seen.add(key)
                sources.append({
                    'doc': source.get('doc', ''),
                    'page': source.get('page'),
                    'fileId': source.get('fileId'),
                })
        return sources
