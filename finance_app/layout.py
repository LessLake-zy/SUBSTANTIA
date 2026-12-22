"""NiceGUI interface for 木账. Business data remains in the local SQLite store."""
from nicegui import ui
from datetime import date
from pathlib import Path

from contextlib import contextmanager
from .db import storage_label


GREEN='#356b56'
STYLE='''<style>
body{background:#f5f7f8;color:#263238;font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",sans-serif}
.q-header{height:62px;box-shadow:0 1px 3px rgba(25,35,30,.06)!important;border-bottom:1px solid #e8ecef}
.page-wrap{max-width:1420px;margin:auto;padding:30px 38px 48px;gap:20px}
.page-wrap>.text-h4{font-size:25px;font-weight:600;letter-spacing:-.45px;margin:2px 0 4px}
.panel,.q-card{background:#fff;border:1px solid #e5eaed;border-radius:12px;box-shadow:0 2px 7px rgba(32,48,40,.035)}
.panel{padding:20px 22px}
.metric{background:#fff;border:1px solid #e5eaed;border-radius:12px;padding:18px 20px;min-width:170px;flex:1;box-shadow:0 2px 7px rgba(32,48,40,.035)}
.metric .val{font-size:25px;font-weight:650;letter-spacing:-.5px;margin-top:9px;color:#263b32}.muted{color:#829089;font-size:12px}
.q-btn{border-radius:7px;text-transform:none;font-weight:500;letter-spacing:0}
.q-field--outlined .q-field__control{border-radius:7px}
.ag-theme-quartz{--ag-font-family:inherit;--ag-font-size:12px;--ag-border-color:#e6ebee;--ag-header-background-color:#f7f9fa;--ag-row-hover-color:#f3f7f5;--ag-header-foreground-color:#64736b;--ag-foreground-color:#35423b;--ag-wrapper-border-radius:9px}
.dashboard-chart{width:calc(50% - 10px);min-width:360px}
@media(max-width:900px){.page-wrap{padding:24px 20px}.dashboard-chart{width:100%;min-width:100%}}
@media(max-width:600px){.page-wrap{padding:18px 12px}.panel{padding:16px}.metric{min-width:calc(50% - 8px);padding:14px}.metric .val{font-size:20px}}
</style>'''

def money(n): return '¥{:,.2f}'.format(n or 0)
@contextmanager
def shell(title,active):
    ui.colors(primary=GREEN,secondary='#c69b68')
    ui.add_head_html(STYLE)
    ui.add_css((Path(__file__).parent / 'static/ledger.css').read_text(encoding='utf-8'))
    with ui.left_drawer(value=False).classes('bg-white').props('width=238 show-if-above') as drawer:
        ui.label('木账').classes('text-h5 text-weight-bold q-pa-md').style('letter-spacing:1px;color:#356b56')
        ui.label('PERSONAL FINANCE').classes('text-caption text-grey q-px-md q-pb-sm')
        for label,path in [('总览','/'),('收支记录','/transactions'),('预算预测','/budget'),
                           ('投资资产','/investments'),('固定资产','/fixed'),('系统设置','/settings')]:
            ui.button(label,on_click=lambda p=path:ui.navigate.to(p)).props('flat').classes(('text-primary' if active==label else 'text-grey-8')+' w-full justify-start')
        ui.space()
        ui.label(storage_label()).classes('text-caption text-grey q-pa-md')
    with ui.header().classes('bg-white text-dark items-center q-px-md'):
        ui.button(icon='menu',on_click=lambda: drawer.run_method('toggle')).props('flat round')
        ui.label('木账').classes('text-subtitle1 text-weight-bold')
        ui.space()
        ui.label(date.today().strftime('%Y年%m月%d日')).classes('text-caption text-grey')
    with ui.column().classes('page-wrap w-full'):
        ui.label('个人财务  /  '+title).classes('text-caption text-grey-7')
        ui.label(title).classes('text-h4 text-weight-medium')
        yield
