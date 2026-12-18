import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from finance_app import db, portfolio, records, statistics


class PortfolioTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        database = patch.object(db, 'DATA', Path(tmp.name) / 'test.db')
        database.start()
        self.addCleanup(database.stop)
        db.init_db()

    def trade(self, day, quantity, price, action='买入', fee=0, currency='CNY'):
        records.save('trades', dict(name='股票A', day=day, quantity=quantity, price=price,
                                    action=action, fee=fee, currency=currency))

    def test_split_purchases(self):
        self.trade('2025-03-01', 300, 12)
        self.trade('2025-01-01', 100, 10)
        self.trade('2026-01-01', 0, 15, '更新市价')
        p, = portfolio.positions()
        self.assertEqual((p['units'], p['invested'], p['average'], p['value'], p['profit']),
                         (400, 4600, Decimal('11.5'), 6000, 1400))
        self.assertAlmostEqual(p['roi'], 1400/4600)
        self.assertAlmostEqual(p['annual'], .3551962986)
        self.assertAlmostEqual(1000*(1+p['annual']) + 3600*(1+p['annual'])**(306/365), 6000)
        self.assertFalse(records.records('tx'))

    def test_dashboard_year_return_and_remaining_cost(self):
        self.trade('2024-12-10', 10, 8)
        self.trade('2024-12-31', 0, 10, '更新市价')
        self.trade('2025-02-01', 10, 12, fee=2)
        self.trade('2025-03-01', 5, 15, '卖出', fee=1)
        self.trade('2025-04-01', 0, 4, '分红')
        self.trade('2025-04-02', 0, 2, '手续费')
        self.trade('2025-05-01', 0, 14, '更新市价')
        self.trade('2025-06-01', 15, 13, '卖出')
        p, = portfolio.dashboard_positions(date(2025, 5, 31))
        self.assertEqual((p['value'], p['cost'], p['profit']), (210, Decimal('151.5'), 84))
        self.assertAlmostEqual(p['roi'], 84/202)
        self.assertAlmostEqual(p['ytd'], 64/222)
        self.assertFalse(portfolio.dashboard_positions(date(2025, 6, 1)))
        self.assertEqual(len(portfolio.positions(date(2025, 6, 1))), 1)

    def test_dashboard_new_investment_currency_and_missing_quotes(self):
        self.trade('2025-01-01', 10, 10)
        self.trade('2025-01-01', 2, 5, currency='USD')
        self.trade('2025-02-01', 0, 7, '更新市价')
        cny, usd = portfolio.dashboard_positions(date(2025, 2, 1))
        self.assertAlmostEqual(cny['ytd'], -.3)
        self.assertEqual(usd['ytd'], 0)
        self.assertTrue(all(p['ytd'] is None for p in portfolio.dashboard_positions(date(2026, 1, 1))))

    def test_dashboard_valuation_only_and_cost_changes(self):
        base = dict(name='基金A', currency='CNY', cost=500, category='基金')
        for day, cost, value in [('2024-12-31',500,600), ('2025-03-01',500,660),
                                 ('2025-04-01',600,700), ('2025-05-01',500,600)]:
            records.save('investments', dict(base, updated=day, cost=cost, value=value))
        self.assertIsNone(portfolio.dashboard_positions(date(2024, 12, 31))[0]['ytd'])
        item, = portfolio.dashboard_positions(date(2025, 3, 31))
        self.assertAlmostEqual(item['ytd'], .1)
        self.assertAlmostEqual(item['roi'], .32)
        self.assertIsNone(portfolio.dashboard_positions(date(2025, 5, 31))[0]['ytd'])

    def test_dashboard_zero_opening_value(self):
        self.trade('2024-12-01', 1, 10)
        self.trade('2024-12-31', 0, 0, '更新市价')
        self.trade('2025-01-05', 0, 10, '更新市价')
        item, = portfolio.dashboard_positions(date(2025, 1, 5))
        self.assertIsNone(item['ytd'])

    def test_reference_xirr_and_edge_cases(self):
        # Published Microsoft Excel XIRR example.
        flows = [('2008-01-01',-10000), ('2008-03-01',2750), ('2008-10-30',4250),
                 ('2009-02-15',3250), ('2009-04-01',2750)]
        self.assertAlmostEqual(portfolio.xirr(flows), .373362535)
        self.assertIsNone(portfolio.xirr([('2025-01-01',-100), ('2025-01-01',150)]))
        self.assertIsNone(portfolio.xirr([('2025-01-01',-100), ('2026-01-01',0)]))
        self.assertAlmostEqual(portfolio.xirr([('2025-01-01',-100), ('2026-01-01',70)]), -.3)

    def test_snapshots_and_currency(self):
        initial = dict(name='股票A', currency='CNY', cost=100, category='股票', value=120)
        records.save('investments', dict(initial, updated='2025-05-01'))
        records.save('investments', dict(initial, updated='2025-02-01', value=102))
        p, = portfolio.positions()
        self.assertEqual(p['roi'], .2)
        self.assertIsNone(p['annual'])
        self.trade('2025-01-01', 10, 10)
        self.trade('2025-01-01', 1, 10, currency='USD')
        cny, usd = portfolio.positions()
        self.assertEqual((cny['value'], usd['value']), (120,10))
        self.assertEqual(cny['price'], 12)
        self.trade('2025-06-01', 2, 20)
        self.assertEqual(portfolio.positions()[0]['value'], 240)

    def test_as_of_excludes_later_prices_and_sales_but_keeps_prior_units(self):
        self.trade('2024-12-31', 10, 5)
        self.trade('2025-01-15', 2, 6)
        snapshot = dict(name='股票A', currency='CNY', cost=62, category='股票')
        records.save('investments', dict(snapshot, updated='2025-01-31', value=96))
        records.save('investments', dict(snapshot, updated='2025-02-01', value=108))
        self.trade('2025-02-28', 12, 11, '卖出')
        self.assertFalse(portfolio.positions(date(2024, 12, 30)))
        first, = portfolio.positions(date(2024, 12, 31))
        self.assertEqual((first['units'], first['value']), (10, 50))
        jan, = portfolio.positions(date(2025, 1, 31))
        self.assertEqual((jan['units'], jan['invested'], jan['value'], jan['profit']), (12, 62, 96, 34))
        self.assertEqual(portfolio.positions(date(2025, 2, 28))[0]['units'], 0)

    def test_fees_partial_sale_and_close(self):
        self.trade('2025-01-01',10,10,fee=2)
        self.trade('2025-02-01',0,3,'分红')
        self.trade('2025-03-01',5,14,'卖出',1)
        self.trade('2025-04-01',0,2,'手续费')
        p, = portfolio.positions()
        self.assertEqual((p['cost'],p['realized'],p['floating'],p['profit']), (51,19,19,38))
        self.assertIsNone(p['annual'])
        self.trade('2026-01-01',5,12,'卖出')
        p, = portfolio.positions()
        self.assertEqual((p['cost'],p['units'],p['profit']), (0,0,28))
        self.assertGreater(p['annual'], 0)

    def test_history_validation_on_all_mutations(self):
        self.trade('2025-01-01',10,1)
        self.trade('2025-02-01',8,2,'卖出')
        sale, buy = records.records('trades')
        with self.assertRaises(records.Invalid):
            self.trade('2025-03-01',3,1,'卖出')
        with self.assertRaises(records.Invalid):
            records.save('trades', dict(buy, quantity=7), buy)
        with self.assertRaises(records.Invalid):
            records.delete('trades', [buy])
        self.assertEqual(records.records('trades'), [sale,buy])
        records.delete('trades', [buy,sale])
        self.assertFalse(portfolio.positions())

    def test_import_fractional_and_rollback(self):
        header = ','.join(records.FIELDS['trades'])+'\n'
        lines = '股票A,CNY,2025-01-01,买入,0.123456,1.001,0,\n'
        bad = '股票A,CNY,2025-01-02,卖出,1,1,0,\n'
        with self.assertRaises(records.Invalid):
            records.import_csv('trades', (header + lines + bad).encode())
        self.assertFalse(portfolio.positions())
        records.import_csv('trades', (header + lines).encode())
        self.assertEqual(portfolio.positions()[0]['cost'], Decimal('0.123579456'))

    def test_upgrade_keeps_prior_valuations(self):
        records.save('investments', dict(name='A', currency='CNY', category='股票',
                                         cost=100, value=115, updated='2025-02-01'))
        before = records.records('investments')
        with db.connect() as connection:
            connection.execute('DROP TABLE trades')
        db.init_db()
        db.init_db()
        self.assertEqual(records.records('investments'), before)
        self.assertEqual(records.records('trades'), [])
        self.assertIsNone(portfolio.positions()[0]['annual'])

    def test_pool_dated_cash_flows_only_with_common_marks(self):
        self.trade('2025-01-01', 10, 10)
        self.trade('2026-01-01', 0, 12, '更新市价')
        for day, action, qty, price in [('2025-01-01','买入',30,10), ('2026-01-01','更新市价',0,10)]:
            records.save('trades', dict(name='股票B', currency='CNY', day=day, action=action,
                                        quantity=qty, price=price))
        pooled = portfolio.summarize(portfolio.positions())
        self.assertAlmostEqual(pooled['roi'], .05)
        self.assertAlmostEqual(pooled['annual'], .05)
        self.trade('2026-01-02', 0, 13, '更新市价')
        self.assertIsNone(portfolio.summarize(portfolio.positions())['annual'])


class StatisticsTest(unittest.TestCase):
    def test_period_boundaries(self):
        today = date(2026, 1, 6)
        self.assertEqual(statistics.months_for('上月', today), ['2025-12'])
        self.assertEqual(statistics.months_for('2025-12~2026-01', today), ['2025-12', '2026-01'])
        self.assertEqual(statistics.months_for('2024-02', today), ['2024-02'])
        self.assertEqual(statistics.as_of('2024-02', today), date(2024, 2, 29))
        self.assertEqual(statistics.as_of('2026-01', today), today)
        self.assertIsNone(statistics.months_for('全部时间', today))
        for invalid in ['2026-01~2025-12', '2025-13', '2025-2', '2025-00', '']:
            with self.assertRaises(ValueError):
                statistics.months_for(invalid, today)

    def test_prior_month_uses_bill_day_and_only_matching_currency(self):
        tx = dict(day='2025-12-31', kind='支出', currency='CNY', amount=28, category='餐饮', necessary=1)
        rows = [tx, dict(tx, day='2026-01-01', category='购物'), dict(tx, currency='USD'),
                dict(tx, day='2025-12-01', kind='收入', category='工资', amount=100)]
        months = statistics.months_for('上月', date(2026, 1, 6))
        result = statistics.cash_report(rows, 'CNY', months)
        self.assertEqual((result['balance'],result['rate'],result['essential']), (72, .72, 28))
        self.assertEqual([r['category'] for r in result['expense_groups']], ['餐饮'])
        self.assertEqual(statistics.cash_report(rows,'CNY',['2025-11'])['months'][0]['count'], 0)

    def test_all_time_cash_includes_old_imports_without_mixing_currencies(self):
        historical = dict(kind='支出', category='餐饮', day='2020-01-01', currency='CNY',
                          amount=25, necessary=1)
        current = dict(historical, day='2026-12-01', kind='收入', amount=100, category='工资')
        rows = [current, dict(current, currency='USD', amount=55), historical]
        totals = statistics.cash_report(rows, 'CNY')
        self.assertEqual((totals['income'], totals['expense'], totals['balance']), (100, 25, 75))
        self.assertEqual(totals['rate'], .75)
        self.assertEqual([m['month'] for m in totals['months']], ['2020-01', '2026-12'])
        self.assertEqual(statistics.cash_report(rows, 'CNY', ['2026-12'])['balance'], 100)
        self.assertEqual(statistics.cash_report(rows, 'USD')['balance'], 55)
        self.assertIsNone(statistics.cash_report([], 'CNY')['rate'])

    def test_cash_totals(self):
        months = statistics.months_for('近3个月', date(2026,2,1))
        self.assertEqual(months, ['2025-12','2026-01','2026-02'])
        tx = dict(kind='支出', category='交通', day='2026-01-12', currency='CNY',
                  amount=30, necessary=1)
        rows = [tx, dict(tx, currency='USD'), dict(tx, day='2025-03-01'),
                dict(tx, kind='收入', amount=100, day='2026-02-01')]
        result = statistics.cash_report(rows, 'CNY', months)
        self.assertEqual((result['income'],result['expense'],result['essential']), (100,30,30))
        self.assertAlmostEqual(result['rate'], .7)
        self.assertIsNone(result['months'][1]['rate'])
        self.assertEqual(result['expense_groups'][0]['share'], 1)

    def test_fixed_depreciation(self):
        row = dict(name='电脑', category='数码', purchased='2025-01-01', price=15000,
                   residual=3000, target=18000, life=5, replacement='2030-01-01', status='使用中')
        data = [row, dict(row, status='已出售')]
        first, = statistics.fixed_report(data, date(2025,1,1))
        self.assertEqual(first['reserve'], 250)
        self.assertEqual(statistics.fixed_report(data,date(2026,1,1))[0]['book'],12600)
        self.assertEqual(statistics.fixed_report(data,date(2031,1,1))[0]['book'],3000)
