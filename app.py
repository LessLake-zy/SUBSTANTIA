"""木账 NiceGUI 应用入口。运行 python3 app.py 启动本地服务。"""
from argparse import ArgumentParser

from finance_app.nicegui_app import run

if __name__ == '__main__':
    parser = ArgumentParser(description='木账 · 个人财务管理')
    parser.add_argument('--port', type=int, default=8765, help='本机应用端口')
    run(parser.parse_args().port)
