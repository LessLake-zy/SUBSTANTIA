"""Reusable, page-local NiceGUI dialogs for ledger changes."""
import logging
from ..db import DATABASE_ERRORS
from datetime import date

from nicegui import ui

from .. import records as store

TITLES = {'inv_deals':'投资交易', 'tx': '收支记录', 'investments': '投资估值', 'fixed': '固定资产', 'categories': '分类',
          'trades': '投资交易'}
ICONS = {'tx': 'receipt_long', 'investments': 'show_chart', 'fixed': 'devices', 'categories': 'category',
         'trades': 'swap_horiz'}
HINTS = {
    'trades': '同名、同币种的交易合并计算持仓。更新市价只需填写每单位价格。',
    'tx': '记录一笔收入或日常消费',
    'investments': '整笔持仓的估值快照。有交易流水时，持仓成本按流水计算。',
    'fixed': '登记购买信息、折旧参数和更新安排',
    'categories': '分类将用于收支记录与统计',
}


def modal(title, hint, icon, compact=False):
    # A price refresh can replace the entire underlying grid while this form is open.
    with ui.context.client.content:
        dialog = ui.dialog()
    dialog.on('hide', lambda: dialog.delete())
    with dialog, ui.card().classes('entry-card' + (' compact' if compact else '')):
        with ui.element('div').classes('entry-head'):
            ui.icon(icon).classes('entry-icon')
            with ui.element('div'):
                ui.label(title).classes('entry-title')
                ui.label(hint).classes('entry-hint')
            ui.button(icon='close', on_click=dialog.close).props(
                'flat round dense color=grey-7 aria-label=关闭'
            ).classes('close-button')
        body = ui.element('div').classes('entry-body')
        error = ui.label().classes('entry-error').props('role=alert')
        footer = ui.element('div').classes('entry-foot')
    return dialog, body, error, footer


def actions(dialog, footer, error, operation, done, caption, danger=False, controls=None):
    finished = False

    def submit():
        nonlocal finished
        if finished:
            return
        try:
            message = operation()
        except store.Invalid as exc:
            error.set_text(str(exc))
            if controls and exc.field in controls:
                controls[exc.field].run_method('focus')
            return
        except DATABASE_ERRORS:
            logging.exception('Database operation failed')
            error.set_text('写入失败，请检查数据库是否可用后重试')
            return
        finished = True
        dialog.close()
        done(message)

    with footer:
        ui.button('取消', on_click=dialog.close, color=None).props('flat').classes('cancel')
        return ui.button(caption, on_click=submit, color='negative' if danger else 'primary').props(
            'unelevated'
        )


def editor(table, done, original=None, *, expense_period=None):
    from ..investing import store as reference
    values = original or {}
    heading = ('编辑' if original else '新增') + TITLES[table]
    hint = HINTS[table]
    if expense_period:
        code, start, end = expense_period
        today = date.today().isoformat()
        day = today if start <= today[:7] <= end else (start + '-01' if start == end else '')
        values = {'currency': code, 'day': day}
        heading = '录入实际支出'
        span = start if start == end else f'{start} 至 {end}'
        hint = f'{span} · {code} · 保存后同步到收支记录，请填写真实账单日期'
    if original and table == 'categories':
        hint = '修改名称会同步更新该分类的历史收支'
    if original and table == 'investments':
        hint = '仅修改当前快照，新增估值请另建记录'
    dialog, body, error, footer = modal(heading, hint, ICONS[table], table == 'categories')
    controls = {}
    captions = {}

    def field(key, label, default='', *, options=None, kind='text', required=True,
              wide=False, placeholder='', suffix=None):
        val = values.get(key, default)
        value = '' if val is None else str(val)
        with ui.element('div').classes('entry-field' + (' wide' if wide else '')):
            captions[key] = ui.label(label).classes('field-caption' + (' required' if required else ''))
            if options is not None:
                control = ui.select(options, value=value or None)
            else:
                control = ui.input(value=value, placeholder=placeholder)
                if kind == 'date':
                    control.props('type=date')
                if kind == 'number':
                    control.props('inputmode=decimal')
                if suffix:
                    control.props(f'suffix={suffix}')
            control.props(f'outlined dense hide-bottom-space aria-label="{label}" name={key}')
            control.classes('entry-control')
            controls[key] = control
            return control

    def amount(key, label, **kwargs):
        return field(key, label, kind='number', placeholder='0.00', **kwargs)

    def currency():
        return field('currency', '币种', 'CNY').props('maxlength=3')

    today = date.today().isoformat()
    with body:
        if table in ('tx', 'categories'):
            controls['kind'] = ui.toggle(store.KINDS, value=values.get('kind', '支出')).props(
                'unelevated no-caps spread'
            ).classes('entry-kind wide')
        if table == 'tx':
            with ui.element('div').classes('amount-row wide'):
                amount('amount', '交易金额').classes('main-amount')
                currency()
            if expense_period:
                controls['kind'].disable()
                controls['currency'].disable()
            field('day', '交易日期', today, kind='date')
            categories = store.records('categories')

            def choices(kind):
                names = [row['name'] for row in categories if row['kind'] == kind and row['enabled']=='启用']
                if original and values.get('kind') == kind and values['category'] not in names:
                    names.append(values['category'])
                return names

            category = field('category', '收支分类', options=choices(controls['kind'].value))
            with category.add_slot('no-option'):
                ui.label('请先在分类设置中新增分类').classes('q-pa-md')
            account=field('account', '账户', required=False, placeholder='如银行卡、现金')
            account.set_autocomplete(reference.choices(reference.catalog()[0],'支付方式'))
            with ui.element('div').classes('check-field') as check:
                controls['necessary'] = ui.checkbox('必要支出', value=bool(values.get('necessary')))
            check.set_visibility(controls['kind'].value == '支出')

            def change_kind(event):
                category.set_options(choices(event.value), value=None)
                check.set_visibility(event.value == '支出')
                error.set_text('')

            controls['kind'].on_value_change(change_kind)
            field('description', '描述', required=False, wide=True, placeholder='这笔收支的用途或来源')
        elif table == 'trades':
            action = field('action', '交易类型', '买入', options=store.ACTIONS)
            field('day', '交易日期', today, kind='date')
            name = field('name', '资产名称', placeholder='如股票 A')
            code = currency()
            with ui.element('div').classes('wide asset-shortcuts'):
                assets = dict.fromkeys((r['name'], r['currency']) for t in ('trades', 'investments')
                                       for r in store.records(t))

                def use_asset(asset):
                    name.set_value(asset[0])
                    code.set_value(asset[1])

                if assets:
                    ui.label('沿用资产').classes('entry-hint')
                    for pair in list(assets)[:6]:
                        ui.button(' · '.join(pair), on_click=lambda p=pair: use_asset(p)).props('flat dense no-caps')
            with ui.element('div') as quantity_box:
                amount('quantity', '成交数量')
            amount('price', '成交单价')
            with ui.element('div') as fee_box:
                amount('fee', '交易费用', required=False)
            field('notes', '备注', required=False)

            def change_action():
                mode = action.value
                deal = mode in ('买入', '卖出')
                quantity_box.set_visibility(deal)
                fee_box.set_visibility(deal)
                label = '成交单价' if deal else ('每单位市价' if mode == '更新市价' else mode + '总额')
                captions['price'].set_text(label)
                controls['price'].props(f'aria-label="{label}"')
                error.set_text('')

            action.on_value_change(change_action)
            change_action()
        elif table == 'investments':
            field('name', '资产名称', placeholder='如沪深 300 ETF')
            field('category', '资产类别', placeholder='如股票、基金')
            field('updated', '估值日期', today, kind='date')
            currency()
            amount('cost', '持仓成本')
            amount('value', '当前市值')
            field('notes', '备注', wide=True, required=False, placeholder='补充本次估值的信息')
        elif table == 'fixed':
            field('name', '资产名称', placeholder='如笔记本电脑')
            asset_type=field('category', '资产类别', placeholder='如电子设备')
            defaults={o['name']:o['detail'] for o in reference.catalog()[0] if o['kind']=='固定资产分类' and o['enabled']}
            asset_type.set_autocomplete(list(defaults))
            field('purchased', '购买日期', today, kind='date')
            field('status', '使用状态', store.STATES[0], options=store.STATES)
            amount('price', '购入价格')
            field('life', '使用年限', kind='number', placeholder='如 5', suffix='年')
            def default_life():
                if not controls['life'].value and asset_type.value in defaults:
                    controls['life'].value=defaults[asset_type.value]
            asset_type.on('blur',default_life)
            ui.label('更新计划').classes('entry-section wide')
            amount('residual', '预计残值', required=False)
            amount('target', '替代预算', required=False)
            field('replacement', '预计更新日期', kind='date', required=False, wide=True)
        else:
            field('name', '分类名称', wide=True, placeholder='输入分类名称')
            controls['enabled']=ui.checkbox('启用此分类',value=values.get('enabled','启用')=='启用')

    def persist():
        inputs = {key: c.value for key, c in controls.items()}
        if expense_period:
            inputs.update(currency=code, kind='支出')
            if not start <= (inputs['day'] or '')[:7] <= end:
                raise store.Invalid('day', '请选择预算期间内的账单日期')
        if table == 'trades' and inputs['action'] not in ('买入', '卖出'):
            inputs.update(quantity='0', fee='0')
        store.save(table, inputs, original)
        return '修改已保存' if original else '已新增' + TITLES[table]

    actions(dialog, footer, error, persist, done, '保存修改' if original else '保存', controls=controls)
    dialog.open()


def confirm_delete(table, rows, done):
    dialog, body, error, footer = modal(
        f'删除 {len(rows)} 条{TITLES[table]}？', '删除后无法撤销，请核对所选记录', 'delete_outline', True
    )
    with body:
        for row in rows:
            if table == 'tx':
                detail = f"{row['day']} · {row['category']} · {row['currency']} {row['amount']:,.2f}"
            elif table == 'trades':
                qty = row['quantity'] + ' × ' if row['action'] in ('买入', '卖出') else ''
                detail = f"{row['day']} · {row['name']} · {row['action']} · {row['currency']} {qty}{row['price']}"
            elif table == 'investments':
                detail = f"{row['name']} · {row['updated']} · {row['currency']} {row['value']:,.2f}"
            elif table == 'fixed':
                detail = f"{row['name']} · {row['purchased']} · {row['price']:,.2f}"
            else:
                detail = f"{row['kind']} · {row['name']}"
            ui.label(detail).classes('delete-line wide')

    def remove():
        store.delete(table, rows)
        return f'已删除 {len(rows)} 条记录'

    actions(dialog, footer, error, remove, done, '确认删除', danger=True)
    dialog.open()
