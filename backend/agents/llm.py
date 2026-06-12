"""
LLM 实例管理

提供 OpenAI 兼容接口的 ChatModel 实例。
支持 GPT-4o、DeepSeek、Qwen 等兼容 OpenAI API 格式的模型。
"""

from langchain_openai import ChatOpenAI
from config import config


def get_llm(
    model: str = None,
    temperature: float = 0.7,
    streaming: bool = True,
    max_tokens: int = None,
) -> ChatOpenAI:
    """
    创建 LLM 实例。

    Args:
        model: 模型名称，默认使用配置文件中的 OPENAI_MODEL
        temperature: 温度参数
        streaming: 是否启用流式输出
        max_tokens: 最大输出 Token 数

    Returns:
        ChatOpenAI 实例（兼容所有 OpenAI API 格式的服务）
    """
    kwargs = {
        'model': model or config.OPENAI_MODEL,
        'temperature': temperature,
        'streaming': streaming,
        'openai_api_key': config.OPENAI_API_KEY,
        'openai_api_base': config.OPENAI_BASE_URL,
    }
    if max_tokens:
        kwargs['max_tokens'] = max_tokens

    return ChatOpenAI(**kwargs)
