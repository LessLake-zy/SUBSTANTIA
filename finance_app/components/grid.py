"""AG Grid with selection bound to the current page's server-side records."""
from pathlib import Path

from nicegui import ui

from .. import records as store
from ..portfolio import trade_view
from .changes import changed, watch
from .dialogs import TITLES, confirm_delete, editor
from .import_dialog import upload_dialog

TEMPLATES = Path(__file__).resolve().parents[2] / 'templates'
MONEY = {'fees', 'buys', 'sales', 'dividends', 'amount', 'target', 'residual', 'cost', 'value', 'invested', 'profit', 'realized',
         'budget', 'regular', 'replacement_cost', 'actual', 'difference',
         'floating', 'income', 'expense', 'balance', 'fee', 'book', 'reserve', 'gap', 'net'}
LABELS = {
    'page': '第', 'of': '/', 'to': '–', 'more': '更多', 'pageSizeSelectorLabel': '每页',
    'noRowsToShow': '暂无记录', 'noMatchingRows': '没有匹配的记录',
    'firstPage': '首页', 'previousPage': '上一页', 'nextPage': '下一页', 'lastPage': '末页',
    'filterOoo': '筛选…', 'contains': '包含', 'equals': '等于', 'notEqual': '不等于',
    'startsWith': '开头是', 'endsWith': '结尾是', 'blank': '为空', 'notBlank': '不为空',
    'notContains': '不包含', 'lessThan': '小于', 'greaterThan': '大于', 'inRange': '区间内',
}


def aggrid(records, columns, selectable=False):
    definitions = []
    for key, label in columns:
        col = {'headerName': label, 'field': key, 'minWidth': 116 if key in MONEY else 102}
        if key in MONEY:
            col.update({'type': 'numericColumn', ':valueFormatter':
                        'p => p.value == null ? "—" : p.value.toLocaleString("zh-CN", '
                        '{minimumFractionDigits: 2, maximumFractionDigits: 2})'})
        elif key in ('units', 'price', 'average', 'quantity'):
            col.update({'type': 'numericColumn', 'minWidth': 122, ':valueFormatter':
                        'p => p.value == null ? "—" : Number(p.value).toLocaleString("zh-CN", {maximumFractionDigits:6})'})
        elif key in ('roi', 'annual', 'ytd', 'rate', 'share', 'deviation', 'actual_share'):
            col.update({'type': 'numericColumn', 'minWidth': 136, ':valueFormatter':
                        'p => p.value == null ? "—" : (p.value*100).toFixed(2)+"%"'})
        elif key in ('day', 'updated', 'purchased', 'replacement'):
            col['minWidth'] = 130
        elif key in ('description', 'name', 'notes'):
            col.update(flex=1.6, tooltipField=key)
        if not selectable:
            col.update(filter=False, minWidth=max(74, len(label)*14+30), tooltipField=key)
            if key in MONEY or key in ('quantity','units','average','price','annual','roi','share'):
                col['minWidth'] = max(95, col['minWidth'])
            if key in ('day', 'replacement'):
                col['minWidth'] = 121
            if key == 'count':
                col.update(minWidth=62, flex=0.6)
            if key == 'price':
                col['minWidth'] = 114
        definitions.append(col)
    options = {
        'columnDefs': definitions, 'rowData': records, 'localeText': LABELS,
        'defaultColDef': {'flex': 1, 'filter': True, 'sortable': True, 'resizable': True},
        'rowHeight': 44, 'headerHeight': 44, 'pagination': selectable,
        'paginationPageSize': 15, 'paginationPageSizeSelector': False,
    }
    if selectable:
        options.update({
            'rowSelection': {'mode': 'multiRow', 'checkboxes': True, 'headerCheckbox': True,
                             'enableClickSelection': False, 'selectAll': 'currentPage'},
            'selectionColumnDef': {'width': 48, 'pinned': 'left', 'resizable': False},
            ':getRowId': 'p => String(p.data.id)',
            ':onFilterChanged': 'e => e.api.deselectAll()',
            ':onSortChanged': 'e => e.api.deselectAll()',
            ':onPaginationChanged': 'e => { if (e.newPage) e.api.deselectAll() }',
        })
    return ui.aggrid(options, auto_size_columns=False).classes(
        'ledger-grid' if selectable else 'recent-grid'
    )


def data_page(table, columns, template, period=None):
    def load():
        rows = store.records(table)
        if period is not None and period.months is not None:
            months = set(period.months)
            key = 'updated' if table == 'investments' else 'day'
            rows = [r for r in rows if r[key][:7] in months]
        if table == 'trades':
            return [trade_view(r) for r in rows]
        return rows

    index = {r['id']: r for r in load()}
    chosen = []

    def selection(ids):
        chosen[:] = [index[i] for i in ids if i in index]
        count = len(chosen)
        edit.set_visibility(count == 1)
        remove.set_visibility(count > 0)
        clear.set_visibility(count > 0)
        count_label.set_text(f'已选 {count} 条' if count else f'共 {len(index)} 条')
        toolbar.classes(add='selecting' if count else None, remove=None if count else 'selecting')

    def reload_rows():
        rows = load()
        index.clear()
        index.update((r['id'], r) for r in rows)
        grid.run_grid_method('deselectAll')
        grid.run_grid_method('setGridOption', 'rowData', rows)
        selection([])

    def refresh(message):
        changed.emit(table)
        ui.notify(message, type='positive', position='top', timeout=1800)

    def edit_one():
        if len(chosen) == 1:
            editor(table, refresh, chosen[0])

    def delete_selected():
        if chosen:
            confirm_delete(table, list(chosen), refresh)

    with ui.card().classes('ledger-card'):
        with ui.element('div').classes('ledger-toolbar') as toolbar:
            count_label = ui.label().classes('ledger-count')
            edit = ui.button('编辑', icon='edit_note', on_click=edit_one).props('flat')
            remove = ui.button('删除', icon='delete_outline', on_click=delete_selected,
                               color='negative').props('flat')
            clear = ui.button('取消选择', on_click=lambda: grid.run_grid_method('deselectAll'),
                              color=None).props('flat')
            ui.space()
            with ui.button('数据工具', icon='file_open', color=None).props('flat icon-right=expand_more'):
                with ui.menu():
                    ui.menu_item('导入 CSV', lambda: upload_dialog(table, refresh))
                    ui.menu_item('下载 CSV 模板', lambda: ui.download.file(TEMPLATES / template))
            ui.button('新增' + TITLES[table], icon='add',
                      on_click=lambda: editor(table, refresh)).props('unelevated')
        selection([])
        grid = aggrid(list(index.values()), columns, selectable=True)
        # Category renames cascade to transactions in the same commit.
        watch({'tx', 'categories'} if table == 'tx' else {table}, reload_rows)
        if period is not None:
            period.changed.subscribe(reload_rows)
        grid.on('selectionChanged', lambda event: selection(event.args),
                js_handler=f'() => emit(getElement({grid.id}).api.getSelectedRows().map(r => r.id))')
