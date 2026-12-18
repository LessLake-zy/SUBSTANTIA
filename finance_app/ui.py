from datetime import date
from html import escape

NAV=[('总览','/'),('收支记录','/transactions'),('投资资产','/investments'),('固定资产','/fixed'),('分类设置','/settings')]

def e(value): return escape(str(value if value is not None else ''),quote=True)
def money(value): return '¥{:,.2f}'.format(value or 0)

def page(title, body, active):
    nav=''.join('<a class="%s" href="%s">%s</a>'%('active' if name==active else '',url,name) for name,url in NAV)
    return '''<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>%s · 木账</title><link rel="stylesheet" href="/static/style.css">
    <div class="layout"><aside class="sidebar"><div class="brand">木账<span>·</span></div><div class="nav-caption">PERSONAL FINANCE</div><nav>%s</nav>
    <div class="side-bottom"><a href="/export">导出收支 CSV</a><small>本地数据 · SQLite</small></div></aside>
    <main><header><div><div class="eyebrow">个人财务管理</div><h1>%s</h1></div><time>%s</time></header>%s
    <footer>木账 · 数据保存在本机 finance.db</footer></main></div></html>'''%(e(title),nav,e(title),date.today().strftime('%Y年%m月%d日'),body)

def table(headers, body):
    return '<div class="table-scroll"><table><thead><tr>'+''.join('<th>'+x+'</th>' for x in headers)+'</tr></thead><tbody>'+body+'</tbody></table></div>'

def button(label='保存', secondary=False):
    return '<button class="%s">%s</button>'%('secondary' if secondary else '',e(label))
