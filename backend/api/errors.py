"""
全局错误处理器

统一错误响应格式：{"error": "error_code", "message": "人类可读描述"}
"""

from flask import jsonify


def register_error_handlers(app):
    """在 Flask app 上注册全局错误处理器"""

    @app.errorhandler(400)
    def bad_request(e):
        return jsonify({
            'error': 'bad_request',
            'message': str(e.description) if hasattr(e, 'description') else '请求参数错误'
        }), 400

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({
            'error': 'not_found',
            'message': '请求的资源不存在'
        }), 404

    @app.errorhandler(413)
    def file_too_large(e):
        return jsonify({
            'error': 'file_too_large',
            'message': '文件大小超过限制'
        }), 413

    @app.errorhandler(500)
    def internal_error(e):
        return jsonify({
            'error': 'internal_error',
            'message': '服务器内部错误，请稍后重试'
        }), 500
