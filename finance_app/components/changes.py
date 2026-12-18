"""Notify dependent NiceGUI views only after successful ledger writes."""
import logging

from nicegui import Event, ui

from ..db import DATABASE_ERRORS

changed = Event()


def watch(tables, refresh):
    """Subscribe in the page's slot. NiceGUI removes the listener with its client."""
    def update(table):
        if table not in tables:
            return
        try:
            refresh()
        except DATABASE_ERRORS:
            logging.exception('Cannot refresh ledger view')
            ui.notify('账本已更新，当前视图读取失败，请刷新页面', type='warning')

    changed.subscribe(update)


def live_report(tables, draw, period, *, currency=None):
    """Rebuild a page's data and options, keeping its own still-valid filters."""
    filters = {'currency': currency}

    @ui.refreshable
    def render():
        draw(filters, period)

    render()
    watch(tables, render.refresh)
    period.changed.subscribe(render.refresh, expect_args=False)
