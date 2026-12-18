from datetime import date
from ..db import all_rows
from ..ui import page, e, money, table

def render():
    categories=['现金及存款','股票','基金','ETF','外币','债券','其他']
    opts=''.join('<option>'+e(c)+'</option>' for c in categories)
    form='<section class="panel"><div class="panel-head"><div><h2>新增估值快照</h2><p>每次提交会保留历史，不覆盖此前估值</p></div></div><form class="form-grid" method="post" action="/investments"><input name="name" placeholder="资产名称" required><select name="category">%s</select><input name="currency" value="CNY"><input type="number" step=".01" name="cost" placeholder="持仓成本" required><input type="number" step=".01" name="value" placeholder="当前市值" required><input type="date" name="updated" value="%s"><input name="notes" placeholder="备注"><button>保存估值</button></form></section>'%(opts,date.today())
    data=all_rows('SELECT * FROM investments ORDER BY updated DESC,id DESC')
    out=''.join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s %.2f</td><td>%s %.2f</td><td>%s</td><td><div class="actions"><a href="/investments/edit/%s">编辑</a><form method="post" action="/investments/delete/%s"><button class="text-button">删除</button></form></div></td></tr>'%(e(r['name']),e(r['category']),e(r['updated']),e(r['currency']),r['cost'],e(r['currency']),r['value'],e(r['notes']),r['id'],r['id']) for r in data)
    imp='<section class="panel import-panel"><div><h2>批量导入估值</h2><p>按模板字段填写 CSV 后导入</p></div><form method="post" action="/import/investments" enctype="multipart/form-data"><input type="file" name="file" accept=".csv" required><button class="secondary">导入 CSV</button></form></section>'
    body=form+imp+'<section class="panel"><div class="panel-head"><div><h2>估值历史</h2><p>每次录入独立保存</p></div><a class="quiet-link" href="/template/investments.csv">下载模板</a></div>'+table(['资产','分类','估值日期','持仓成本','市场估值','备注','操作'],out or '<tr><td colspan="7" class="empty">暂无投资估值</td></tr>')+'</section>'
    return page('投资资产',body,'投资资产')
