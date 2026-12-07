import uvicorn

from config.env import AppConfig
from scripts.compile_i18n import compile_catalogs
from server import create_app

compile_catalogs(isolate_plugin_errors=True)

# 其他代码写 import app时，会调用create_app()创建应用实例，暴露出去
if __name__ != '__main__':
    app = create_app()

# 当直接运行 app.py 时，会启动 FastAPI 应用
if __name__ == '__main__':
    uvicorn.run(
        app='server:create_app',  # 组装应用实例
        host=AppConfig.app_host,
        port=AppConfig.app_port,
        root_path=AppConfig.app_root_path,
        reload=AppConfig.app_reload,
        workers=AppConfig.app_workers,
        factory=True,
    )
