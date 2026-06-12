"""
SSE (Server-Sent Events) 格式化工具

提供 SSE 事件格式化函数和 Flask Response 包装器。
"""

import json
from flask import Response, stream_with_context


def format_sse_event(event: str, data: dict) -> str:
    """
    格式化一条 SSE 事件。

    Args:
        event: 事件类型（如 'content', 'thinking', 'done'）
        data: 事件数据字典

    Returns:
        SSE 格式字符串，如 "event: content\\ndata: {...}\\n\\n"
    """
    json_data = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {json_data}\n\n"


def sse_response(generator):
    """
    将 Python 生成器包装为 Flask SSE Response。

    Args:
        generator: 产出 SSE 事件字符串的生成器

    Returns:
        Flask Response 对象，Content-Type 为 text/event-stream
    """
    return Response(
        stream_with_context(generator),
        content_type='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'X-Accel-Buffering': 'no',
            'Connection': 'keep-alive',
        }
    )
