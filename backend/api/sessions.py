"""
会话管理 API

端点：
  GET    /api/sessions           获取会话列表
  GET    /api/sessions/<id>      获取会话详情（含消息）
  DELETE /api/sessions/<id>      删除会话
"""

from flask import jsonify, request
from api import api_bp
from services.session_service import SessionService


@api_bp.route('/sessions', methods=['GET'])
def list_sessions():
    """获取会话列表，用于侧边栏渲染。不返回消息体。"""
    sort_by = request.args.get('sort', 'createdAt')
    order = request.args.get('order', 'desc')

    service = SessionService()
    sessions = service.list_sessions(sort_by=sort_by, order=order)

    return jsonify({'sessions': sessions})


@api_bp.route('/sessions/<session_id>', methods=['GET'])
def get_session(session_id: str):
    """获取单个会话的完整信息，包含所有历史消息。"""
    service = SessionService()
    session = service.get_session(session_id)

    if session is None:
        return jsonify({
            'error': 'session_not_found',
            'message': '会话不存在'
        }), 404

    return jsonify(session)


@api_bp.route('/sessions/<session_id>', methods=['DELETE'])
def delete_session(session_id: str):
    """删除指定会话及其所有消息。"""
    service = SessionService()
    success = service.delete_session(session_id)

    if not success:
        return jsonify({
            'error': 'session_not_found',
            'message': '会话不存在'
        }), 404

    return jsonify({'success': True})
