"""Read-only CSV previews and transactional, server-validated imports."""
import csv
import hashlib
import io
import json
import os
import re
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import db, records
from .records import FIELDS, Invalid

MAX_BYTES = 5_000_000
APPEND, REPLACE = 'append', 'replace'
NUMBERS = {'amount', 'cost', 'value', 'price', 'life', 'residual', 'target', 'quantity', 'fee'}
DATES = {'day', 'updated', 'purchased', 'replacement'}
LABELS = dict(code='证券代码',feed='行情源',state='状态',confirmed='确认日',nav_day='净值日',settled='交割日',kind='收支类型', day='交易日期', amount='金额', currency='币种', category='分类',
              account='账户', description='描述', necessary='必要支出', name='名称', action='交易类型',
              quantity='数量', price='价格', fee='费用', notes='备注', cost='持仓成本', value='市值',
              updated='估值日期', purchased='购买日期', life='使用年限', residual='残值',
              replacement='更新日期', target='替代预算', status='使用状态')


@dataclass(frozen=True)
class Request:
    table: str
    content: bytes
    mode: str = APPEND
    # (kind, original category, replacement) chosen in this upload only.
    corrections: tuple[tuple[str, str, str], ...] = ()


@dataclass
class Row:
    line: int
    values: dict
    error: str = ''
    duplicate: str = ''
    matched: bool = False
    unknown: tuple[str, str] | None = None
    corrected: str = ''

    @property
    def status(self):
        if self.error:
            return '错误'
        if self.duplicate:
            return '跳过'
        return '已有' if self.matched else '新增'


@dataclass
class Preview:
    request: Request
    revision: bytes
    existing: int
    rows: list[Row]
    categories: dict[str, list[str]]
    problem: str = ''

    @property
    def accepted(self):
        return [r for r in self.rows if not r.error and not r.duplicate]

    @property
    def blocked(self):
        first = next((r for r in self.rows if r.error), None)
        if first:
            return f'第 {first.line} 行 · {first.error}'
        return self.problem


def _parse(content, fields):
    if len(content) > MAX_BYTES:
        raise Invalid(None, 'CSV 文件不能超过 5 MB')
    try:
        text = content.decode('utf-8-sig')
    except UnicodeError as exc:
        raise Invalid(None, '文件编码有误，请另存为 CSV UTF-8 后重新上传') from exc
    if '\0' in text:
        raise Invalid(None, '文件包含无效字符，请使用 UTF-8 编码的 CSV')
    reader = csv.reader(io.StringIO(text, newline=''), strict=True)
    try:
        header = next(reader, [])
        if sorted(header) != sorted(fields):
            missing = [f for f in fields if f not in header]
            extra = [f for f in header if f not in fields]
            details = []
            if missing:
                details.append('缺少 ' + '、'.join(missing))
            if extra:
                details.append('多出 ' + '、'.join(extra)[:80])
            if len(set(header)) < len(header):
                details.append('列名重复')
            raise Invalid(None, '列名与模板不一致，请使用本页模板 · ' + '，'.join(details))
        while True:
            line = reader.line_num + 1
            cells = next(reader, None)
            if cells is None:
                break
            if not cells:
                continue
            row = Row(line, dict(zip(header, (s.strip() for s in cells))))
            if len(cells) != len(header):
                row.error = f'应有 {len(header)} 列，实际 {len(cells)} 列，请检查逗号和引号'
            yield row
    except csv.Error as exc:
        raise Invalid(None, f'第 {reader.line_num} 行附近 CSV 格式错误，请检查引号和字段长度') from exc


def _validate(row, table, categories, fixes):
    data = row.values
    for key, value in data.items():
        if key in DATES and value and not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
            raise Invalid(key, '请使用 YYYY-MM-DD 格式')
        if key in NUMBERS and value and not re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)', value):
            raise Invalid(key, '请填写普通数字，不含千位分隔符或货币符号')
    if table == 'tx' and data['kind'] in records.KINDS:
        pair = data['kind'], data['category']
        options = categories[pair[0]]
        if pair[1] not in options:
            if fixes.get(pair) not in options:
                row.unknown = pair
                raise Invalid('category', f'“{pair[1][:40] or "空白"}”不在{pair[0]}分类下拉选项中，请修改')
            data['category'] = fixes[pair]
            row.corrected = f'已将“{pair[1][:40] or "空白"}”改为“{data["category"]}”'
    for key, options in [('kind', records.KINDS), ('action', records.ACTIONS), ('status', records.STATES)]:
        if key in data and data[key] not in options:
            raise Invalid(key, '不在可选项中，请改为' + '、'.join(options))
    row.values = records.validate(table, data)


def _key(table, data):
    return tuple('' if data[k] is None else data[k] for k in FIELDS[table])


def _history(preview, old):
    # Stable day sort preserves database id order followed by same-day file order.
    streams = defaultdict(list)
    def add(data, line):
        streams[data['name'], data['currency']].append(
            (data['day'], data['action'], data['quantity'], line))
    if preview.request.mode == APPEND:
        for data in old:
            add(data, None)
    pending = {r.line: r for r in preview.accepted}
    for line, row in pending.items():
        add(row.values, line)
    for (name, _), history in streams.items():
        if not any(entry[3] for entry in history):
            continue
        history.sort(key=lambda entry: entry[0])
        for line, exc in records.check_history(name, history):
            if line is None:
                preview.problem = f'导入将影响已有交易 · {exc}'
            else:
                pending[line].error = str(exc)


def _inspect(conn, request):
    if request.table=='inv_deals':
        from .investing.exchange import inspect
        return inspect(conn,request)
    table = request.table
    if table not in FIELDS or request.mode not in (APPEND, REPLACE):
        raise Invalid(None, '导入模块或导入模式无效')
    rows = list(_parse(request.content, FIELDS[table]))
    if not rows:
        raise Invalid(None, '文件中没有数据行')
    old = conn.rows(table, f'SELECT {conn.pk} AS id, {", ".join(FIELDS[table])} '
                           f'FROM {table} ORDER BY {conn.pk}')
    categories = {kind: [] for kind in records.KINDS}
    used = []
    full = request.mode == REPLACE
    if table == 'tx':
        for kind, name in conn.execute(records.ACTIVE_CATEGORIES+' ORDER BY kind,name'):
            categories[kind].append(name)
    if table == 'categories' and full:
        used = [(kind, name) for kind, name in conn.execute(
            'SELECT DISTINCT kind, category FROM tx ORDER BY kind, category')]
    revision = hashlib.sha256(json.dumps([old, categories, used], ensure_ascii=False).encode()).digest()
    result = Preview(request, revision, len(old), rows, categories)
    known = {_key(table, r) for r in old}
    seen = {}
    fixes = {(kind, name): new for kind, name, new in request.corrections}
    for row in rows:
        if row.error:
            continue
        try:
            _validate(row, table, categories, fixes)
        except Invalid as exc:
            row.error = f'{LABELS.get(exc.field, "记录")} · {exc}'
            continue
        key = _key(table, row.values)
        if key in seen:
            issue = f'文件内重复，与第 {seen[key]} 行相同'
            if full:
                row.error = issue + '，请去重后再全量导入'
            else:
                row.duplicate = issue
        else:
            seen[key] = row.line
            if key in known:
                if full:
                    row.matched = True
                else:
                    row.duplicate = '账本中已存在相同记录'
    if table == 'trades':
        _history(result, old)
    if table == 'categories' and full:
        missing = [f'{kind} / {name}' for kind, name in used if (kind, name) not in seen]
        if missing:
            result.problem = '以下分类仍有关联收支，请保留在文件中 · ' + '、'.join(missing[:5])
    return result, old


def preview(request):
    with db.session() as conn:
        result, _ = _inspect(conn, request)
        return result


def _backup(table, old):
    """Keep an owner-only snapshot including IDs and any legitimate duplicate rows."""
    folder = db.DATA.parent / 'backups'
    temp = None
    try:
        folder.mkdir(mode=0o700, exist_ok=True)
        prefix = f'{table}-{datetime.now():%Y%m%d-%H%M%S}-'
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=folder, prefix=prefix,
                                         suffix='.tmp', delete=False) as f:
            temp = Path(f.name)
            json.dump({'table': table, 'rows': old}, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        temp.rename(temp.with_suffix('.json'))
    except OSError as exc:
        if temp:
            temp.unlink(missing_ok=True)
        raise Invalid(None, '无法保存替换前备份，已停止导入，请检查磁盘空间及权限') from exc


def _apply(conn, request, expected=None):
    if request.table=='inv_deals':
        from .investing.exchange import apply
        return apply(conn,request,expected)
    result, old = _inspect(conn, request)
    if expected is not None and result.revision != expected:
        raise Invalid(None, '预览后账本或分类已变化，请重新校验并确认')
    if result.blocked:
        raise Invalid(None, result.blocked)
    table = request.table
    full = request.mode == REPLACE
    if full and old:
        _backup(table, old)
        if table == 'categories':
            # Retain matching categories so foreign keys never point to a deleted row.
            keep = {_key(table, r.values) for r in result.rows}
            for data in old:
                if _key(table, data) not in keep:
                    records._category_change(conn,data)
                    conn.execute(f'DELETE FROM categories WHERE {conn.pk}=?', (data['id'],))
        else:
            conn.execute(f'DELETE FROM {table}')
    accepted = result.accepted
    for row in accepted:
        if table == 'categories' and row.matched:
            continue
        try:
            records._write(conn, table, row.values)
        except Invalid as exc:
            raise Invalid(None, f'第 {row.line} 行 · {exc}') from exc
    from .investing.market import log
    log(conn,0,'数据导入',f'{table} · {len(accepted)} 条 · '+('全量' if full else '批量'))
    return len(accepted)


def commit(result, *, confirm_replace=False):
    if result.request.mode == REPLACE and confirm_replace is not True:
        raise Invalid(None, '请先确认全量替换当前模块')
    with db.session(write=True) as conn:
        return _apply(conn, result.request, result.revision)


def append_csv(table, content):
    with db.session(write=True) as conn:
        return _apply(conn, Request(table, content))
