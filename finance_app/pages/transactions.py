from datetime import date
from ..db import all_rows
from ..ui import page, e, money, table

def render():
    cats=all_rows("SELECT kind,name FROM categories ORDER BY name")
    opt=''.join('<option value="%s">%s</option>'%(e(r['name']),e(r['name'])) for r in cats)
    form='<section class="panel"><div class="panel-head"><div><h2>新增收支</h2><p>记录收入或支出</p></div><a class="quiet-link" href="/template/transactions.csv">下载导入模板</a></div><form class="form-grid" method="post" action="/transactions"><select name="kind"><option>支出</option><option>收入</option></select><input required type="date" name="day" value="%s"><input required type="number" min=".01" step=".01" name="amount" placeholder="金额"><select name="category">%s</select><input name="currency" value="CNY" aria-label="币种"><input name="account" placeholder="账户"><input name="description" placeholder="描述"><label class="check"><input type="checkbox" name="necessary" checked> 必要支出</label><button>保存记录</button></form></section>'%(date.today(),opt)
    importbox='<section class="panel import-panel"><div><h2>批量导入收支</h2><p>使用 CSV 模板填写数据，日期格式 YYYY-MM-DD。</p></div><form method="post" action="/import/transactions" enctype="multipart/form-data"><input type="file" name="file" accept=".csv,text/csv" required><button class="secondary">导入 CSV</button></form></section>'
    data=all_rows('SELECT * FROM tx ORDER BY day DESC,id DESC')
    out=[]
    for r in data:
        out.append('<tr><td>%s</td><td><span class="tag">%s</span></td><td>%s</td><td>%s</td><td>%s</td><td>%s %.2f</td><td><div class="actions"><a href="/transactions/edit/%s">编辑</a><form method="post" action="/transactions/delete/%s"><button class="text-button">删除</button></form></div></td></tr>'%(e(r['day']),e(r['kind']),e(r['category']),e(r['description']),e(r['account']),e(r['currency']),r['amount'],r['id'],r['id']))
    body=form+importbox+'<section class="panel"><div class="panel-head"><div><h2>收支明细</h2><p>共 %d 笔记录</p></div><a class="quiet-link" href="/export">导出 CSV</a></div>%s</section>'%(len(data),table(['日期','类型','分类','描述','账户','金额','操作'],''.join(out) or '<tr><td colspan="7" class="empty">暂无记录</td></tr>'))
    return page('收支记录',body,'收支记录')

def edit_form(ident):
    r=all_rows('SELECT * FROM tx WHERE id=?',(ident,))
    if not r: return None
    r=r[0]
    cats=all_rows('SELECT name FROM categories WHERE kind=? ORDER BY name',(r['kind'],))
    options=''.join('<option %s>%s</option>'%('selected' if c['name']==r['category'] else '',e(c['name'])) for c in cats)
    body='<section class="panel"><div class="panel-head"><div><h2>编辑收支记录</h2><p>修改后保存会更新这笔记录</p></div><a href="/transactions">返回记录</a></div><form class="form-grid" method="post" action="/transactions/edit/%s"><select name="kind"><option %s>支出</option><option %s>收入</option></select><input required type="date" name="day" value="%s"><input required type="number" min=".01" step=".01" name="amount" value="%.2f"><select name="category">%s</select><input name="currency" value="%s"><input name="account" value="%s" placeholder="账户"><input name="description" value="%s" placeholder="描述"><label class="check"><input type="checkbox" name="necessary" %s> 必要支出</label><button>保存修改</button></form></section>'%(ident,'selected' if r['kind']=='支出' else '', 'selected' if r['kind']=='收入' else '',e(r['day']),r['amount'],options,e(r['currency']),e(r['account']),e(r['description']),'checked' if r['necessary'] else '')
    return page('编辑收支',body,'收支记录')
