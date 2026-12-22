"""The analysis routes re-read the same ledger as the editable detail grids."""
from decimal import Decimal

from nicegui import ui

from . import portfolio, statistics as stats
from .components.reports import (
    breakdown, cash_metrics, currency_select, metrics, money, percent, report_grid, section, trend,
)
from .records import records


def cash_summary(_filters, period):
    rows = records('tx')
    months = period.months
    codes = sorted({r['currency'] for r in rows}, key=lambda c: (c != 'CNY', c)) or ['CNY']
    for code in codes:
        result = stats.cash_report(rows, code, months)
        count = sum(m['count'] for m in result['months'])
        ui.label(f'{code} · {period.caption} · {count} 笔 · 表格列筛选不影响汇总').classes('muted')
        cash_metrics(result)


def cash_analysis(filters, period):
    rows = records('tx')
    period.update_years(rows)
    months = period.months

    @ui.refreshable
    def report():
        filters['currency'] = currency.value
        result = stats.cash_report(rows, currency.value, months)
        if months is None:
            span = '全部时间（仅列有记录的月份）'
        else:
            span = months[0] if len(months) == 1 else f'{months[0]} 至 {months[-1]}'
        ui.label(f'{span} · {currency.value} · 无收入月份不计算储蓄率').classes('muted')
        cash_metrics(result)
        if len(result['months']) > 1:
            with ui.element('div').classes('report-pair'):
                trend('收支趋势', result['months'])
                trend('储蓄率趋势', result['months'], True)
        with ui.element('div').classes('report-pair'):
            breakdown('收入来源', result['income_groups'], period)
            breakdown('支出分类', result['expense_groups'], period)
        essential = result['essential']
        ui.label(f'必要支出 {money(essential)} · 其他支出 {money(result["expense"]-essential)}'
                 f' · 必要支出占比 {percent(portfolio.ratio(essential, result["expense"]))}').classes('stat-note')
        section('月度对比')
        report_grid(result['months'][::-1], [('month','月份'), ('count','笔数'), ('income','收入'),
                                            ('expense','支出'), ('balance','结余'), ('rate','储蓄率')])

    currency = currency_select([r['currency'] for r in rows], report.refresh, filters.get('currency'))
    report()


def fixed_analysis(_filters, period):
    cutoff = period.cutoff
    entries = stats.fixed_report(records('fixed'), cutoff)
    ui.label(f'截至 {cutoff} · 仅统计当时已购入、目前标为使用中的资产。未记录出售或报废日期，无法还原历史状态。').classes('muted')
    def total(key):
        return sum(row[key] or 0 for row in entries)
    metrics(('使用中', f'{len(entries)} 件'), ('购入总额', money(total('price'))),
            ('账面价值', money(total('book'))), ('建议月储备', money(total('reserve'))))
    ui.label('人民币 · 按使用年限直线折旧，最低保留残值。更新预算扣除残值后按剩余月份分摊，'
             '当月或逾期按一个月计，未设日期不计月储备。').classes('muted')
    section('折旧与更新计划')
    report_grid(entries, [('name','资产'), ('category','分类'), ('price','购入价'), ('book','账面价值'),
                          ('replacement','预计更新'), ('gap','更新缺口'), ('reserve','建议月储备')])


def category_analysis(filters, period):
    categories = records('categories')
    rows = records('tx')
    months = period.months
    selected = set(months) if months else None

    @ui.refreshable
    def report():
        filters['currency'] = currency.value
        entries = {(c['kind'], c['name']): dict(kind=c['kind'], name=c['name'], count=0,
                                                 amount=portfolio.ZERO, last='—') for c in categories}
        for row in rows:
            if row['currency'] != currency.value or (selected and row['day'][:7] not in selected):
                continue
            kind, name = row['kind'], row['category']
            item = entries.setdefault((kind, name), dict(kind=kind, name=name, count=0,
                                                          amount=portfolio.ZERO, last='—'))
            item['count'] += 1
            item['amount'] += Decimal(str(row['amount']))
            if item['count'] == 1:
                item['last'] = row['day']
        items = list(entries.values())
        metrics(('已配置分类', len(categories)), ('有记录的分类', sum(bool(r['count']) for r in items)),
                ('未使用分类', sum(not r['count'] for r in items)), ('关联收支', sum(r['count'] for r in items)))
        section('分类使用情况 · ' + period.caption)
        report_grid(sorted(items, key=lambda r: -r['count']), [('kind','类型'), ('name','分类'),
                    ('count','笔数'), ('amount','累计金额'), ('last','最近记录')])
        result = stats.cash_report(rows, currency.value, months)
        with ui.element('div').classes('report-pair'):
            breakdown('收入来源', result['income_groups'], period)
            breakdown('支出分类', result['expense_groups'], period)
    currency = currency_select([r['currency'] for r in rows], report.refresh, filters.get('currency'))
    report()
