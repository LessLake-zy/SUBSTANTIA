from datetime import date
from ..db import all_rows
from ..ui import page, e, money, table

def render():
    form='<section class="panel"><div class="panel-head"><div><h2>新增固定资产</h2><p>直线折旧与月度储备估算</p></div><a class="quiet-link" href="/template/fixed.csv">下载模板</a></div><form class="form-grid" method="post" action="/fixed"><input name="name" placeholder="资产名称" required><input name="category" placeholder="分类，如电脑、汽车" required><input type="date" name="purchased" value="%s" required><input type="number" step=".01" name="price" placeholder="购入价格" required><input type="number" min=".1" step=".1" name="life" placeholder="预计使用年限" required><input type="number" step=".01" name="residual" placeholder="预计残值" value="0"><input type="date" name="replacement" aria-label="预计更新日期"><input type="number" step=".01" name="target" placeholder="替代品预算" value="0"><button>保存资产</button></form></section>'%date.today()
    data=all_rows('SELECT * FROM fixed ORDER BY purchased DESC')
    out=[]
    for r in data:
        age=max(0,(date.today()-date.fromisoformat(r['purchased'])).days/365.25)
        book=max(r['residual'],r['price']-(r['price']-r['residual'])*min(1,age/r['life']))
        months=max(1,((date.fromisoformat(r['replacement'])-date.today()).days//30) if r['replacement'] else 60)
        fund=max(0,r['target']-r['residual'])
        out.append('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s / 月</td><td><div class="actions"><a href="/fixed/edit/%s">编辑</a><form method="post" action="/fixed/delete/%s"><button class="text-button">删除</button></form></div></td></tr>'%(e(r['name']),e(r['category']),money(r['price']),money(book),e(r['replacement'] or '未设置'),money(fund/months),r['id'],r['id']))
    imp='<section class="panel import-panel"><div><h2>批量导入固定资产</h2><p>按模板字段填写 CSV 后导入</p></div><form method="post" action="/import/fixed" enctype="multipart/form-data"><input type="file" name="file" accept=".csv" required><button class="secondary">导入 CSV</button></form></section>'
    body=form+imp+'<section class="panel"><div class="panel-head"><div><h2>固定资产与更新计划</h2><p>账面价值按购买日至今计算，储备建议按剩余月数估算</p></div></div>'+table(['资产','分类','购入价','账面价值','预计更新','月储备建议','操作'],''.join(out) or '<tr><td colspan="7" class="empty">暂无固定资产</td></tr>')+'</section>'
    return page('固定资产',body,'固定资产')
