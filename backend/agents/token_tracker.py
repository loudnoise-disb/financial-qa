"""
LLM Token 用量追踪器

全局累积器 + TrackedChatOpenAI 包装类。
每次调用 get_tracked_llm() 返回的 LLM 实例会自动将
invoke() 和 stream() 的 token 用量累加到全局计数器。
"""

import threading


class _TokenAccumulator:
    """线程安全的 Token 累积器"""

    def __init__(self):
        self._lock = threading.Lock()
        self._prompt = 0
        self._completion = 0
        self._total = 0

    def add(self, prompt_tokens: int = 0, completion_tokens: int = 0, total_tokens: int = 0):
        with self._lock:
            self._prompt += prompt_tokens
            self._completion += completion_tokens
            self._total += total_tokens

    def get(self) -> dict:
        with self._lock:
            return {
                'prompt_tokens': self._prompt,
                'completion_tokens': self._completion,
                'total_tokens': self._total,
            }

    def reset(self):
        with self._lock:
            self._prompt = 0
            self._completion = 0
            self._total = 0


# 全局实例
_tracker = _TokenAccumulator()


def reset_usage():
    """重置计数器"""
    _tracker.reset()


def get_usage() -> dict:
    """获取累积的 token 用量"""
    return _tracker.get()


def _record_usage(response):
    """从 LLM 响应中提取并记录 token 用量"""
    if response is None:
        return
    rm = getattr(response, 'response_metadata', None) or {}
    tu = rm.get('token_usage')
    if tu:
        _tracker.add(
            prompt_tokens=tu.get('prompt_tokens', 0),
            completion_tokens=tu.get('completion_tokens', 0),
            total_tokens=tu.get('total_tokens', 0),
        )


class TrackedChatOpenAI:
    """
    ChatOpenAI 的透明包装，自动追踪 invoke/stream 的 token 用量。
    所有属性访问都委托给底层 ChatOpenAI 实例。
    """

    def __init__(self, llm):
        self._llm = llm

    def invoke(self, *args, **kwargs):
        response = self._llm.invoke(*args, **kwargs)
        _record_usage(response)
        return response

    def stream(self, *args, **kwargs):
        for chunk in self._llm.stream(*args, **kwargs):
            # 记录每个 chunk 的 usage（通常只有最后一个 chunk 有）
            _record_usage(chunk)
            yield chunk

    def ainvoke(self, *args, **kwargs):
        return self._llm.ainvoke(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._llm, name)


def get_tracked_llm(*args, **kwargs):
    """创建带 Token 追踪的 LLM 实例"""
    from agents.llm import get_llm
    return TrackedChatOpenAI(get_llm(*args, **kwargs))
