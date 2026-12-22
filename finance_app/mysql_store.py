"""Local MySQL transport. No DDL or source ledger access on normal connections."""
import configparser
import os
import re
from pathlib import Path

import pymysql

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / '.mysql.local.cnf'
SCHEMA = Path(__file__).with_name('schema.mysql.sql')
PRODUCTION = 'FM'
TABLES = ('categories', 'tx', 'investments', 'trades', 'fixed')


def check_name(name):
    if name != PRODUCTION and not re.fullmatch(r'FM_test_[0-9a-f]{24}', name):
        raise ValueError('数据库名无效')


def connect(name=None):
    if name is not None:
        check_name(name)
    if os.name == 'posix' and CONFIG.stat().st_mode & 0o077:
        raise PermissionError('请将 .mysql.local.cnf 文件权限设为 600')
    config = configparser.ConfigParser(interpolation=None)
    with CONFIG.open(encoding='utf-8') as stream:
        config.read_file(stream)
    client = config['client']
    return pymysql.connect(
        unix_socket=client['socket'], user=client['user'], password=client['password'],
        database=name, charset='utf8mb4', autocommit=False, connect_timeout=5,
        read_timeout=20, write_timeout=20,
        sql_mode='STRICT_ALL_TABLES,NO_ZERO_DATE,NO_ZERO_IN_DATE,NO_ENGINE_SUBSTITUTION',
        init_command='SET SESSION innodb_lock_wait_timeout = 5',
    )


def create_database(admin, name):
    check_name(name)
    with admin.cursor() as cursor:
        cursor.execute(f'CREATE DATABASE `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin')


def create_tables(connection):
    with connection.cursor() as cursor:
        for statement in SCHEMA.read_text(encoding='utf-8').split(';'):
            if statement.strip():
                cursor.execute(statement)
    create_budget_table(connection)


def create_budget_table(connection):
    with connection.cursor() as cursor:
        cursor.execute(SCHEMA.with_name('budget.mysql.sql').read_text(encoding='utf-8'))
