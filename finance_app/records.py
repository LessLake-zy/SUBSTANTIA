"""Shared validation and atomic writes for dialogs and CSV imports."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from .db import INTEGRITY_ERRORS, session

FIELDS = {
    'trades': ('name', 'currency', 'day', 'action', 'quantity', 'price', 'fee', 'notes'),
    'tx': ('kind', 'day', 'amount', 'currency', 'category', 'account', 'description', 'necessary'),
    'investments': ('name', 'category', 'currency', 'cost', 'value', 'updated', 'notes'),
    'fixed': ('name', 'category', 'purchased', 'price', 'life', 'residual', 'replacement', 'target', 'status'),
    'categories': ('kind', 'name'),
}
ORDER = {'tx': 'day DESC', 'trades': 'day DESC', 'investments': 'updated DESC', 'fixed': 'purchased DESC',
         'categories': 'kind, name'}
KINDS = ['支出', '收入']
STATES = ['使用中', '已出售', '已报废']
ACTIONS = ['买入', '卖出', '更新市价', '分红', '手续费']


class Invalid(ValueError):
    def __init__(self, field, message):
        self.field = field
        super().__init__(message)


ACTIVE_CATEGORIES = ('SELECT kind,name FROM categories c WHERE NOT EXISTS '
                     '(SELECT 1 FROM category_disabled d WHERE d.kind=c.kind AND d.name=c.name)')


def records(table):
    order = ORDER[table]
    with session() as db:
        if table=='categories':
            return db.rows(table, f"SELECT c.{db.pk} AS id,c.kind,c.name, "
                           "CASE WHEN d.name IS NULL THEN '启用' ELSE '停用' END AS enabled "
                           "FROM categories c LEFT JOIN category_disabled d ON c.kind=d.kind AND c.name=d.name "
                           "ORDER BY c.kind,c.name")
        return db.rows(table, f'SELECT {db.pk} AS id, {", ".join(FIELDS[table])} '
                              f'FROM {table} ORDER BY {order}, id DESC')


def validate(table, values):
    data = {k: str(values.get(k) if values.get(k) is not None else '').strip() for k in FIELDS[table]}
    for key, label in [('name', '名称'), ('category', '分类')]:
        if key in data and not data[key]:
            raise Invalid(key, f'请填写{label}')
        if len(data.get(key, '')) > 191:
            raise Invalid(key, f'{label}不能超过 191 个字符')
    if len(data.get('account', '')) > 255:
        raise Invalid('account', '账户名不能超过 255 个字符')
    for key in ('notes', 'description'):
        if len(data.get(key, '').encode()) > 65535:
            raise Invalid(key, '备注或描述过长')
    if 'kind' in data and data['kind'] not in KINDS:
        raise Invalid('kind', '请选择收入或支出')
    if 'currency' in data:
        data['currency'] = data['currency'].upper()
        if not re.fullmatch('[A-Z]{3}', data['currency']):
            raise Invalid('currency', '请填写三位币种代码，如 CNY')
    for key in ('day', 'purchased', 'replacement', 'updated'):
        if key not in data or (key == 'replacement' and not data[key]):
            continue
        try:
            parsed = date.fromisoformat(data[key])
            if parsed.year < 1000:
                raise ValueError
            data[key] = parsed.isoformat()
        except ValueError:
            raise Invalid(key, '请填写有效日期，如 2026-12-01') from None

    def number(key, label, *, positive=False, optional=False, places=2):
        try:
            value = Decimal(data[key] or ('0' if optional else ''))
        except InvalidOperation:
            raise Invalid(key, f'请填写{label}') from None
        if not value.is_finite() or value >= 10**13:
            raise Invalid(key, f'请检查{label}是否超出有效范围')
        if positive and value <= 0:
            raise Invalid(key, f'{label}必须大于 0')
        if value < 0:
            raise Invalid(key, f'{label}不能为负数')
        if value != value.quantize(Decimal(1).scaleb(-places)):
            raise Invalid(key, f'{label}最多保留{places}位小数')
        data[key] = format(value.normalize(), 'f') if table == 'trades' else float(value)

    if table == 'tx':
        number('amount', '金额', positive=True)
        flag = data['necessary'].lower()
        if flag not in ('', '0', '1', 'true', 'false', '是', '否'):
            raise Invalid('necessary', '必要支出请填写 1 或 0')
        data['necessary'] = int(data['kind'] == '支出' and flag in ('1', 'true', '是'))
    elif table == 'trades':
        action = data['action']
        if action not in ACTIONS:
            raise Invalid('action', '请选择有效的交易类型')
        if data['day'] > date.today().isoformat():
            raise Invalid('day', '交易日期不能晚于今天')
        deal = action in ('买入', '卖出')
        number('quantity', '数量', positive=deal, optional=not deal, places=6)
        number('price', '单价或总额', positive=action != '更新市价', places=6)
        number('fee', '交易费用', optional=True)
        if not deal and (Decimal(data['quantity']) or Decimal(data['fee'])):
            raise Invalid('action', '仅买卖交易可填写数量与附加费用')
        if deal and Decimal(data['quantity']) * Decimal(data['price']) >= 10**13:
            raise Invalid('price', '请检查成交金额是否超出有效范围')
    elif table == 'investments':
        number('cost', '持仓成本')
        number('value', '当前市值')
    elif table == 'fixed':
        number('price', '购入价格', positive=True)
        number('life', '使用年限', positive=True)
        number('residual', '残值', optional=True)
        number('target', '替代预算', optional=True)
        if data['residual'] > data['price']:
            raise Invalid('residual', '残值不能超过购入价格')
        if data['replacement'] and data['replacement'] < data['purchased']:
            raise Invalid('replacement', '更新日期不能早于购买日期')
        if data['status'] not in STATES:
            raise Invalid('status', '请选择有效的资产状态')
    return data


def _current(db, table, original):
    rows = db.rows(table, f'SELECT * FROM {table} WHERE {db.pk}=?', (original['id'],))
    if not rows or any(rows[0][k] != original[k] for k in FIELDS[table]):
        raise Invalid(None, '记录已被修改或删除，请刷新后重试')


def _category_change(db, old, new=None):
    pair = old['kind'], old['name']
    db.execute('DELETE FROM category_disabled WHERE kind=? AND name=?',pair)
    if db.execute('SELECT 1 FROM tx WHERE kind=? AND category=? LIMIT 1', pair).fetchone():
        if not new or new['kind'] != old['kind']:
            raise Invalid(None, f'“{old["name"]}”已有收支记录，请先调整关联记录再删除或更改类型')
        if not db.mysql:  # MySQL enforces ON UPDATE CASCADE.
            db.execute('UPDATE tx SET category=? WHERE kind=? AND category=?', (new['name'], *pair))


def _write(db, table, data, original=None):
    if table == 'fixed' and not data['replacement']:
        data = dict(data, replacement=None)
    if table == 'tx':
        pair = (data['kind'], data['category'])
        if not db.execute('SELECT 1 FROM categories WHERE kind=? AND name=?', pair).fetchone():
            raise Invalid('category', '该收支分类不存在，请先在分类设置中添加')
        if (not original or (original['kind'],original['category'])!=pair) and db.execute(
            'SELECT 1 FROM category_disabled WHERE kind=? AND name=?',pair).fetchone():
            raise Invalid('category','该分类已停用，请重新选择')
    if original is not None:
        _current(db, table, original)
        if table == 'categories':
            _category_change(db, original, data)
        assignments = ', '.join(f'{key}=?' for key in data)
        sql = f'UPDATE {table} SET {assignments} WHERE {db.pk}=?'
        args = (*data.values(), original['id'])
    else:
        marks = ', '.join('?' for _ in data)
        sql = f'INSERT INTO {table} ({", ".join(data)}) VALUES ({marks})'
        args = tuple(data.values())
    try:
        db.execute(sql, args)
    except INTEGRITY_ERRORS:
        if table == 'categories':
            raise Invalid('name', '该类型下已有同名分类') from None
        raise


def check_history(name, history):
    """Check a chronological stream of (day, action, quantity, source line)."""
    balance = Decimal(0)
    bought = False
    for day, action, units, line in history:
        if action == '买入':
            balance += Decimal(units)
            bought = True
        elif action == '卖出':
            balance -= Decimal(units)
            if balance < 0:
                yield line, Invalid('quantity', f'{name} 在 {day} 的卖出数量超过持仓')
        elif not bought or (action == '更新市价' and not balance):
            yield line, Invalid('day', f'{name} 在 {day} 没有对应持仓，请检查买入记录')


def _check_history(db, assets):
    for name, currency in assets:
        history = db.execute(
            'SELECT day, action, quantity, NULL FROM trades WHERE name=? AND currency=? ORDER BY day,id',
            (name, currency),
        )
        for _, problem in check_history(name, history):
            raise problem


def save(table, values, original=None):
    data = validate(table, values)
    with session(write=True) as db:
        _write(db, table, data, original)
        if table=='categories' and values.get('enabled',(original or {}).get('enabled','启用')) in (False,'停用'):
            db.execute('INSERT INTO category_disabled(kind,name) VALUES(?,?)',(data['kind'],data['name']))
        if table == 'trades':
            _check_history(db, {(r['name'], r['currency']) for r in (data, original) if r})


def delete(table, originals):
    if table not in FIELDS or not originals:
        raise Invalid(None, '请先勾选记录')
    with session(write=True) as db:
        for row in originals:
            _current(db, table, row)
            if table == 'categories':
                _category_change(db, row)
            db.execute(f'DELETE FROM {table} WHERE {db.pk}=?', (row['id'],))
        if table == 'trades':
            _check_history(db, {(r['name'], r['currency']) for r in originals})


def import_csv(table, content):
    """Append for non-UI callers, with the same validation and deduplication."""
    from .imports import append_csv
    return append_csv(table, content)
