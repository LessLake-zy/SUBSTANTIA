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


def portfolio_metrics(items):
    result = portfolio.summarize(items)
    metrics(('持仓市值', money(result['value'])), ('累计投入', money(result['invested'])),
            ('总收益', money(result['profit'])), ('累计收益率', percent(result['roi'])),
            ('年化收益率 · XIRR', percent(result['annual'])))


def investment_analysis(filters, period):
    cutoff = period.cutoff
    positions = portfolio.positions(cutoff)
    trades = records('trades')
    if cutoff:
        ui.label(f'持仓和收益累计至 {cutoff}，包括此前买入的资产。交易明细仅列所选月份。').classes('muted')
        trades = [r for r in trades if r['day'][:7] == cutoff.isoformat()[:7] and r['day'] <= cutoff.isoformat()]

    def available():
        return [p for p in positions if p['currency'] == currency.value]

    def options():
        return {0: '全部资产', **{i: p['name'] for i, p in enumerate(available(), 1)}}

    def switch_currency():
        asset.set_options(options(), value=0)
        report.refresh()

    @ui.refreshable
    def report():
        items = available()
        if asset.value:
            items = [items[asset.value-1]]
        filters.update(currency=currency.value, asset=items[0]['name'] if asset.value else None)
        if not items:
            ui.label('截至所选时间暂无持仓或估值记录' if cutoff else '请先在交易流水登记买入，或在估值记录填写资产总市值。').classes('stat-note')
            return
        portfolio_metrics(items)
        section('持仓与回报 · ' + currency.value)
        summary = [{k: v for k, v in p.items() if k != 'flows'} for p in items]
        report_grid(summary, [('name','资产'), ('units','持有数量'), ('average','平均成本'),
                              ('price','最新单价'), ('value','市值'), ('profit','总收益'),
                              ('roi','累计收益率'), ('annual','年化 XIRR')])
        for p in items:
            ui.label(f"{p['name']} · {p['day']} · {p['source']} · 买入 {p['purchases']} 笔"
                     f" · 累计收益率 {percent(p['roi'])} · 年化 {percent(p['annual'])}").classes('stat-note')
        section('成本与盈亏明细')
        report_grid(summary, [('name','资产'), ('invested','累计投入'), ('cost','持仓成本'),
                              ('realized','已实现净收益'), ('floating','浮动盈亏'), ('profit','总收益')])
        ui.label('总收益含分红并扣除费用，累计收益率按累计买入投入计算。仅有估值时按快照成本计算。'
                 '年化按各笔实际现金流及期末市值计算。缺少交易、估值早于末笔流水、日期不足、'
                 '组合持仓估值日不一致或无法求解时显示 —。').classes('muted')
        names = {p['name'] for p in items}
        selected = [portfolio.trade_view(r) for r in trades
                    if r['currency'] == currency.value and r['name'] in names]
        if cutoff and not selected:
            ui.label('所选月份暂无交易流水').classes('muted')
        if selected:
            section('相关交易流水')
            report_grid(selected, [(k,v) for k,v in TRADE_COLUMNS if k != 'currency'])


    with ui.row().classes('items-center'):
        currency = currency_select([p['currency'] for p in positions], switch_currency, filters.get('currency'))
        selected = next((i for i, p in enumerate(available(), 1)
                         if filters.get('currency') == currency.value and filters.get('asset') == p['name']), 0)
        asset = ui.select(options(), value=selected, label='资产', on_change=report.refresh
                          ).props('outlined dense').classes('stat-select')
    report()


TRADE_COLUMNS = [('day','日期'), ('name','资产'), ('action','类型'), ('currency','币种'),
                 ('quantity','数量'), ('price','单价/总额'), ('net','净现金流'), ('fee','费用'), ('notes','备注')]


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
