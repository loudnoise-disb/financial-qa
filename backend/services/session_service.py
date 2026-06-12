"""
会话管理服务

负责会话的 CRUD 操作，底层使用 JSONL 文件存储。
"""

from config import config
from utils.jsonl import JSONLStore


class SessionService:
    """会话管理服务"""

    def __init__(self):
        self.store = JSONLStore(config.SESSION_DIR)

    def list_sessions(self, sort_by: str = 'createdAt', order: str = 'desc') -> list[dict]:
        """
        获取所有会话的元信息列表（不含消息）。
        按 createdAt 排序，默认降序。
        """
        metas = self.store.list_all_meta()

        # 移除 type 字段，只返回前端需要的字段
        sessions = []
        for meta in metas:
            sessions.append({
                'id': meta.get('id'),
                'title': meta.get('title'),
                'createdAt': meta.get('createdAt'),
                'deepThinking': meta.get('deepThinking', False),
            })

        # 排序
        reverse = order.lower() == 'desc'
        sessions.sort(key=lambda s: s.get(sort_by, ''), reverse=reverse)

        return sessions

    def get_session(self, session_id: str) -> dict | None:
        """
        获取单个会话的完整信息，包含所有历史消息。
        如果会话不存在，返回 None。
        """
        records = self.store.read_all(session_id)
        if not records:
            return None

        # 第一条记录是会话元信息
        meta = records[0]
        messages = []

        for record in records[1:]:
            if record.get('type') != 'message':
                continue

            msg = {
                'id': record.get('id'),
                'role': record.get('role'),
                'content': record.get('content', ''),
                'timestamp': record.get('timestamp'),
            }

            if record.get('role') == 'user':
                msg['deepThinking'] = record.get('deepThinking', False)
                msg['files'] = record.get('files', [])
            elif record.get('role') == 'assistant':
                msg['thinkingProcess'] = record.get('thinkingProcess')
                msg['sources'] = record.get('sources', [])

            messages.append(msg)

        return {
            'id': meta.get('id'),
            'title': meta.get('title'),
            'createdAt': meta.get('createdAt'),
            'deepThinking': meta.get('deepThinking', False),
            'messages': messages,
        }

    def delete_session(self, session_id: str) -> bool:
        """删除指定会话及其 JSONL 文件。成功返回 True，不存在返回 False。"""
        return self.store.delete(session_id)

    def session_exists(self, session_id: str) -> bool:
        """检查会话是否存在"""
        return self.store.exists(session_id)
