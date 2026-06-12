"""
消息收发 API（核心接口 — SSE 流式响应）

端点：
  POST /api/sessions                        创建会话 + 发送首条消息（合并 SSE）
  POST /api/sessions/<id>/messages          发送消息（SSE 流式回复）
  POST /api/sessions/<id>/messages/<mid>/abort   中止 AI 生成
"""

from flask import request, jsonify
from api import api_bp
from services.message_service import MessageService
from services.abort_service import abort_manager
from utils.sse import sse_response


@api_bp.route('/sessions', methods=['POST'])
def create_session_with_message():
    """
    创建会话 + 发送首条消息 + SSE 流式回复（合并接口）。
    一步完成，避免两次网络往返。
    """
    data = request.get_json()
    if not data or not data.get('content'):
        return jsonify({
            'error': 'bad_request',
            'message': '消息内容不能为空'
        }), 400

    content = data['content']
    deep_thinking = data.get('deepThinking', False)
    file_ids = data.get('fileIds', [])
    domain = data.get('domain')
    doc_ids = data.get('docIds')
    options = data.get('options')

    service = MessageService()
    generator = service.create_session_with_message(
        content=content,
        deep_thinking=deep_thinking,
        file_ids=file_ids,
        domain=domain,
        doc_ids=doc_ids,
        options=options,
    )
    return sse_response(generator)


@api_bp.route('/sessions/<session_id>/messages', methods=['POST'])
def send_message(session_id: str):
    """
    在已有会话中发送消息，后端通过智能体系统生成回答，以 SSE 流式返回。
    """
    # 验证会话是否存在
    from services.session_service import SessionService
    session_svc = SessionService()
    if not session_svc.session_exists(session_id):
        return jsonify({
            'error': 'session_not_found',
            'message': '会话不存在'
        }), 404

    data = request.get_json()
    if not data:
        return jsonify({
            'error': 'bad_request',
            'message': '请求体不能为空'
        }), 400

    content = data.get('content', '')
    deep_thinking = data.get('deepThinking', False)
    file_ids = data.get('fileIds', [])
    domain = data.get('domain')
    doc_ids = data.get('docIds')
    options = data.get('options')

    if not content and not file_ids:
        return jsonify({
            'error': 'bad_request',
            'message': '消息内容和文件ID不能同时为空'
        }), 400

    service = MessageService()
    generator = service.send_message(
        session_id=session_id,
        content=content,
        deep_thinking=deep_thinking,
        file_ids=file_ids,
        domain=domain,
        doc_ids=doc_ids,
        options=options,
    )
    return sse_response(generator)


@api_bp.route('/sessions/<session_id>/messages/<message_id>/abort', methods=['POST'])
def abort_message(session_id: str, message_id: str):
    """中止正在进行的 AI 回答。"""
    success = abort_manager.abort(message_id)

    if not success:
        return jsonify({
            'error': 'not_found',
            'message': '未找到正在生成的消息'
        }), 404

    return jsonify({
        'success': True,
        'message': '已中止生成'
    })
