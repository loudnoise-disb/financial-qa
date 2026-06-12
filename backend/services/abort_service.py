"""
中止生成管理

维护正在进行的 AI 回答任务，支持用户主动中止。
"""

import threading


class AbortManager:
    """管理所有正在进行的 AI 生成任务的取消事件"""

    def __init__(self):
        self._events: dict[str, threading.Event] = {}
        self._lock = threading.Lock()

    def register(self, message_id: str) -> threading.Event:
        """注册一个新的生成任务，返回取消事件"""
        event = threading.Event()
        with self._lock:
            self._events[message_id] = event
        return event

    def abort(self, message_id: str) -> bool:
        """中止指定消息的生成。成功返回 True，未找到返回 False。"""
        with self._lock:
            event = self._events.get(message_id)
        if event is None:
            return False
        event.set()
        return True

    def unregister(self, message_id: str) -> None:
        """生成完成后移除注册"""
        with self._lock:
            self._events.pop(message_id, None)

    def is_aborted(self, message_id: str) -> bool:
        """检查指定消息是否已被中止"""
        with self._lock:
            event = self._events.get(message_id)
        if event is None:
            return False
        return event.is_set()


# 全局单例
abort_manager = AbortManager()
