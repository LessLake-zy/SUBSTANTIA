"""CSV import wizard. The browser receives one page, never the authority to write it."""
import logging
from math import ceil

from nicegui import run, ui

from .. import imports
from ..db import DATABASE_ERRORS
from ..investing.store import FIELDS as DEAL_FIELDS
from ..records import FIELDS, Invalid
from .dialogs import TITLES, modal

PAGE_SIZE = 30


def _preview_grid(result):
    rows = result.rows
    errors = [r for r in rows if r.error]
    duplicates = [r for r in rows if r.duplicate]
    accepted = len(result.accepted)
    matched = sum(r.matched and not r.error for r in rows)
    groups = {f'全部 {len(rows)}': rows}
    if errors:
        groups[f'错误 {len(errors)}'] = errors
    if duplicates:
        groups[f'跳过 {len(duplicates)}'] = duplicates
    fields = FIELDS.get(result.request.table)
    if result.request.table == 'inv_deals':
        first = ('name', 'day', 'confirmed', 'nav_day', 'settled')
        fields = (*first, *(k for k in DEAL_FIELDS if k not in first))
    columns = [
        dict(field='line', headerName='行号', width=59, pinned='left'),
        dict(field='status', headerName='结果', width=60, cellClass='import-status'),
        dict(field='detail', headerName='校验说明', width=224, wrapText=True,
             autoHeight=True, tooltipField='detail'),
        *[dict(field=k, headerName=imports.LABELS[k], flex=1, tooltipField=k,
               minWidth=116 if k in imports.DATES or k in ('confirmed', 'nav_day', 'settled')
               else 90 if len(imports.LABELS[k]) >= 4 else 76)
          for k in fields],
    ]

    def populate():
        page = pages.value or 1
        subset = groups[tabs.value][(page - 1) * PAGE_SIZE:page * PAGE_SIZE]
        data = []
        for item in subset:
            message = item.error or item.duplicate or ('账本中已有，纳入全量' if item.matched else '校验通过')
            if item.corrected:
                message = f'{item.corrected} · {message}'
            data.append(dict(item.values, line=item.line, status=item.status, detail=message))
        grid.options['rowData'] = data
        grid.update()

    def change_group():
        count = ceil(len(groups[tabs.value]) / PAGE_SIZE)
        pages.max = count
        pages.set_visibility(count > 1)
        pages.set_value(1)
        populate()

    with ui.row().classes('items-center justify-between w-full gap-2'):
        with ui.row().classes('items-center gap-2'):
            ui.label('数据预览').classes('font-semibold')
            ui.label(f'新增 {accepted - matched} · 已有 {matched}' if matched else
                     f'待导入 {accepted} 条').classes('import-count')
        tabs = ui.toggle(list(groups), value=next(iter(groups))).props('dense unelevated no-caps')
    grid = ui.aggrid({
        'columnDefs': columns, 'rowData': [], 'rowHeight': 38, 'headerHeight': 38,
        'defaultColDef': {'sortable': False, 'resizable': True},
        ':getRowClass': 'p => p.data.status === "错误" ? "import-bad" : '
                        'p.data.status === "跳过" ? "import-skip" : ""',
    }, auto_size_columns=False).classes('import-grid')
    pages = ui.pagination(1, ceil(len(rows) / PAGE_SIZE), value=1,
                          direction_links=True).props('max-pages=5 dense').classes('self-center')
    pages.set_visibility(len(rows) > PAGE_SIZE)
    pages.on_value_change(populate)
    tabs.on_value_change(change_group)
    populate()


def upload_dialog(table, done):
    title = TITLES[table]
    dialog, body, error, footer = modal(f'导入{title}', 'CSV · UTF-8 · 最大 5 MB　确认前不会写入账本', 'upload_file')
    body.classes('import-body')
    content = None
    result = None
    corrections = ()
    generation = 0
    saving = False

    def invalidate():
        nonlocal result, generation
        generation += 1
        result = None
        submit.disable()
        review.clear()
        error.set_text('')
        confirm.set_value(False)
        confirm.set_visibility(False)
        retry.set_visibility(False)
        return generation

    def reset():
        nonlocal content, corrections
        if saving:
            return
        invalidate()
        content = None
        corrections = ()
        picker.reset()
        picker.set_visibility(True)
        current.set_visibility(False)
        progress.set_visibility(False)

    def rejected():
        reset()
        error.set_text('请上传 5 MB 以内的 CSV 文件')

    async def uploaded(event):
        nonlocal content, corrections
        if saving:
            return
        version = invalidate()
        corrections = ()
        if not event.file.name.lower().endswith('.csv'):
            rejected()
            return
        raw = await event.file.read()
        if version != generation or dialog.is_deleted:
            return
        content = raw
        filename.set_text(event.file.name)
        current.set_visibility(True)
        picker.set_visibility(False)
        await inspect_file()

    def can_submit():
        return bool(result and not saving and result.request.mode == mode.value and
                    not result.blocked and result.accepted and
                    (mode.value == imports.APPEND or confirm.value))

    def update_submit():
        submit.set_enabled(can_submit())

    def offer_correction(report):
        unknown = next((r.unknown for r in report.rows if r.unknown), None)
        if not unknown:
            return
        kind, name = unknown
        options = report.categories[kind]
        count = sum(r.unknown == unknown for r in report.rows)

        async def replace():
            nonlocal corrections
            if result is report and choice.value in options and not saving:
                corrections += ((kind, name, choice.value),)
                await inspect_file()

        with ui.element('div').classes('import-fix'):
            ui.label(f'{count} 行{kind}分类“{name[:40] or "空白"}”无效').classes('font-medium')
            if options:
                choice = ui.select(options, label=f'改为{kind}分类').props('outlined dense')
                apply = ui.button('修改并校验', on_click=replace).props('unelevated')
                apply.disable()
                choice.on_value_change(lambda: apply.set_enabled(choice.value in options))
            else:
                ui.label('请先在分类设置中添加对应分类，再重新导入')

    async def inspect_file():
        nonlocal result
        if saving:
            return
        version = invalidate()
        full = mode.value == imports.REPLACE
        hint.set_text('以文件替换本模块全部记录，文件内重复会阻止导入。' if full else
                      '保留原记录，自动跳过文件内及账本中各列均相同的记录。')
        submit.set_text('确认全量替换' if full else '确认导入')
        submit.props('color=negative' if full else 'color=primary')
        if content is None:
            return
        progress.set_visibility(True)
        try:
            report = await run.io_bound(imports.preview, imports.Request(table, content, mode.value, corrections))
        except (Invalid, *DATABASE_ERRORS, OSError) as exc:
            if version == generation and not dialog.is_deleted:
                if isinstance(exc, Invalid):
                    error.set_text(str(exc))
                else:
                    logging.exception('Cannot preview import')
                    error.set_text('校验失败，请检查数据库连接后重试')
                retry.set_visibility(True)
            return
        finally:
            if version == generation and not dialog.is_deleted:
                progress.set_visibility(False)
        if version != generation or dialog.is_deleted or report is None:
            return
        result = report
        with review:
            if full:
                ui.label(f'将替换全部{title}（当前 {report.existing} 条），包括所有年份及币种。'
                         '替换前会备份到 backups，其他模块不变。').classes('import-warning')
            offer_correction(report)
            _preview_grid(report)
            if report.blocked:
                error.set_text(report.blocked)
            elif not report.accepted:
                error.set_text('全部记录均已存在，无需重复导入')
            elif full:
                confirm.set_visibility(True)
        update_submit()

    async def save():
        nonlocal saving
        if not can_submit():
            return
        saving = True
        report = result
        submit.disable()
        submit.props('loading')
        dialog.props('persistent')
        for control in [mode, cancel, remove, confirm, close_button]:
            control.disable()
        try:
            count = await run.io_bound(imports.commit, report, confirm_replace=confirm.value)
        except (Invalid, *DATABASE_ERRORS, OSError) as exc:
            saving = False
            submit.props(remove='loading')
            dialog.props(remove='persistent')
            for control in [mode, cancel, remove, confirm, close_button]:
                control.enable()
            invalidate()
            retry.set_visibility(True)
            if isinstance(exc, Invalid):
                error.set_text(str(exc))
            else:
                logging.exception('Import failed')
                error.set_text('数据库写入异常，请检查账本并重新校验')
            return
        dialog.close()
        if report.request.mode == imports.REPLACE:
            done(f'全量导入完成，{title}共 {count} 条')
        else:
            done(f'已导入 {count} 条，跳过重复 {len(report.rows) - count} 条')

    close_button = next(el for el in dialog.descendants() if 'close-button' in el.classes)
    with body:
        with ui.element('div').classes('import-modes'):
            mode = ui.toggle({imports.APPEND: '批量导入', imports.REPLACE: '全量导入'},
                             value=imports.APPEND, on_change=inspect_file).props('unelevated').classes('entry-kind')
            hint = ui.label('保留原记录，自动跳过文件内及账本中各列均相同的记录。').classes('entry-hint')
        if table == 'inv_deals':
            ui.label('支持补录历史交易，例如 2024/3/5 或 2024-03-05。预览统一显示为年-月-日，'
                     '未来确认的交易到确认日才计入持仓。').classes('entry-hint')
        picker = ui.upload(label='选择 CSV 文件', auto_upload=True, on_upload=uploaded,
                           max_file_size=imports.MAX_BYTES, on_rejected=rejected,
                           on_begin_upload=invalidate).props('accept=.csv hide-upload-btn no-thumbnails flat bordered').classes('w-full')
        picker.on('removed', reset, args=[])
        with ui.row().classes('import-file') as current:
            ui.icon('description', size='20px')
            filename = ui.label().classes('ellipsis flex-1')
            retry = ui.button('重新校验', on_click=inspect_file).props('flat dense')
            remove = ui.button('更换文件', on_click=reset).props('flat dense')
        current.set_visibility(False)
        progress = ui.linear_progress(show_value=False).props('indeterminate')
        progress.set_visibility(False)
        review = ui.column().classes('w-full gap-3')
        confirm = ui.checkbox('我已核对预览，确认替换本模块全部记录', on_change=update_submit).props('dense color=negative')
        confirm.set_visibility(False)
    with footer:
        cancel = ui.button('取消', on_click=dialog.close, color=None).props('flat').classes('cancel')
        submit = ui.button('确认导入', on_click=save).props('unelevated')
        submit.disable()
    dialog.open()
