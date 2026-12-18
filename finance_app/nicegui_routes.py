"""Registration only. UI is created inside each page's client context."""
from nicegui import ui

from . import analysis_views as analyses
from . import portfolio
from .components.changes import live_report, watch
from .components.grid import data_page
from .components.period import ReportPeriod
from .components.reports import navigation
from .layout import shell
from .overview import dashboard

INVEST = [('持仓收益', '/investments/analysis'), ('交易流水', '/investments/trades'),
          ('估值记录', '/investments')]


def tabs(path, active=False):
    navigation([('明细记录', path), ('统计分析', path + '/analysis')],
               path + '/analysis' if active else path)

ui.page('/')(dashboard)


@ui.page('/transactions')
def transactions():
    with shell('收支记录', '收支记录'):
        tabs('/transactions')

        period = ReportPeriod('全部时间', ranges=True)
        live_report({'tx'}, analyses.cash_summary, period)
        data_page('tx', [('day', '日期'), ('kind', '类型'), ('category', '分类'),
                         ('amount', '金额'), ('currency', '币种'), ('account', '账户'),
                         ('description', '描述')], 'transactions.csv', period)


@ui.page('/transactions/analysis')
def cash_analysis(start: str = '', end: str = '', code: str = ''):
    with shell('收支记录', '收支记录'):
        tabs('/transactions', True)
        live_report({'tx', 'categories'}, analyses.cash_analysis,
                    ReportPeriod('近12个月', ranges=True, analysis=True, start=start, end=end), currency=code)


def investment_summary():
    period = ReportPeriod('全部时间')

    @ui.refreshable
    def render():
        items = portfolio.positions(period.cutoff)
        if period.cutoff:
            ui.label(f'持仓与收益累计至 {period.cutoff}，下表仅列所选月的记录。').classes('muted')
        if not items:
            ui.label('截至所选时间暂无持仓或估值记录').classes('muted')
        for code in sorted({p['currency'] for p in items}):
            ui.label(f'{code} · 含所有已登记资产，按各自最近估值或成交价估算').classes('muted')
            analyses.portfolio_metrics([p for p in items if p['currency'] == code])
    render()
    watch({'investments', 'trades'}, render.refresh)
    period.changed.subscribe(render.refresh, expect_args=False)
    return period


@ui.page('/investments/trades')
def trades():
    with shell('投资资产', '投资资产'):
        navigation(INVEST, '/investments/trades')
        period = investment_summary()
        ui.label('每次买卖单独记一笔。选择“更新市价”可录入最新单价，持仓收益会自动重算。').classes('muted')
        data_page('trades', analyses.TRADE_COLUMNS, 'trades.csv', period)


@ui.page('/investments/analysis')
def investment_analysis(start: str = '', code: str = ''):
    with shell('投资资产', '投资资产'):
        navigation(INVEST, '/investments/analysis')
        live_report({'investments', 'trades'}, analyses.investment_analysis,
                    ReportPeriod('全部时间', start=start), currency=code)


@ui.page('/investments')
def investments():
    with shell('投资资产', '投资资产'):
        navigation(INVEST, '/investments')
        period = investment_summary()
        ui.label('在这里登记整笔持仓的总市值。分批买入请到“交易流水”，年化收益见“持仓收益”。').classes('muted')
        data_page('investments', [('name', '资产'), ('category', '类别'), ('currency', '币种'),
                                  ('cost', '成本'), ('value', '市值'), ('updated', '估值日期'),
                                  ('notes', '备注')], 'investments.csv', period)


@ui.page('/fixed')
def fixed_assets():
    with shell('固定资产', '固定资产'):
        tabs('/fixed')
        data_page('fixed', [('name', '资产'), ('category', '类别'), ('purchased', '购买日期'),
                            ('price', '购入价'), ('life', '使用年限'), ('residual', '残值'),
                            ('replacement', '预计更新'), ('target', '替代预算'), ('status', '状态')],
                  'fixed.csv')


@ui.page('/settings')
def settings():
    with shell('分类设置', '分类设置'):
        tabs('/settings')
        data_page('categories', [('kind', '类型'), ('name', '分类名称')], 'categories.csv')


@ui.page('/fixed/analysis')
def fixed_analysis():
    with shell('固定资产', '固定资产'):
        tabs('/fixed', True)
        live_report({'fixed'}, analyses.fixed_analysis, ReportPeriod())


@ui.page('/settings/analysis')
def category_analysis():
    with shell('分类设置', '分类设置'):
        tabs('/settings', True)
        live_report({'tx', 'categories'}, analyses.category_analysis, ReportPeriod('全部时间', ranges=True))
