from ..db import all_rows
from ..ui import page, e, table

def render():
    form='<section class="panel"><div class="panel-head"><div><h2>新增分类</h2><p>支出和收入使用各自的分类</p></div><a class="quiet-link" href="/template/transactions.csv">收支导入模板</a></div><form class="form-grid compact" method="post" action="/settings"><select name="kind"><option>支出</option><option>收入</option></select><input name="name" placeholder="分类名称" required><button>添加分类</button></form></section>'
    data=all_rows('SELECT kind,name FROM categories ORDER BY kind,name')
    out=''.join('<tr><td>%s</td><td>%s</td><td><div class="actions"><a href="/settings/edit?kind=%s&name=%s">编辑</a><form method="post" action="/settings/delete"><input type="hidden" name="kind" value="%s"><input type="hidden" name="old_name" value="%s"><button class="text-button">删除</button></form></div></td></tr>'%(e(r['kind']),e(r['name']),e(r['kind']),e(r['name']),e(r['kind']),e(r['name'])) for r in data)
    return page('分类设置',form+'<section class="panel"><div class="panel-head"><div><h2>分类管理</h2><p>共 %d 个分类</p></div></div>%s</section>'%(len(data),table(['类型','分类','操作'],out)),'分类设置')
