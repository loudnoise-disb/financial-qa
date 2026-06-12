"""
初读智能体 (Reading Agent)

职责：
- 阅读超长文档
- 理解文档结构
- 提炼关键信息
- 生成结构化摘要（文档摘要、核心事实、关键实体、证据索引）
- 响应回答智能体的追问
"""

import json

from agents.llm import get_llm


# 初读智能体系统提示词
READING_SYSTEM_PROMPT = """你是一个专业的金融文档分析助手。你的任务是阅读金融文档内容，并输出结构化的分析结果。

请按照以下格式输出：

## 文档摘要
[对文档整体内容的概述，2-3句话]

## 核心事实
1. [重要事实和结论1]
2. [重要事实和结论2]
...

## 关键实体
- [人物、机构、产品、时间等关键实体]

## 证据索引
- [来源位置，如章节、页码]

要求：
1. 摘要必须准确，不能遗漏关键数据
2. 数字数据必须保留原始精度
3. 证据索引必须包含页码或章节信息
4. 使用中文回答"""

FOLLOW_UP_PROMPT = """你是一个专业的金融文档分析助手。之前你已经阅读了一份金融文档并生成了摘要。
现在回答智能体需要你补充以下信息：

追问：{question}

请在原文中查找相关信息并回答。如果原文中没有相关信息，请明确说明。
回答必须包含具体的数据和来源位置（页码/章节）。"""


class ReadingAgent:
    """初读智能体：负责超长文档的阅读、理解和压缩"""

    def __init__(self):
        self.llm = get_llm(temperature=0.3)
        self.document_cache: dict[str, str] = {}

    def summarize(self, documents: list[dict]) -> str:
        """
        对超长文档进行压缩摘要。

        Args:
            documents: 检索到的文档片段列表

        Returns:
            结构化摘要文本
        """
        # 组装文档内容
        doc_text = self._assemble_documents(documents)

        prompt = [
            {'role': 'system', 'content': READING_SYSTEM_PROMPT},
            {'role': 'user', 'content': f'请分析以下金融文档内容：\n\n{doc_text}'}
        ]

        response = self.llm.invoke(prompt)
        return response.content

    def summarize_stream(self, documents: list[dict]):
        """
        流式版本的文档摘要。yield 每个 chunk。
        """
        doc_text = self._assemble_documents(documents)

        prompt = [
            {'role': 'system', 'content': READING_SYSTEM_PROMPT},
            {'role': 'user', 'content': f'请分析以下金融文档内容：\n\n{doc_text}'}
        ]

        for chunk in self.llm.stream(prompt):
            if chunk.content:
                yield chunk.content

    def follow_up(self, question: str, documents: list[dict] = None) -> str:
        """
        响应回答智能体的追问。

        Args:
            question: 追问的问题
            documents: 原始文档片段

        Returns:
            补充信息文本
        """
        context = ''
        if documents:
            context = self._assemble_documents(documents)

        prompt = [
            {'role': 'system', 'content': FOLLOW_UP_PROMPT.format(question=question)},
            {'role': 'user', 'content': f'文档内容：\n{context}\n\n追问：{question}'}
        ]

        response = self.llm.invoke(prompt)
        return response.content

    def follow_up_stream(self, question: str, documents: list[dict] = None):
        """流式版本的追问"""
        context = ''
        if documents:
            context = self._assemble_documents(documents)

        prompt = [
            {'role': 'system', 'content': FOLLOW_UP_PROMPT.format(question=question)},
            {'role': 'user', 'content': f'文档内容：\n{context}\n\n追问：{question}'}
        ]

        for chunk in self.llm.stream(prompt):
            if chunk.content:
                yield chunk.content

    def _assemble_documents(self, documents: list[dict]) -> str:
        """将文档片段组装为可读的文本"""
        parts = []
        for i, doc in enumerate(documents, 1):
            source = doc.get('source', {})
            header = f"--- 文档片段 {i} ---"
            header += f"\n来源：{source.get('doc', '未知文档')}"
            if source.get('page'):
                header += f" 第{source['page']}页"
            if source.get('clause'):
                header += f" {source['clause']}"

            parts.append(f"{header}\n{doc.get('content', '')}")

        return '\n\n'.join(parts)
