from pathlib import Path
from contextlib import closing, contextmanager
from datetime import date
from decimal import Decimal
import sqlite3
import pymysql

from . import mysql_store

DATA = Path(__file__).resolve().parent.parent / "finance.db"
MYSQL_DATABASE = None
DATABASE_ERRORS = (sqlite3.Error, pymysql.MySQLError)
INTEGRITY_ERRORS = (sqlite3.IntegrityError, pymysql.IntegrityError)


def use_mysql(name):
    global MYSQL_DATABASE
    mysql_store.check_name(name)
    MYSQL_DATABASE = name


def storage_label():
    return f'MySQL · {MYSQL_DATABASE}' if MYSQL_DATABASE else '本地 SQLite 数据'


class Ledger:
    """Parameterized SQL shared by the two drivers, with stable app-facing types."""
    def __init__(self, cursor, mysql):
        self.cursor = cursor
        self.mysql = mysql
        self.pk = 'id' if mysql else 'rowid'

    def execute(self, sql, args=()):
        if self.mysql:
            sql = sql.replace('?', '%s')
        self.cursor.execute(sql, args)
        return self.cursor

    def rows(self, table, sql, args=()):
        cursor = self.execute(sql, args)
        fields = [col[0] for col in cursor.description]
        result = []
        for raw in cursor:
            row = dict(zip(fields, raw))
            for key, value in row.items():
                if isinstance(value, date):
                    row[key] = value.isoformat()
                elif isinstance(value, Decimal):
                    row[key] = format(value.normalize(), 'f') if table == 'trades' else float(value)
            if table == 'fixed' and row.get('replacement') is None:
                row['replacement'] = ''
            result.append(row)
        return result


@contextmanager
def session(*, write=False):
    mysql = MYSQL_DATABASE is not None
    connection = mysql_store.connect(MYSQL_DATABASE) if mysql else connect()
    with closing(connection), closing(connection.cursor()) as cursor:
        try:
            if write:
                if mysql:
                    # Range locks protect the holding check from concurrent sales.
                    cursor.execute('SET TRANSACTION ISOLATION LEVEL SERIALIZABLE')
                    connection.begin()
                else:
                    cursor.execute('BEGIN IMMEDIATE')
            yield Ledger(cursor, mysql)
            if write:
                connection.commit()
        except BaseException:
            connection.rollback()
            raise

def connect():
    if MYSQL_DATABASE is not None:
        raise RuntimeError('SQLite access is disabled in MySQL mode')
    conn = sqlite3.connect(DATA)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    from .investing.schema import upgrade
    _init_ledger()
    upgrade()


def _init_ledger():
    if MYSQL_DATABASE is not None:
        from .records import FIELDS
        with session() as db:
            for table, fields in FIELDS.items():
                db.execute(f'SELECT id, {", ".join(fields)} FROM {table} LIMIT 0')
            db.execute('SELECT id, currency, start_month, created_at, fingerprint, payload FROM budget_plans LIMIT 0')
        return
    with closing(connect()) as db, db:
        new_categories = not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='categories'"
        ).fetchone()
        db.executescript("""
        CREATE TABLE IF NOT EXISTS trades(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, currency TEXT NOT NULL,
            day TEXT NOT NULL, action TEXT NOT NULL, quantity TEXT NOT NULL,
            price TEXT NOT NULL, fee TEXT NOT NULL, notes TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS trade_history ON trades(name, currency, day, id);
        CREATE TABLE IF NOT EXISTS tx(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,day TEXT NOT NULL,amount REAL NOT NULL,currency TEXT NOT NULL,category TEXT NOT NULL,account TEXT,description TEXT,necessary INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS investments(id INTEGER PRIMARY KEY,name TEXT NOT NULL,category TEXT NOT NULL,currency TEXT NOT NULL,cost REAL NOT NULL,value REAL NOT NULL,updated TEXT NOT NULL,notes TEXT);
        CREATE TABLE IF NOT EXISTS fixed(id INTEGER PRIMARY KEY,name TEXT NOT NULL,category TEXT NOT NULL,purchased TEXT NOT NULL,price REAL NOT NULL,life REAL NOT NULL,residual REAL NOT NULL,replacement TEXT,target REAL,status TEXT NOT NULL DEFAULT '使用中');
        CREATE TABLE IF NOT EXISTS categories(kind TEXT NOT NULL,name TEXT NOT NULL,PRIMARY KEY(kind,name));
        CREATE TABLE IF NOT EXISTS budget_plans(
            id INTEGER PRIMARY KEY, currency TEXT NOT NULL, start_month TEXT NOT NULL,
            created_at TEXT NOT NULL, fingerprint TEXT NOT NULL, payload TEXT NOT NULL,
            UNIQUE(currency, start_month, fingerprint)
        );
        """)
        if not new_categories:
            return
        db.executemany("INSERT OR IGNORE INTO categories VALUES(?,?)",
            [('支出',x) for x in '餐饮 住房 交通 购物 娱乐 医疗 教育 旅游 生活缴费 其他'.split()] +
            [('收入',x) for x in '工资 奖金 投资收入 利息 租金 其他收入'.split()])

def all_rows(sql, args=()):
    with closing(connect()) as db: return db.execute(sql,args).fetchall()

def scalar(sql, args=()):
    result=all_rows(sql,args)
    return (result[0][0] or 0) if result else 0
