"""Start a disposable ledger and run tests/browser.cjs against that process only."""
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def serve(database, port, token):
    from finance_app import db
    if database.startswith('FM_test_'):
        db.use_mysql(database)
        # Keep replacement backups in the test harness' temporary directory.
        db.DATA = Path(os.environ['LEDGER_TEST_DIRECTORY']) / 'test.db'
    else:
        db.DATA = Path(database)
    db.init_db()
    from finance_app.nicegui_app import ui
    from nicegui import app

    @app.get('/test-instance')
    def instance():
        return token

    ui.run(host='127.0.0.1', port=int(port), reload=False, show=False)


def run_test(mysql_name=None):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    base = f'http://127.0.0.1:{port}'
    token = secrets.token_hex(16)
    with tempfile.TemporaryDirectory() as tmp:
        server = subprocess.Popen([sys.executable, __file__, mysql_name or str(Path(tmp) / 'test.db'),
                                   str(port), token], cwd=ROOT, env={**os.environ, 'LEDGER_TEST_DIRECTORY': tmp})
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError('Test server failed to start')
                try:
                    with urlopen(base + '/test-instance', timeout=1) as response:
                        if response.read().decode() != f'"{token}"':
                            raise RuntimeError('Unexpected server')
                    break
                except OSError:
                    time.sleep(0.1)
            else:
                raise TimeoutError('Test server startup timed out')
            subprocess.run(['node', 'tests/browser.cjs'], cwd=ROOT, check=True, timeout=120,
                           env={**os.environ, 'LEDGER_TEST_URL': base, 'LEDGER_TEST_TOKEN': token})
        finally:
            server.terminate()
            server.wait(timeout=10)


def run_mysql():
    """Exercise only a new, randomly named schema owned by this run."""
    from finance_app import db, imports, mysql_store, records
    from finance_app.migrate_mysql import read_source, transfer
    from contextlib import closing

    name = 'FM_test_' + secrets.token_hex(12)
    with mysql_store.connect() as admin:
        mysql_store.create_database(admin, name)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                db.DATA = Path(tmp) / 'seed.db'
                db.init_db()
                with closing(db.connect()) as source:
                    seed = read_source(source)
                with mysql_store.connect(name) as target:
                    mysql_store.create_tables(target)
                    transfer(target, seed)
                    transfer(target, seed)
            db.use_mysql(name)
            db.init_db()
            tx = dict(kind='支出', category='餐饮', currency='CNY', amount='12.34', day='2025-01-01')
            records.save('tx', tx)
            original = next(r for r in records.records('categories') if r['name'] == '餐饮')
            records.save('categories', dict(original, name='用餐'), original)
            changed = dict(original, name='用餐')
            assert records.records('tx')[0]['category'] == '用餐'
            try:
                records.delete('categories', [changed])
            except records.Invalid:
                pass
            else:
                raise AssertionError('Referenced category deleted')
            records.save('categories', original, changed)
            # Referenced categories survive a replacement with no FK suspension.
            old_categories = records.records('categories')
            missing = imports.Request('categories', 'kind,name\n收入,工资'.encode(), imports.REPLACE)
            assert '餐饮' in imports.preview(missing).blocked
            with tempfile.TemporaryDirectory() as tmp:
                db.DATA = Path(tmp) / 'test.db'
                file = 'kind,name\n' + '\n'.join(f"{r['kind']},{r['name']}" for r in old_categories)
                for body in [file + '\n支出,临时', file]:
                    report = imports.preview(imports.Request('categories', body.encode(), imports.REPLACE))
                    imports.commit(report, confirm_replace=True)
                assert records.records('categories') == old_categories
                assert records.records('tx')[0]['category'] == '餐饮'
                assert len(list(Path(tmp, 'backups').glob('categories-*.json'))) == 2
            records.delete('tx', records.records('tx'))
            trade = dict(name='测试', day='2025-01-01', action='买入', quantity='0.123456',
                         price='1.000001', fee='0.01', currency='CNY')
            records.save('trades', trade)
            try:
                records.save('trades', dict(trade, action='卖出', quantity='1'))
            except records.Invalid:
                pass
            else:
                raise AssertionError('Oversell accepted')
            row, = records.records('trades')
            assert row['price'] == trade['price'] and row['quantity'] == trade['quantity']
            records.delete('trades', [row])
            print('MySQL migration, FK, decimal precision and rollback passed', flush=True)
            run_test(name)
        finally:
            with admin.cursor() as cursor:
                cursor.execute(f'DROP DATABASE `{name}`')


if __name__ == '__main__':
    if len(sys.argv) == 1:
        run_test()
    elif sys.argv[1:] == ['--mysql']:
        run_mysql()
    else:
        serve(*sys.argv[1:])
