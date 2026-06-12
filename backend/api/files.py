"""
文件管理 API

端点：
  POST /api/files/upload            上传文件
  GET  /api/files/<fileId>/status   查询文件处理状态
  GET  /api/files/<fileId>          文件预览/下载
"""

import os
from flask import request, jsonify, send_file
from api import api_bp
from services.file_service import FileService
from config import config


@api_bp.route('/files/upload', methods=['POST'])
def upload_file():
    """
    上传金融文档（PDF、Word、Excel 等）。
    后端接收后进行解析和索引。
    """
    if 'file' not in request.files:
        return jsonify({
            'error': 'bad_request',
            'message': '请提供要上传的文件'
        }), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({
            'error': 'bad_request',
            'message': '文件名为空'
        }), 400

    # 检查文件扩展名
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in config.ALLOWED_EXTENSIONS:
        return jsonify({
            'error': 'unsupported_file_type',
            'message': f'不支持的文件类型：{ext}，请上传 PDF/Word/Excel/TXT/CSV 文件'
        }), 400

    service = FileService()
    result = service.upload_file(file)

    if result.get('error'):
        status_code = 413 if result['error'] == 'file_too_large' else 400
        return jsonify(result), status_code

    return jsonify(result)


@api_bp.route('/files/<file_id>/status', methods=['GET'])
def get_file_status(file_id: str):
    """查询文件处理状态（大文件异步解析时轮询）。"""
    service = FileService()
    status = service.get_status(file_id)

    if status is None:
        return jsonify({
            'error': 'not_found',
            'message': '文件不存在'
        }), 404

    return jsonify(status)


@api_bp.route('/files/<file_id>', methods=['GET'])
def get_file(file_id: str):
    """文件预览/下载。"""
    preview = request.args.get('preview', 'false').lower() == 'true'
    page = request.args.get('page', type=int)

    service = FileService()
    file_path = service.get_file_path(file_id)

    if file_path is None or not os.path.exists(file_path):
        return jsonify({
            'error': 'not_found',
            'message': '文件不存在'
        }), 404

    # 直接返回原始文件
    return send_file(
        file_path,
        as_attachment=not preview,
        download_name=os.path.basename(file_path)
    )
