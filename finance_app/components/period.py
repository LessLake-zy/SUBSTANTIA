"""Page-local month and range controls shared by reports and dated grids."""
from datetime import date

from nicegui import Event, ui

from .. import statistics as stats
from .dialogs import modal


class ReportPeriod:
    def __init__(self, default='本月', *, ranges=False, analysis=False, start='', end=''):
        self.value = default
        if start:
            try:
                self.value = stats.period_for_range(start, (end or start) if ranges else start, date.today())
            except ValueError as exc:
                ui.label(f'{exc}，已恢复默认统计期间。').classes('stat-note')
        self.changed = Event()
        self._years = []
        allow_all = default == '全部时间' or analysis

        @ui.refreshable
        def controls():
            months = self.months
            anchor = stats.month_start(months[-1]) if months else date.today()
            with ui.element('div').classes('period-bar'):
                if analysis:
                    self._presets = ui.select(self._options(), value=self.value, label='统计期间',
                                              on_change=lambda e: self.select(e.value)).props(
                        'outlined dense').classes('stat-select period-presets')
                with ui.element('div').classes('month-step'):
                    ui.button(icon='chevron_left', on_click=lambda: self.select(stats.shift_month(anchor, -1))).props(
                        'flat dense aria-label=前一个月').set_enabled(anchor > date(1000, 1, 1))
                    self.month_menu()
                    ui.button(icon='chevron_right', on_click=lambda: self.select(stats.shift_month(anchor, 1))).props(
                        'flat dense aria-label=后一个月').set_enabled(anchor < date.today().replace(day=1))
                with ui.element('div').classes('period-shortcuts'):
                    choices = ['上月', '本月']
                    if allow_all and not analysis:
                        choices.insert(0, '全部时间')
                    for choice in choices:
                        ui.button(choice, on_click=lambda p=choice: self.select(p)).props(
                            'unelevated' if self.value == choice else 'flat')
                    if ranges:
                        ui.button('自定义范围', on_click=self._range_dialog).props(
                            'unelevated' if '~' in self.value else 'flat')
                if months and len(months) > 1 and not analysis:
                    ui.label(self.caption).classes('period-caption')

        self._controls = controls
        controls()

    @property
    def months(self):
        return stats.months_for(self.value, date.today())

    @property
    def caption(self):
        months = self.months
        if not months:
            return '全部时间'
        return months[0] if len(months) == 1 else f'{months[0]} 至 {months[-1]}'

    @property
    def cutoff(self):
        months = self.months
        return stats.as_of(months[-1], date.today()) if months else None

    def _options(self):
        options = ['全部时间', '本月', '上月', '近3个月', '近6个月', '近12个月', *self._years]
        if self.value not in options:
            options.append(self.value)
        return options

    def update_years(self, rows):
        years = sorted({r['day'][:4] + '年' for r in rows} | {f'{date.today().year}年'}, reverse=True)
        if self._years != years:
            self._years = years
            # Keep the dropdown mounted if the first data load or a new import
            # adds available years while the user is opening the menu.
            self._presets.set_options(self._options(), value=self.value)

    def select(self, value):
        if self.value == value:
            return
        self.value = value
        self._controls.refresh()
        self.changed.emit()

    def month_menu(self, *, compact=False):
        months = self.months
        selected = months[0] if months and len(months) == 1 else None
        anchor = stats.month_start(months[-1]) if months else date.today()
        if compact:
            label = self.caption if '~' in self.value else selected or self.value
        else:
            label = anchor.strftime('%Y年%m月') if selected else '选择月份'
        with ui.button(label, icon='calendar_month').props('flat dense aria-label=选择月份').classes(
                'chart-month' if compact else 'month-open'):
            with ui.menu().classes('month-popup') as menu:
                self._calendar(menu, anchor.year, selected)

    def _calendar(self, menu, year, selected):
        today = date.today()

        def pick(month):
            menu.close()
            self.select(month)

        @ui.refreshable
        def calendar_year(current):
            with ui.element('div').classes('month-year'):
                ui.button(icon='chevron_left', on_click=lambda: calendar_year.refresh(current - 1)).props(
                    'flat dense aria-label=上一年').set_enabled(current > 1000)
                ui.label(f'{current}年')
                ui.button(icon='chevron_right', on_click=lambda: calendar_year.refresh(current + 1)).props(
                    'flat dense aria-label=下一年').set_enabled(current < today.year)
            with ui.element('div').classes('month-options'):
                for number in range(1, 13):
                    month = f'{current:04d}-{number:02d}'
                    ui.button(f'{number}月', on_click=lambda m=month: pick(m)).props(
                        'unelevated' if selected == month else 'flat').set_enabled(
                        month <= stats.shift_month(today, 0))
        calendar_year(year)

    def _range_dialog(self):
        dialog, body, error, footer = modal('自定义范围', '按账单日期汇总，包含起止月份', 'date_range')
        latest = stats.shift_month(date.today(), 0)
        months = self.months or [latest]
        with body:
            start = ui.input('开始月份', value=months[0]).props(
                f'type=month min=1000-01 max={latest} outlined stack-label name=start_month')
            end = ui.input('结束月份', value=months[-1]).props(
                f'type=month min=1000-01 max={latest} outlined stack-label name=end_month')

        def apply():
            try:
                choice = stats.period_for_range(start.value, end.value, date.today())
            except ValueError as exc:
                error.set_text(str(exc))
                return
            dialog.close()
            self.select(choice)

        with footer:
            ui.button('取消', on_click=dialog.close, color=None).props('flat').classes('cancel')
            ui.button('应用范围', on_click=apply).props('unelevated')
        dialog.open()
