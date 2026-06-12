"""
Token 计数工具

使用 tiktoken 计算文本的 Token 数量。
"""

import tiktoken


def count_tokens(text: str, model: str = 'gpt-4o') -> int:
    """
    计算文本的 Token 数量。

    Args:
        text: 要计算的文本
        model: 模型名称，决定使用哪种 tokenizer

    Returns:
        Token 数量
    """
    try:
        encoding = tiktoken.encoding_for_model(model)
    except KeyError:
        # 如果模型不在 tiktoken 的支持列表中，使用 cl100k_base（GPT-4 的 tokenizer）
        encoding = tiktoken.get_encoding('cl100k_base')

    return len(encoding.encode(text))


def count_messages_tokens(messages: list[dict], model: str = 'gpt-4o') -> int:
    """
    计算消息列表的总 Token 数。

    Args:
        messages: 消息列表，每条消息包含 role 和 content
        model: 模型名称

    Returns:
        总 Token 数量
    """
    total = 0
    for msg in messages:
        # 每条消息有 4 个 Token 的开销（role、格式等）
        total += 4
        total += count_tokens(msg.get('content', ''), model)
    return total


def is_within_threshold(text: str, threshold: int = 128000, model: str = 'gpt-4o') -> bool:
    """检查文本的 Token 数是否在阈值内"""
    return count_tokens(text, model) < threshold
