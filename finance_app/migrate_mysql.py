"""One-way, verified initial transfer. Never merge into an occupied database."""
from contextlib import closing
from datetime import date, datetime
from decimal import Decimal
import sqlite3

from . import db, mysql_store
from .investing.schema import TABLES as INVEST_TABLES
from .records import FIELDS, _check_history


def backup(path):
    folder = path.parent / 'backups'
    folder.mkdir(mode=0o700, exist_ok=True)
    target = folder / datetime.now().strftime('finance-%Y%m%d-%H%M%S-%f.sqlite3')
    target.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as source, \
            closing(sqlite3.connect(target)) as copy:
        source.backup(copy)
        if copy.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise RuntimeError('SQLite 备份完整性检查失败')
    return target


def read_source(source):
    tables = {r[0] for r in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    result = {}
    for table in mysql_store.TABLES:
        if table == 'trades' and table not in tables:
            result[table] = []
            continue
        fields = ', '.join(FIELDS[table])
        result[table] = source.execute(
            f'SELECT rowid, {fields} FROM {table} ORDER BY rowid'
        ).fetchall()
    return result


def normalize(table, row):
    values = [row[0]]
    for key, value in zip(FIELDS[table], row[1:], strict=True):
        if key == 'replacement' and value == '':
            value = None
        if isinstance(value, date):
            value = value.isoformat()
        if key in ('quantity', 'amount', 'price', 'fee', 'cost', 'value', 'target', 'life', 'residual'):
            value = Decimal(str(value))
        values.append(value)
    return tuple(values)


def verify(connection, rows):
    with connection.cursor() as cursor:
        for table, expected in rows.items():
            cursor.execute(f'SELECT id, {", ".join(FIELDS[table])} FROM {table} ORDER BY id')
            actual = cursor.fetchall()
            if len(actual) != len(expected) or any(
                normalize(table, a) != normalize(table, b) for a, b in zip(actual, expected)
            ):
                raise RuntimeError(f'{table} 数据不符，已停止，不覆盖已有数据')


def transfer(connection, rows):
    """Insert all tables in a single transaction, or verify an identical rerun."""
    with connection.cursor() as cursor:
        connection.begin()
        try:
            for table in mysql_store.TABLES:
                cursor.execute(f'SELECT id FROM {table} LIMIT 1 FOR UPDATE')
                if cursor.fetchone():
                    verify(connection, rows)
                    connection.rollback()
                    return
            for table, items in rows.items():
                if items:
                    columns = ', '.join(('id', *FIELDS[table]))
                    marks = ', '.join(['%s'] * (1+len(FIELDS[table])))
                    cursor.executemany(f'INSERT INTO {table} ({columns}) VALUES ({marks})',
                                       [normalize(table, row) for row in items])
            _check_history(db.Ledger(cursor, True), {(r[1], r[2]) for r in rows['trades']})
            verify(connection, rows)
            connection.commit()
        except BaseException:
            connection.rollback()
            raise


def migrate():
    name = mysql_store.PRODUCTION
    with closing(sqlite3.connect(db.DATA.as_uri() + '?mode=rw', uri=True)) as lock:
        lock.execute('BEGIN IMMEDIATE')
        path = backup(db.DATA)
        print('SQLite backup', path, flush=True)
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as source:
            rows = read_source(source)
        with mysql_store.connect() as admin, admin.cursor() as cursor:
            cursor.execute('SELECT SCHEMA_NAME FROM information_schema.SCHEMATA '
                           'WHERE LOWER(SCHEMA_NAME)=LOWER(%s)', (name,))
            existing = cursor.fetchone()
            if not existing:
                mysql_store.create_database(admin, name)
            elif existing[0] != name:
                raise RuntimeError('存在大小写不同的同名库，已停止')
        with mysql_store.connect(name) as connection, connection.cursor() as cursor:
            cursor.execute('SHOW TABLES')
            found = {row[0] for row in cursor.fetchall()}
            if found and found - {'budget_plans'} - INVEST_TABLES.keys() != set(mysql_store.TABLES):
                raise RuntimeError('FM 已有不同结构的表，已停止')
            if not found:
                mysql_store.create_tables(connection)
            transfer(connection, rows)
            if found and 'budget_plans' not in found:
                mysql_store.create_budget_table(connection)
        with mysql_store.connect(name) as independent:
            verify(independent, rows)
        print('Verified', name, {t: len(r) for t, r in rows.items()})


if __name__ == '__main__':
    migrate()
