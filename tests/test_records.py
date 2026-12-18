from codecs import BOM_UTF8
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from finance_app import db, records as store


class RecordTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        db_path = patch.object(db, 'DATA', Path(directory.name) / 'ledger.sqlite')
        db_path.start()
        self.addCleanup(db_path.stop)
        db.init_db()
        self.tx = dict(kind='支出', day='2026-12-17', amount='9.90', currency='cny',
                       category='餐饮', necessary=True)

    def test_crud_all_tables(self):
        for table, row, change in [
            ('tx', self.tx, {'description': '午餐'}),
            ('investments', dict(name='基金', category='指数', currency='CNY', cost=12,
                                 value=16, updated='2026-12-17'), {'value': 15}),
            ('fixed', dict(name='相机', category='数码', purchased='2025-06-12', price=300,
                           life=5, status='使用中'), {'residual': 30}),
            ('categories', dict(name='摄影', kind='支出'), {'name': '胶片'}),
        ]:
            with self.subTest(table=table):
                before = store.records(table)
                store.save(table, row)
                original = next(r for r in store.records(table) if r not in before)
                store.save(table, {**original, **change}, original)
                updated = next(r for r in store.records(table) if r['id'] == original['id'])
                self.assertTrue(change.items() <= updated.items())
                store.delete(table, [updated])
                self.assertEqual(store.records(table), before)

    def test_invalid_transaction_rejected(self):
        for key, bad in [('day', '2026-02-29'), ('amount', 'NaN'), ('amount', '1.001'),
                         ('amount', '1e100'), ('amount', 0), ('amount', '-1'), ('kind', '其他'),
                         ('currency', '元'), ('category', '  '), ('necessary', '2')]:
            with self.subTest(key=key, bad=bad), self.assertRaises(store.Invalid):
                store.save('tx', {**self.tx, key: bad})
        self.assertFalse(store.records('tx'))

    def test_income_and_currency(self):
        store.save('tx', dict(self.tx, kind='收入', category='工资'))
        row, = store.records('tx')
        self.assertEqual((row['currency'], row['necessary']), ('CNY', 0))

    def test_fixed_constraints(self):
        fixed = dict(name='汽车', category='车', purchased='2026-01-01', price=1200,
                     life=5, status='使用中')
        for change in [dict(life=0), dict(residual=1201), dict(replacement='2025-11-30')]:
            with self.assertRaises(store.Invalid):
                store.save('fixed', dict(fixed, **change))

    def test_category_rename_and_rollback(self):
        store.save('tx', self.tx)
        cats = {r['name']: r for r in store.records('categories')}
        with self.assertRaises(store.Invalid):
            store.delete('categories', [cats['医疗'], cats['餐饮']])
        self.assertIn(cats['医疗'], store.records('categories'))
        with self.assertRaises(store.Invalid):
            store.save('categories', dict(kind='支出', name='医疗'), cats['餐饮'])
        self.assertEqual(store.records('tx')[0]['category'], '餐饮')
        store.save('categories', dict(kind='支出', name='饭费'), cats['餐饮'])
        db.init_db()
        self.assertEqual(store.records('tx')[0]['category'], '饭费')
        self.assertNotIn('餐饮', [r['name'] for r in store.records('categories')])

    def test_deleted_defaults_stay_deleted(self):
        store.delete('categories', store.records('categories'))
        db.init_db()
        self.assertFalse(store.records('categories'))

    def test_stale_selection_aborts_whole_write(self):
        for _ in range(2):
            store.save('tx', self.tx)
        first, second = store.records('tx')
        store.save('tx', dict(self.tx, amount=100), second)
        with self.assertRaises(store.Invalid):
            store.delete('tx', [first, second])
        self.assertEqual(len(store.records('tx')), 2)
        with self.assertRaises(store.Invalid):
            store.save('tx', self.tx, second)

    def test_csv_templates_and_atomicity(self):
        templates = Path(__file__).resolve().parents[1] / 'templates'
        for table, name in [('tx', 'transactions'), ('investments', 'investments'),
                            ('fixed', 'fixed'), ('categories', 'categories'), ('trades', 'trades')]:
            content = (templates / f'{name}.csv').read_bytes()
            self.assertTrue(content.startswith(BOM_UTF8), name)
            self.assertEqual(store.import_csv(table, content), 3 if table == 'trades' else 1)
        with self.assertRaisesRegex(store.Invalid, '第 3 行'):
            store.import_csv('tx', (templates / 'transactions.csv').read_bytes().rstrip()
                             + b'\ninvalid,2026-01-01,11,CNY,cat,,,1\n')
        self.assertEqual(len(store.records('tx')), 1)

    def test_legacy_csv_without_bom(self):
        raw = 'kind,day,amount,currency,category,account,description,necessary\n支出,2026-01-01,25,CNY,餐饮,银行卡,午餐,1'
        self.assertEqual(store.import_csv('tx', raw.encode('utf-8')), 1)
        self.assertEqual(store.records('tx')[0]['description'], '午餐')
