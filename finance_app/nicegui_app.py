"""Local NiceGUI app entry point."""
from nicegui import ui

from . import nicegui_routes  # register the page handlers
from . import db, mysql_store


def run(port=8765):
    db.use_mysql(mysql_store.PRODUCTION)
    try:
        db.init_db()
    except (*db.DATABASE_ERRORS, OSError, KeyError) as exc:
        raise SystemExit('无法打开本机 MySQL 的 FM 账本，请检查服务、连接配置和表结构。'
                         f'错误类型 {type(exc).__name__}') from None
    ui.run(title='木账 · 个人财务管理', host='127.0.0.1', port=port, reload=False, show=False)
