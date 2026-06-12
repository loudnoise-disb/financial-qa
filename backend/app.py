"""
金融长文档智能问答平台 — Flask 应用入口

启动方式：
  conda activate financial-qa
  python app.py
"""

import logging
from flask import Flask
from flask_cors import CORS
from config import config
from api import api_bp
from api.errors import register_error_handlers

# ── 日志配置 ──────────────────────────────────────────────
logging.basicConfig(
    level=logging.DEBUG if config.FLASK_DEBUG else logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
)
logger = logging.getLogger(__name__)


def create_app() -> Flask:
    """创建并配置 Flask 应用"""
    app = Flask(__name__)

    # CORS 配置：允许前端跨域访问
    CORS(app, resources={r"/api/*": {"origins": "*"}})

    # 文件上传大小限制
    app.config['MAX_CONTENT_LENGTH'] = config.MAX_FILE_SIZE

    # 注册全局错误处理器
    register_error_handlers(app)

    # 注册 API Blueprint
    app.register_blueprint(api_bp)

    # 确保存储目录存在
    config.ensure_dirs()

    # 健康检查端点
    @app.route('/health')
    def health():
        return {'status': 'ok', 'service': 'financial-qa-api'}

    return app


if __name__ == '__main__':
    app = create_app()
    logger.info(f"启动 Flask 服务: {config.FLASK_HOST}:{config.FLASK_PORT}")
    logger.info(f"LLM 模型: {config.OPENAI_MODEL}")
    logger.info(f"LLM Base URL: {config.OPENAI_BASE_URL}")

    app.run(
        host=config.FLASK_HOST,
        port=config.FLASK_PORT,
        debug=config.FLASK_DEBUG,
        threaded=True,  # 支持并发 SSE 连接
    )
