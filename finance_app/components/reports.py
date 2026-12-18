"""Shared report presentation for the ledger and dashboard."""
from decimal import Decimal

from nicegui import ui

from .grid import aggrid

GREEN = '#35785e'
GOLD = '#cc9357'


def money(value):
    return f'{value:,.2f}' if value is not None else '—'


def percent(value):
    if value is None:
        return '—'
    if abs(value) > 1e5:
        return f'{value*100:.2e}%'
    return f'{value:.2%}'


def metrics(*pairs):
    with ui.element('div').classes('stat-strip'):
        for label, number in pairs:
            with ui.element('div').classes('stat-cell'):
                ui.label(label).classes('stat-label')
                ui.label(str(number)).classes('stat-number')


def navigation(links, active):
    with ui.element('nav').classes('report-nav'):
        for name, url in links:
            ui.link(name, url).classes('current' if url == active else 'other')


def currency_select(codes, change, selected=None):
    options = sorted(set(codes)) or ['CNY']
    default = 'CNY' if 'CNY' in options else options[0]
    return ui.select(options, label='统计币种', value=selected if selected in options else default,
                     on_change=change).props('outlined dense').classes('stat-select')


def report_grid(rows, columns):
    numbers = [{k: float(v) if isinstance(v, Decimal) else v for k, v in row.items()}
               for row in rows]
    grid = aggrid(numbers, columns)
    grid.style(f'height:{min(430, 72+44*max(1, len(rows)))}px')


def section(title):
    ui.label(title).classes('report-title')


def breakdown(title, entries, period):
    with ui.card().classes('report-panel'):
        with ui.row().classes('w-full items-center justify-between gap-2'):
            section(title)
            period.month_menu(compact=True)
        if not entries:
            ui.label('所选期间暂无记录').classes('report-empty')
            return
        ui.echart({
            'color': ([GOLD, GREEN] if '支出' in title else [GREEN, GOLD]) +
                     ['#7094ae', '#98b598', '#b38490', '#917eb8', '#c4b37a'],
            'tooltip': {'trigger': 'item', 'renderMode': 'richText', 'formatter': '{b}  {c}  ({d}%)'},
            'legend': {'type': 'scroll', 'bottom': 0},
            'series': [{'type': 'pie', 'radius': ['44%', '72%'], 'center': ['50%', '43%'],
                        'label': {'show': False}, 'itemStyle': {'borderColor': 'white', 'borderWidth': 2},
                        'data': [{'name': r['category'], 'value': float(r['amount'])} for r in entries]}]
        }).classes('w-full').style('height:210px')
        report_grid(entries, [('category', '分类'), ('count', '笔数'), ('amount', '金额'), ('share', '占比')])


def trend(title, monthly, rate=False):
    with ui.card().classes('report-panel'):
        section(title)
        keys = [('rate','储蓄率',GREEN)] if rate else [('income','收入',GREEN), ('expense','支出',GOLD)]
        series = []
        for key, label, color in keys:
            values = [None if m[key] is None else round(float(m[key]) * (100 if rate else 1), 2)
                      for m in monthly]
            series.append({'name': label, 'type': 'line' if rate else 'bar', 'data': values,
                           'barMaxWidth': 18, 'itemStyle': {'color': color}})
        ui.echart({
            'tooltip': {'trigger': 'axis'}, 'legend': {'bottom': 0},
            'grid': {'left': 12, 'right': 16, 'top': 20, 'bottom': 42, 'containLabel': True},
            'xAxis': {'type': 'category', 'data': [m['month'] for m in monthly]},
            'yAxis': {'type': 'value', 'axisLabel': {'formatter': '{value}%' if rate else '{value}'}},
            'series': series,
        }).classes('w-full').style('height:236px')


def cash_metrics(report):
    metrics(('收入', money(report['income'])), ('支出', money(report['expense'])),
            ('结余', money(report['balance'])), ('储蓄率', percent(report['rate'])))
