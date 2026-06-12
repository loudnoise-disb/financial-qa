"""
消息收发服务

核心业务：
1. 创建会话 + 首条消息（合并接口，SSE 流式）
2. 在已有会话中发送消息（SSE 流式）
3. 对接智能体系统获取回答
"""

import json
from datetime import datetime, timezone

from config import config
from utils.jsonl import JSONLStore
from utils.id_generator import generate_session_id, generate_message_id
from utils.sse import format_sse_event
from services.abort_service import abort_manager


class MessageService:
    """消息收发 + SSE 流式响应"""

    def __init__(self):
        self.store = JSONLStore(config.SESSION_DIR)

    def create_session_with_message(
        self, content: str, deep_thinking: bool = False, file_ids: list = None,
        domain: str = None, doc_ids: list = None, options: dict = None,
    ):
        """
        创建会话 + 发送首条消息 + SSE 流式回复。
        生成器逐条 yield SSE 事件字符串。

        新增参数（支持优化方案的三阶段流水线）：
        - domain: 领域名称
        - doc_ids: 目标文档 ID 列表
        - options: 选项字典（用于多选题）
        """
        file_ids = file_ids or []

        # 1. 生成会话 ID 和标题
        session_id = generate_session_id()
        title = content[:20] + ('...' if len(content) > 20 else '')
        now = datetime.now(timezone.utc).isoformat()

        # 2. 写入会话元信息
        session_meta = {
            'type': 'session',
            'id': session_id,
            'title': title,
            'createdAt': now,
            'deepThinking': deep_thinking,
            'domain': domain,
            'docIds': doc_ids,
        }
        self.store.append(session_id, session_meta)

        # 3. 写入用户消息
        user_msg_id = generate_message_id()
        user_msg_record = {
            'type': 'message',
            'id': user_msg_id,
            'role': 'user',
            'content': content,
            'deepThinking': deep_thinking,
            'domain': domain,
            'docIds': doc_ids,
            'options': options,
            'files': [],
            'timestamp': now,
        }
        self.store.append(session_id, user_msg_record)

        # 4. 生成 SSE 流
        return self._stream_response(
            session_id=session_id,
            session_meta=session_meta,
            content=content,
            deep_thinking=deep_thinking,
            file_ids=file_ids,
            is_new_session=True,
            domain=domain,
            doc_ids=doc_ids,
            options=options,
        )

    def send_message(
        self, session_id: str, content: str, deep_thinking: bool = False, file_ids: list = None,
        domain: str = None, doc_ids: list = None, options: dict = None,
    ):
        """
        在已有会话中发送消息 + SSE 流式回复。
        """
        file_ids = file_ids or []

        # 写入用户消息
        user_msg_id = generate_message_id()
        now = datetime.now(timezone.utc).isoformat()
        user_msg_record = {
            'type': 'message',
            'id': user_msg_id,
            'role': 'user',
            'content': content,
            'deepThinking': deep_thinking,
            'domain': domain,
            'docIds': doc_ids,
            'options': options,
            'files': [],
            'timestamp': now,
        }
        self.store.append(session_id, user_msg_record)

        # 生成 SSE 流
        return self._stream_response(
            session_id=session_id,
            session_meta=None,
            content=content,
            deep_thinking=deep_thinking,
            file_ids=file_ids,
            is_new_session=False,
            domain=domain,
            doc_ids=doc_ids,
            options=options,
        )

    def _stream_response(
        self, session_id, session_meta, content, deep_thinking, file_ids, is_new_session,
        domain=None, doc_ids=None, options=None,
    ):
        """
        核心 SSE 流生成器。

        路由策略：
        - 如果提供了 domain/doc_ids/options → 使用新的 Orchestrator 三阶段流水线
        - 否则 → 使用旧的 run_agent_graph 流程（向后兼容）
        """
        # 选择智能体后端
        use_orchestrator = bool(domain or doc_ids or options)

        if use_orchestrator:
            from agents.orchestrator import run_orchestrator
            agent_fn = lambda cancel_event: run_orchestrator(
                question=content,
                history=self._get_history(session_id),
                domain=domain,
                doc_ids=doc_ids,
                options=options,
                deep_thinking=deep_thinking,
                cancel_event=cancel_event,
            )
        else:
            from agents.graph import run_agent_graph
            agent_fn = lambda cancel_event: run_agent_graph(
                question=content,
                history=self._get_history(session_id),
                deep_thinking=deep_thinking,
                file_ids=file_ids,
                cancel_event=cancel_event,
            )

        # 1. 新会话：先发送 session_created 事件
        if is_new_session and session_meta:
            yield format_sse_event('session_created', {
                'id': session_meta['id'],
                'title': session_meta['title'],
                'createdAt': session_meta['createdAt'],
            })

        # 2. 生成 assistant 消息 ID，发送 start 事件
        assistant_msg_id = generate_message_id()
        yield format_sse_event('start', {'messageId': assistant_msg_id})

        # 3. 注册 abort 事件
        cancel_event = abort_manager.register(assistant_msg_id)

        # 4. 调用智能体系统，收集完整回答
        full_content = ''
        full_thinking = ''
        sources = []
        now = datetime.now(timezone.utc).isoformat()

        try:
            for event_type, event_data in agent_fn(cancel_event):
                # 检查是否被中止
                if cancel_event.is_set():
                    # 保存已生成的部分内容
                    self._save_partial_message(
                        session_id, assistant_msg_id,
                        full_content, full_thinking, sources, now
                    )
                    yield format_sse_event('done', {
                        'messageId': assistant_msg_id,
                        'timestamp': datetime.now(timezone.utc).isoformat(),
                        'aborted': True,
                    })
                    return

                if event_type == 'thinking':
                    full_thinking += event_data.get('chunk', '')
                    yield format_sse_event('thinking', event_data)

                elif event_type == 'thinking_done':
                    yield format_sse_event('thinking_done', {})

                elif event_type == 'content':
                    full_content += event_data.get('chunk', '')
                    yield format_sse_event('content', event_data)

                elif event_type == 'sources':
                    sources = event_data.get('sources', [])
                    yield format_sse_event('sources', event_data)

            # 5. 发送 done 事件
            done_time = datetime.now(timezone.utc).isoformat()
            yield format_sse_event('done', {
                'messageId': assistant_msg_id,
                'timestamp': done_time,
            })

            # 6. 写入完整的 assistant 消息到 JSONL
            assistant_record = {
                'type': 'message',
                'id': assistant_msg_id,
                'role': 'assistant',
                'content': full_content,
                'thinkingProcess': full_thinking if deep_thinking else None,
                'sources': sources,
                'timestamp': done_time,
            }
            self.store.append(session_id, assistant_record)

        except Exception as e:
            # 发送错误事件
            yield format_sse_event('error', {
                'code': 'agent_error',
                'message': f'智能体处理失败：{str(e)}',
            })
        finally:
            # 清理 abort 注册
            abort_manager.unregister(assistant_msg_id)

    def _get_history(self, session_id: str) -> list[dict]:
        """获取会话历史消息，用于传递给智能体"""
        records = self.store.read_all(session_id)
        history = []
        for record in records:
            if record.get('type') == 'message':
                history.append({
                    'role': record.get('role'),
                    'content': record.get('content', ''),
                })
        return history

    def _save_partial_message(self, session_id, msg_id, content, thinking, sources, timestamp):
        """中止时保存已生成的部分内容"""
        record = {
            'type': 'message',
            'id': msg_id,
            'role': 'assistant',
            'content': content,
            'thinkingProcess': thinking if thinking else None,
            'sources': sources,
            'timestamp': timestamp,
            'aborted': True,
        }
        self.store.append(session_id, record)
