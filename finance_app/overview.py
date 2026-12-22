"""Dashboard and analysis pages use the same currency-specific figures."""
from urllib.parse import urlencode

from nicegui import ui

from .components.changes import live_report
from .components.grid import aggrid
from .components.holdings import holdings_panel
from .components.period import ReportPeriod
from .components.reports import breakdown, currency_select, metrics, money, percent, section, trend
from .layout import shell
from .investing.engine import dashboard_positions
from .investing.forms import auto_prices
from .portfolio import ZERO
from .records import records
from .statistics import cash_report, month_start, months_for


def dashboard():
    with shell('财务总览', '总览'):
        live_report({'tx', 'categories', 'inv_deals', 'investments'}, _dashboard, ReportPeriod(ranges=True))


def _dashboard(filters, period):
    rows = records('tx')
    months = period.months
    cutoff = period.cutoff
    assets = dashboard_positions(cutoff)
    auto_prices(assets, cutoff)
    window = months if len(months) > 1 else months_for('近12个月', month_start(months[-1]))
    scope = period.value if period.value in ('上月', '本月') else '所选期间'

    @ui.refreshable
    def report():
        code = currency.value
        filters['currency'] = code
        cash_link.props['href'] = '/transactions/analysis?' + urlencode(
            {'start': months[0], 'end': months[-1], 'code': code})
        investment_link.props['href'] = '/investments/analysis?' + urlencode({'start': months[-1], 'code': code})
        current = cash_report(rows, code, months)
        monthly = current['months'] if window == months else cash_report(rows, code, window)['months']
        holdings = [p for p in assets if p['currency'] == code]
        total = sum((p['value'] for p in holdings), ZERO)
        metrics((scope + '收入', money(current['income'])), (scope + '支出', money(current['expense'])),
                (scope + '结余', money(current['balance'])), ('储蓄率', percent(current['rate'])),
                ('投资市值', money(total)))
        ui.label(f'收支按账单日期汇总 · 投资市值按 {cutoff} 及之前的最近记录计算').classes('muted')
        with ui.element('div').classes('report-pair'):
            trend(f'收支趋势 · {window[0]} 至 {window[-1]}', monthly)
            trend('储蓄率趋势', monthly, True)
        with ui.element('div').classes('report-pair dashboard-assets'):
            breakdown(scope + '支出结构', current['expense_groups'], period)
            holdings_panel(holdings, code, period)
        with ui.card().classes('report-panel w-full'):
            section('最近记录 · ' + period.caption)
            selected = set(months)
            recent = [r for r in rows if r['currency'] == code and r['day'][:7] in selected][:8]
            aggrid(recent, [('day', '日期'), ('kind', '类型'), ('category', '分类'),
                            ('amount', '金额'), ('description', '描述')]).style(
                                f'height:{60 + 44 * max(2, len(recent))}px')

    with ui.row().classes('items-center'):
        codes = {r['currency'] for r in rows + assets}
        currency = currency_select(codes, report.refresh, filters.get('currency'))
        cash_link = ui.link('收支分析').classes('report-shortcut')
        ui.link('查看预算', '/budget').classes('report-shortcut')
        investment_link = ui.link('资产分析').classes('report-shortcut')
    report()
