"""Compact, currency-specific investment list for the dashboard."""
from nicegui import ui

from .dialogs import modal
from .grid import aggrid
from .reports import money, percent, section


def _explain(items, currency, cutoff):
    dialog, body, _, footer = modal('投资资产 · 计算说明', f'{currency} · 截至 {cutoff}', 'info_outline')
    with body:
        for text in (
            '购买成本为剩余持仓的成本，含买入费用，卖出时按移动平均成本扣减。',
            '总收益率为累计净收益除以历次买入总投入，计入已实现盈亏、持仓浮盈、分红和费用。',
            f'本年收益率为 {cutoff.year} 年初至所选日期的净收益，除以年初市值与年内买入总投入之和。'
            '年初市值取截至上年末最近的可用记录，未按持有天数加权。',
        ):
            ui.label(text).classes('wide')
        for item in items:
            ui.label(item['name']).classes('entry-section wide')
            ui.label(f"{item['day']} · {item['source']} · 市值 {money(item['value'])} · "
                     f"购买成本 {money(item['cost'])}").classes('wide')
            ui.label(f"总收益率 {percent(item['roi'])} · 本年收益率 {percent(item['ytd'])} · "
                     f"{item['ytd_note']}").classes('wide entry-hint')
    with footer:
        ui.button('知道了', on_click=dialog.close).props('unelevated')
    dialog.open()


def holdings_panel(items, currency, period):
    cutoff = period.cutoff
    with ui.card().classes('report-panel holdings-panel'):
        with ui.row().classes('w-full items-center justify-between gap-2'):
            section('投资资产')
            period.month_menu(compact=True)
        if not items:
            ui.label(f'截至 {cutoff} 暂无 {currency} 持仓').classes('report-empty')
            ui.link('登记投资交易', '/investments/trades').classes('report-shortcut self-center')
            return

        with ui.row().classes('items-center justify-between w-full gap-1'):
            ui.label(f'{currency} · {len(items)} 项持仓 · 截至 {cutoff}').classes('muted')
            ui.button('计算说明', icon='info_outline',
                      on_click=lambda: _explain(items, currency, cutoff)).props('flat dense').classes('holding-help')

        rows = [dict(name=p['name'], value=float(p['value']), cost=float(p['cost']),
                     roi=p['roi'], ytd=p['ytd'], ytd_note=p['ytd_note'],
                     details=f"{p['name']} · {p['day']} · {p['source']}") for p in items]
        columns = [('name', '资产'), ('value', '当前市值'), ('cost', '购买成本'),
                   ('roi', '总收益率'), ('ytd', '本年收益率')]
        grid = aggrid(rows, columns).classes('holding-grid')
        for col, width in zip(grid.options['columnDefs'], (91, 91, 91, 78, 85)):
            col['minWidth'] = width
            if col['field'] == 'name':
                col.update(pinned='left', width=105, tooltipField='details')
                col.pop('flex', None)
            if col['field'] in ('roi', 'ytd'):
                col[':cellClass'] = (
                    'p => ["ag-right-aligned-cell", p.value > 0 ? "return-positive" : '
                    'p.value < 0 ? "return-negative" : "return-flat"]'
                )
            if col['field'] == 'ytd':
                col['tooltipField'] = 'ytd_note'
        grid.options['tooltipShowDelay'] = 200
        grid.style(f'height:{64 + 44 * min(8, len(rows))}px')
        ui.label('左右滑动表格查看收益率').classes('holding-scroll muted')
        if any(p['ytd'] is None for p in items):
            ui.label('本年收益率显示“—”时，可在计算说明中查看原因。').classes('muted')
