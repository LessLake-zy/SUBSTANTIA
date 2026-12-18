from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse, quote
from email.parser import BytesParser
from email.policy import default
import csv, io, sqlite3
from .db import init_db, connect, all_rows
from .ui import page, e
from .pages import dashboard, transactions, investments, fixed_assets, settings

def fields(raw):
    return {k:v[0] for k,v in parse_qs(raw.decode('utf-8'),keep_blank_values=True).items()}

def edit_page(table, ident):
    r=all_rows('SELECT * FROM '+table+' WHERE id=?',(ident,))
    if not r: return page('记录不存在','<section class="panel">未找到这条记录</section>','')
    r=dict(r[0])
    if table=='tx':
        cats=all_rows('SELECT name FROM categories WHERE kind=? ORDER BY name',(r['kind'],))
        options=''.join('<option %s>%s</option>'%('selected' if c['name']==r['category'] else '',e(c['name'])) for c in cats)
        inputs='<select name="kind"><option %s>支出</option><option %s>收入</option></select><input type="date" name="day" value="%s" required><input type="number" step=".01" name="amount" value="%s" required><select name="category">%s</select><input name="currency" value="%s"><input name="account" value="%s" placeholder="账户"><input name="description" value="%s" placeholder="描述"><label class="check"><input type="checkbox" name="necessary" %s>必要支出</label>'%('selected' if r['kind']=='支出' else '', 'selected' if r['kind']=='收入' else '',e(r['day']),r['amount'],options,e(r['currency']),e(r['account']),e(r['description']),'checked' if r['necessary'] else '')
        action='/transactions/edit/'+str(ident); title='编辑收支'
    elif table=='investments':
        choices=['现金及存款','股票','基金','ETF','外币','债券','其他']
        options=''.join('<option %s>%s</option>'%('selected' if c==r['category'] else '',e(c)) for c in choices)
        inputs='<input name="name" value="%s" required><select name="category">%s</select><input name="currency" value="%s"><input type="number" step=".01" name="cost" value="%s"><input type="number" step=".01" name="value" value="%s"><input type="date" name="updated" value="%s"><input name="notes" value="%s">'%(e(r['name']),options,e(r['currency']),r['cost'],r['value'],e(r['updated']),e(r['notes']))
        action='/investments/edit/'+str(ident); title='编辑投资估值'
    else:
        inputs='<input name="name" value="%s" required><input name="category" value="%s" required><input type="date" name="purchased" value="%s"><input type="number" step=".01" name="price" value="%s"><input type="number" step=".1" name="life" value="%s"><input type="number" step=".01" name="residual" value="%s"><input type="date" name="replacement" value="%s"><input type="number" step=".01" name="target" value="%s"><select name="status"><option %s>使用中</option><option %s>已出售</option><option %s>已报废</option></select>'%(e(r['name']),e(r['category']),e(r['purchased']),r['price'],r['life'],r['residual'],e(r['replacement']),r['target'],'selected' if r['status']=='使用中' else '', 'selected' if r['status']=='已出售' else '', 'selected' if r['status']=='已报废' else '')
        action='/fixed/edit/'+str(ident); title='编辑固定资产'
    body='<section class="panel"><div class="panel-head"><div><h2>%s</h2><p>更新信息后保存</p></div><a href="/%s">返回</a></div><form class="form-grid" method="post" action="%s">%s<button>保存修改</button></form></section>'%(title,'transactions' if table=='tx' else ('investments' if table=='investments' else 'fixed'),action,inputs)
    return page(title,body,'收支记录' if table=='tx' else ('投资资产' if table=='investments' else '固定资产'))

class Handler(BaseHTTPRequestHandler):
    def respond(self, content, status=200, mime='text/html; charset=utf-8', download=None):
        data=content.encode('utf-8') if isinstance(content,str) else content
        self.send_response(status); self.send_header('Content-Type',mime); self.send_header('Content-Length',str(len(data)))
        if download: self.send_header('Content-Disposition','attachment; filename="%s"'%download)
        self.end_headers(); self.wfile.write(data)
    def redirect(self, path):
        self.send_response(303); self.send_header('Location',path); self.end_headers()
    def read_post(self):
        size=int(self.headers.get('Content-Length','0')); raw=self.rfile.read(size)
        if self.headers.get('Content-Type','').startswith('multipart/form-data'):
            message=BytesParser(policy=default).parsebytes(('Content-Type: '+self.headers['Content-Type']+'\r\nMIME-Version: 1.0\r\n\r\n').encode()+raw)
            result={}
            for part in message.iter_parts():
                name=part.get_param('name',header='content-disposition')
                if name: result[name]=part.get_payload(decode=True)
            return result
        return fields(raw)
    def do_GET(self):
        path=urlparse(self.path)
        if path.path=='/': return self.respond(dashboard.render())
        if path.path=='/transactions': return self.respond(transactions.render())
        if path.path=='/investments': return self.respond(investments.render())
        if path.path=='/fixed': return self.respond(fixed_assets.render())
        if path.path=='/settings': return self.respond(settings.render())
        if path.path=='/settings/edit':
            qs=parse_qs(path.query); kind=qs.get('kind',[''])[0]; name=qs.get('name',[''])[0]
            body='<section class="panel"><h2>编辑分类</h2><form class="form-grid compact" method="post" action="/settings/edit"><input type="hidden" name="kind" value="%s"><input type="hidden" name="old_name" value="%s"><input name="name" value="%s" required><button>保存修改</button></form></section>'%(e(kind),e(name),e(name))
            return self.respond(page('编辑分类',body,'分类设置'))
        if path.path.startswith('/transactions/edit/'): return self.respond(edit_page('tx',int(path.path.rsplit('/',1)[1])))
        if path.path.startswith('/investments/edit/'): return self.respond(edit_page('investments',int(path.path.rsplit('/',1)[1])))
        if path.path.startswith('/fixed/edit/'): return self.respond(edit_page('fixed',int(path.path.rsplit('/',1)[1])))
        if path.path=='/static/style.css':
            from pathlib import Path
            return self.respond((Path(__file__).parent/'static/style.css').read_text(),mime='text/css; charset=utf-8')
        if path.path.startswith('/template/'):
            kind=path.path.rsplit('/',1)[1]
            content={
              'transactions.csv':'kind,day,amount,currency,category,account,description,necessary\n支出,2026-01-01,25.00,CNY,餐饮,银行卡,午餐,1\n',
              'investments.csv':'name,category,currency,cost,value,updated,notes\n宽基基金,基金,CNY,10000,10500,2026-01-31,月末估值\n',
              'fixed.csv':'name,category,purchased,price,life,residual,replacement,target,status\n笔记本电脑,电脑,2024-01-01,12000,5,2000,2028-12-01,15000,使用中\n'
            }.get(kind)
            if content is None: return self.respond('Not found',404,'text/plain')
            return self.respond(content,200,'text/csv; charset=utf-8',kind)
        if path.path=='/export':
            stream=io.StringIO(); writer=csv.writer(stream); writer.writerow(['kind','day','amount','currency','category','account','description','necessary'])
            for r in all_rows('SELECT kind,day,amount,currency,category,account,description,necessary FROM tx ORDER BY day'): writer.writerow(list(r))
            return self.respond('\ufeff'+stream.getvalue(),mime='text/csv; charset=utf-8',download='transactions.csv')
        return self.respond(page('未找到','<section class="panel">页面不存在</section>',''),404)
    def do_POST(self):
        path=urlparse(self.path).path; v=self.read_post()
        try:
            with connect() as d:
                if path=='/transactions':
                    d.execute('INSERT INTO tx(kind,day,amount,currency,category,account,description,necessary) VALUES(?,?,?,?,?,?,?,?)',(v['kind'],v['day'],float(v['amount']),v.get('currency','CNY'),v['category'],v.get('account',''),v.get('description',''),int('necessary' in v)))
                elif path.startswith('/transactions/edit/'):
                    d.execute('UPDATE tx SET kind=?,day=?,amount=?,currency=?,category=?,account=?,description=?,necessary=? WHERE id=?',(v['kind'],v['day'],float(v['amount']),v.get('currency','CNY'),v['category'],v.get('account',''),v.get('description',''),int('necessary' in v),int(path.rsplit('/',1)[1])))
                elif path=='/investments':
                    d.execute('INSERT INTO investments(name,category,currency,cost,value,updated,notes) VALUES(?,?,?,?,?,?,?)',(v['name'],v['category'],v.get('currency','CNY'),float(v['cost']),float(v['value']),v.get('updated',''),v.get('notes','')))
                elif path.startswith('/investments/edit/'):
                    d.execute('UPDATE investments SET name=?,category=?,currency=?,cost=?,value=?,updated=?,notes=? WHERE id=?',(v['name'],v['category'],v.get('currency','CNY'),float(v['cost']),float(v['value']),v['updated'],v.get('notes',''),int(path.rsplit('/',1)[1])))
                elif path=='/fixed':
                    d.execute('INSERT INTO fixed(name,category,purchased,price,life,residual,replacement,target,status) VALUES(?,?,?,?,?,?,?,?,?)',(v['name'],v['category'],v['purchased'],float(v['price']),max(.1,float(v['life'])),float(v.get('residual') or 0),v.get('replacement',''),float(v.get('target') or 0),v.get('status','使用中')))
                elif path.startswith('/fixed/edit/'):
                    d.execute('UPDATE fixed SET name=?,category=?,purchased=?,price=?,life=?,residual=?,replacement=?,target=?,status=? WHERE id=?',(v['name'],v['category'],v['purchased'],float(v['price']),max(.1,float(v['life'])),float(v.get('residual') or 0),v.get('replacement',''),float(v.get('target') or 0),v.get('status','使用中'),int(path.rsplit('/',1)[1])))
                elif path=='/settings':
                    d.execute('INSERT OR IGNORE INTO categories VALUES(?,?)',(v['kind'],v['name']))
                elif path=='/settings/edit':
                    d.execute('UPDATE categories SET name=? WHERE kind=? AND name=?',(v['name'],v['kind'],v['old_name']))
                elif path=='/settings/delete':
                    d.execute('DELETE FROM categories WHERE kind=? AND name=?',(v['kind'],v['old_name']))
                elif path.startswith('/transactions/delete/'):
                    d.execute('DELETE FROM tx WHERE id=?',(int(path.rsplit('/',1)[1]),))
                elif path.startswith('/investments/delete/'):
                    d.execute('DELETE FROM investments WHERE id=?',(int(path.rsplit('/',1)[1]),))
                elif path.startswith('/fixed/delete/'):
                    d.execute('DELETE FROM fixed WHERE id=?',(int(path.rsplit('/',1)[1]),))
                elif path=='/import/transactions':
                    raw=v.get('file',b'')
                    text=raw.decode('utf-8-sig')
                    reader=csv.DictReader(io.StringIO(text))
                    for row in reader:
                        d.execute('INSERT INTO tx(kind,day,amount,currency,category,account,description,necessary) VALUES(?,?,?,?,?,?,?,?)',(row['kind'],row['day'],float(row['amount']),row.get('currency') or 'CNY',row['category'],row.get('account',''),row.get('description',''),int(row.get('necessary') or 0)))
                elif path=='/import/investments':
                    reader=csv.DictReader(io.StringIO(v.get('file',b'').decode('utf-8-sig')))
                    for row in reader:
                        d.execute('INSERT INTO investments(name,category,currency,cost,value,updated,notes) VALUES(?,?,?,?,?,?,?)',(row['name'],row['category'],row.get('currency') or 'CNY',float(row['cost']),float(row['value']),row['updated'],row.get('notes','')))
                elif path=='/import/fixed':
                    reader=csv.DictReader(io.StringIO(v.get('file',b'').decode('utf-8-sig')))
                    for row in reader:
                        d.execute('INSERT INTO fixed(name,category,purchased,price,life,residual,replacement,target,status) VALUES(?,?,?,?,?,?,?,?,?)',(row['name'],row['category'],row['purchased'],float(row['price']),max(.1,float(row['life'])),float(row.get('residual') or 0),row.get('replacement',''),float(row.get('target') or 0),row.get('status') or '使用中'))
        except (ValueError, KeyError, UnicodeDecodeError, csv.Error, sqlite3.Error) as err:
            return self.respond(page('提交未完成','<section class="panel error">数据格式有误：%s</section><a href="javascript:history.back()">返回修改</a>'%e(err),''),400)
        dest='/transactions' if path.startswith('/transactions') or path=='/import/transactions' else ('/investments' if path.startswith('/investments') or path=='/import/investments' else ('/fixed' if path.startswith('/fixed') or path=='/import/fixed' else '/settings'))
        self.redirect(dest)
    def log_message(self,*args): pass

def run():
    init_db()
    print('木账已启动：http://127.0.0.1:8765')
    HTTPServer(('127.0.0.1',8765),Handler).serve_forever()
