"""Registration only. UI is created inside each page's client context."""

from nicegui import ui

from . import analysis_views as analyses
from .budget_view import budget_page
from .components.changes import live_report
from .components.grid import data_page
from .components.period import ReportPeriod
from .components.reports import navigation
from .investing import settings as preferences
from .investing import views
from .layout import shell
from .overview import dashboard


def tabs(path, active=False):
    navigation([("明细记录", path), ("统计分析", path + "/analysis")], path + "/analysis" if active else path)


ui.page("/")(dashboard)


@ui.page("/budget")
def budget_forecast():
    with shell("预算预测", "预算预测"):
        budget_page()


@ui.page("/transactions")
def transactions():
    with shell("收支记录", "收支记录"):
        tabs("/transactions")

        period = ReportPeriod("全部时间", ranges=True)
        live_report({"tx"}, analyses.cash_summary, period)
        data_page(
            "tx",
            [
                ("day", "日期"),
                ("kind", "类型"),
                ("category", "分类"),
                ("amount", "金额"),
                ("currency", "币种"),
                ("account", "账户"),
                ("description", "描述"),
            ],
            "transactions.csv",
            period,
        )


@ui.page("/transactions/analysis")
def cash_analysis(start: str = "", end: str = "", code: str = ""):
    with shell("收支记录", "收支记录"):
        tabs("/transactions", True)
        live_report(
            {"tx", "categories"},
            analyses.cash_analysis,
            ReportPeriod("近12个月", ranges=True, analysis=True, start=start, end=end),
            currency=code,
        )


@ui.page("/investments")
def investments():
    with shell("投资资产", "投资资产"):
        views.page("")


@ui.page("/investments/trades")
def trades():
    with shell("投资资产", "投资资产"):
        views.page("trades")


@ui.page("/investments/analysis")
def investment_analysis(start: str = "", code: str = ""):
    with shell("投资资产", "投资资产"):
        views.page("analysis", start, code)


@ui.page("/investments/valuations")
def valuations(start: str = ""):
    with shell("投资资产", "投资资产"):
        views.page("valuations", start)


@ui.page("/investments/legacy")
def historical_valuations():
    with shell("历史整笔估值", "投资资产"):
        views.page("legacy")


@ui.page("/settings/investing")
def investing_settings():
    with shell("系统设置", "系统设置"):
        preferences.settings()


@ui.page("/settings/securities")
def securities():
    with shell("系统设置", "系统设置"):
        preferences.settings(True)


@ui.page("/settings/data")
def manage_data():
    with shell("系统设置", "系统设置"):
        preferences.data_page()


@ui.page("/fixed")
def fixed_assets():
    with shell("固定资产", "固定资产"):
        tabs("/fixed")
        data_page(
            "fixed",
            [
                ("name", "资产"),
                ("category", "类别"),
                ("purchased", "购买日期"),
                ("price", "购入价"),
                ("life", "使用年限"),
                ("residual", "残值"),
                ("replacement", "预计更新"),
                ("target", "替代预算"),
                ("status", "状态"),
            ],
            "fixed.csv",
        )


@ui.page("/settings")
def settings():
    with shell("系统设置", "系统设置"):
        preferences.nav("/settings")
        data_page(
            "categories", [("kind", "类型"), ("name", "分类名称"), ("enabled", "状态")], "categories.csv"
        )


@ui.page("/fixed/analysis")
def fixed_analysis():
    with shell("固定资产", "固定资产"):
        tabs("/fixed", True)
        live_report({"fixed"}, analyses.fixed_analysis, ReportPeriod())


@ui.page("/settings/analysis")
def category_analysis():
    with shell("系统设置", "系统设置"):
        preferences.nav("/settings/analysis")
        live_report({"tx", "categories"}, analyses.category_analysis, ReportPeriod("全部时间", ranges=True))
