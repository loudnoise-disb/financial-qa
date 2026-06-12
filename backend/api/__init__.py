"""
API Blueprint 注册

将所有 API 路由注册到统一的 Blueprint 下，前缀为 /api。
"""

from flask import Blueprint

api_bp = Blueprint('api', __name__, url_prefix='/api')

from . import sessions, messages, files  # noqa: E402, F401
