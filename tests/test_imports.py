import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from finance_app import db, imports, records
from finance_app.imports import Request, preview, commit, REPLACE

LUNCH = '支出,2025-01-01,12.00,CNY,餐饮,现金,午餐,1'
BREAKFAST = '支出,2025-01-01,8.90,cny,餐饮,现金,早饭,是'
BUY = '股票A,CNY,2025-01-01,买入,100,10,1,'
SELL = '股票A,CNY,2025-01-02,卖出,70,12,0,'


def request(table, *lines, full=False, corrections=()):
    data = '\r\n'.join([','.join(records.FIELDS[table]), *lines]).encode('utf-8-sig')
    return Request(table, data, REPLACE if full else imports.APPEND, corrections)


class ImportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        change = patch.object(db, 'DATA', self.root / 'test.db')
        change.start()
        self.addCleanup(change.stop)
        db.init_db()

    def test_format_and_empty(self):
        for data in [b'', b'\xff', b'kind,name\n', b'kind,\x00name', b'kind,kind,name',
                     b'kind,unnamed', b'kind,name\n"not closed', b'x' * (imports.MAX_BYTES + 1)]:
            with self.subTest(data=data[:30]), self.assertRaises(records.Invalid):
                preview(Request('categories', data))
        for req in [Request('categories', b'', 'delete'), Request('bad', b'')]:
            with self.assertRaises(records.Invalid):
                preview(req)

    def test_errors_have_physical_lines_and_prevent_any_commit(self):
        report = preview(request('tx', LUNCH.replace('午餐', '"工作,\n午餐"'), '',
                                 LUNCH.replace('12.00', '1e1'), LUNCH.replace('2025-01-01', '20250101'),
                                 LUNCH + ',', LUNCH.replace('12.00', '0.001'), LUNCH.replace('CNY', '人民币')))
        self.assertEqual([r.line for r in report.rows if r.error], [5, 6, 7, 8, 9])
        self.assertEqual(report.rows[0].values['description'], '工作,\n午餐')
        with self.assertRaisesRegex(records.Invalid, '第 5 行'):
            commit(report)
        self.assertEqual(records.records('tx'), [])

    def test_file_and_database_dedup(self):
        report = preview(request('tx', LUNCH, LUNCH.replace('12.00', '12'), BREAKFAST))
        self.assertIn('第 2 行', report.rows[1].duplicate)
        self.assertFalse(records.records('tx'))
        report.rows[0].values['amount'] = 500
        self.assertEqual(commit(report), 2)
        self.assertEqual(records.records('tx')[1]['amount'], 12)
        again = preview(request('tx', BREAKFAST.replace('是', '1').replace('cny', 'CNY'), LUNCH))
        self.assertTrue(all('账本' in r.duplicate for r in again.rows))
        self.assertEqual(commit(again), 0)
        self.assertEqual(len(records.records('tx')), 2)

    def test_dropdown_correction_by_kind_and_recheck(self):
        invalid = LUNCH.replace('餐饮', '工资')
        report = preview(request('tx', invalid, LUNCH.replace('餐饮', '')))
        self.assertEqual(report.rows[0].unknown, ('支出', '工资'))
        self.assertNotIn('工资', report.categories['支出'])
        self.assertIn('工资', report.categories['收入'])
        self.assertIn('下拉', report.blocked)
        with self.assertRaises(records.Invalid):
            commit(report)
        wrong = preview(request('tx', invalid, corrections=(('支出', '工资', '奖金'),)))
        self.assertTrue(wrong.blocked)
        corrected = preview(request('tx', LUNCH, invalid, corrections=(('支出', '工资', '餐饮'),)))
        self.assertEqual(commit(corrected), 1)
        self.assertEqual(records.records('tx')[0]['category'], '餐饮')
        for table, row in [('trades', BUY.replace('买入', '交易')),
                           ('fixed', '相机,设备,2025-01-01,100,5,0,,0,遗失'), ('categories', '消费,饮料')]:
            self.assertIn('可选项', preview(request(table, row)).blocked)

    def test_replace_protection_backup_and_scope(self):
        commit(preview(request('tx', LUNCH, BREAKFAST)))
        before = records.records('tx')
        cats = records.records('categories')
        report = preview(request('tx', LUNCH, full=True))
        self.assertTrue(report.rows[0].matched)
        with self.assertRaisesRegex(records.Invalid, '确认'):
            commit(report)
        with self.assertRaisesRegex(records.Invalid, '文件内重复'):
            commit(preview(request('tx', LUNCH, LUNCH, full=True)), confirm_replace=True)
        self.assertEqual(records.records('tx'), before)
        self.assertFalse((self.root / 'backups').exists())
        self.assertEqual(commit(report, confirm_replace=True), 1)
        self.assertEqual(len(records.records('tx')), 1)
        self.assertEqual(records.records('categories'), cats)
        backup, = (self.root / 'backups').glob('tx-*.json')
        self.assertEqual(json.loads(backup.read_text())['rows'], before[::-1])
        self.assertEqual(backup.stat().st_mode & 0o077, 0)

    def test_concurrent_change_blocks_replace_and_append(self):
        commit(preview(request('tx', LUNCH)))
        report = preview(request('tx', BREAKFAST, full=True))
        old, = records.records('tx')
        records.save('tx', dict(old, amount=16), old)
        with self.assertRaisesRegex(records.Invalid, '变化'):
            commit(report, confirm_replace=True)
        self.assertEqual(records.records('tx')[0]['amount'], 16)
        report = preview(request('tx', BREAKFAST))
        records.save('categories', {'kind': '支出', 'name': '饮品'})
        with self.assertRaisesRegex(records.Invalid, '变化'):
            commit(report)
        self.assertEqual(len(records.records('tx')), 1)

    def test_rollback_after_delete_and_backup_failure(self):
        commit(preview(request('tx', LUNCH)))
        before = records.records('tx')
        report = preview(request('tx', BREAKFAST, full=True))
        with patch.object(imports.os, 'fsync', side_effect=OSError), self.assertRaises(records.Invalid):
            commit(report, confirm_replace=True)
        self.assertEqual(records.records('tx'), before)
        with patch.object(records, '_write', side_effect=sqlite3.IntegrityError), self.assertRaises(sqlite3.Error):
            commit(report, confirm_replace=True)
        self.assertEqual(records.records('tx'), before)

    def test_category_reference_protection(self):
        commit(preview(request('tx', LUNCH)))
        before = records.records('categories')
        with self.assertRaisesRegex(records.Invalid, '餐饮'):
            commit(preview(request('categories', '支出,摄影', full=True)), confirm_replace=True)
        self.assertEqual(before, records.records('categories'))
        commit(preview(request('categories', '支出,餐饮', '支出,摄影', full=True)), confirm_replace=True)
        self.assertEqual({r['name'] for r in records.records('categories')}, {'餐饮', '摄影'})
        self.assertEqual(records.records('tx')[0]['category'], '餐饮')

    def test_trade_history_uses_target_and_preserves_order(self):
        commit(preview(request('trades', BUY, SELL)))
        self.assertIn('超过持仓', preview(request('trades', SELL, full=True)).blocked)
        extra = SELL.replace('70', '40').replace('01-02', '01-01')
        self.assertIn('影响已有交易', preview(request('trades', extra)).blocked)
        self.assertIn('超过持仓', preview(request('trades', extra, BUY, full=True)).blocked)
        self.assertEqual(commit(preview(request('trades', BUY, extra, full=True)), confirm_replace=True), 2)
        self.assertEqual(records.records('trades')[0]['quantity'], '40')
        self.assertEqual(commit(preview(request('trades', BUY.replace('100', '100.000')))), 0)

    def test_full_replacement_of_assets_and_optional_dates(self):
        for table, raw in [('fixed', '相机,摄影,2025-01-01,100,5,0,,0,使用中'),
                           ('investments', '基金,指数,CNY,200,233,2025-02-01,')]:
            with self.subTest(table=table):
                commit(preview(request(table, raw)))
                self.assertEqual(commit(preview(request(table, raw))), 0)
                before = records.records(table)
                with self.assertRaises(records.Invalid):
                    commit(preview(request(table, raw, raw.replace('2025-', '0000-'), full=True)),
                           confirm_replace=True)
                self.assertEqual(records.records(table), before)
                new = '新' + raw
                self.assertEqual(commit(preview(request(table, new, full=True)), confirm_replace=True), 1)
                current, = records.records(table)
                self.assertEqual(current['name'], '新' + before[0]['name'])
