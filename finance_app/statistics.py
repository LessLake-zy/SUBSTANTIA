"""Period and asset calculations shared by the dashboard and detail views."""
from calendar import monthrange
from collections import defaultdict
from datetime import date
from decimal import Decimal

from .portfolio import ZERO, ratio


def shift_month(day, offset):
    index = day.year * 12 + day.month - 1 + offset
    return f'{index // 12:04d}-{index % 12 + 1:02d}'


def month_start(text):
    try:
        first = date.fromisoformat(text + '-01')
        if first.year < 1000 or first.isoformat()[:7] != text:
            raise ValueError
        return first
    except (ValueError, TypeError):
        raise ValueError('请选择有效月份，格式为 YYYY-MM') from None


def period_for_range(start, end, today):
    first, last = month_start(start), month_start(end)
    if last > today:
        raise ValueError('结束月份不能晚于本月')
    if first > last:
        raise ValueError('结束月份不能早于开始月份')
    return start if first == last else f'{start}~{end}'


def month_interval(start, end):
    first, last = month_start(start), month_start(end)
    length = (last.year - first.year) * 12 + last.month - first.month + 1
    if length < 1:
        raise ValueError('结束月份不能早于开始月份')
    return [shift_month(first, i) for i in range(length)]


def as_of(month, today):
    """Use month end for historical reports and today's date for this month."""
    first = month_start(month)
    return min(today, first.replace(day=monthrange(first.year, first.month)[1]))


def months_for(period, today):
    if period == '全部时间':
        return None
    if period in ('本月', '上月'):
        return [shift_month(today, -1 if period == '上月' else 0)]
    if '~' in period:
        start, end = period.split('~', 1)
        return month_interval(start, end)
    if '-' in period:
        return [month_start(period).isoformat()[:7]]
    if period.endswith('年'):
        year = int(period[:-1])
        return [f'{year}-{m:02d}' for m in range(1, 1 + (today.month if year == today.year else 12))]
    if period not in ('近3个月', '近6个月', '近12个月'):
        raise ValueError('请选择有效的统计期间')
    return [shift_month(today, n) for n in range(1-int(period[1:-2]), 1)]


def cash_report(rows, currency, months=None):
    """With no period filter, include every recorded month for this currency."""
    if months is None:
        months = sorted({r['day'][:7] for r in rows if r['currency'] == currency})
    monthly = {m: dict(month=m, income=ZERO, expense=ZERO, count=0) for m in months}
    groups = defaultdict(lambda: dict(amount=ZERO, count=0))
    essential = ZERO
    for row in rows:
        month = row['day'][:7]
        if row['currency'] != currency or month not in monthly:
            continue
        val = Decimal(str(row['amount']))
        key = 'income' if row['kind'] == '收入' else 'expense'
        if key == 'expense' and row['necessary']:
            essential += val
        monthly[month][key] += val
        monthly[month]['count'] += 1
        entry = groups[key, row['category']]
        entry['amount'] += val
        entry['count'] += 1
    result = {k: sum((m[k] for m in monthly.values()), ZERO) for k in ('income', 'expense')}
    for item in [*monthly.values(), result]:
        item['balance'] = item['income'] - item['expense']
        item['rate'] = ratio(item['balance'], item['income'])
    result.update(essential=essential, months=list(monthly.values()))
    for key in ('income', 'expense'):
        details = [dict(category=name, **data, share=ratio(data['amount'], result[key]))
                   for (kind, name), data in groups.items() if kind == key]
        result[key + '_groups'] = sorted(details, key=lambda r: -r['amount'])
    return result


def fixed_report(rows, today):
    entries = []
    for row in rows:
        if row['status'] != '使用中' or row['purchased'] > today.isoformat():
            continue
        price, residual, life, target = (Decimal(str(row[k] or 0)) for k in
                                         ('price', 'residual', 'life', 'target'))
        start = date.fromisoformat(row['purchased'])
        # Interpolate within each year of use, including leap years.
        years = today.year - start.year
        try:
            anniversary = start.replace(year=today.year)
        except ValueError:
            anniversary = date(today.year, 2, 28)
        if anniversary > today:
            years -= 1
        def boundary(offset):
            year = start.year + years + offset
            try:
                return start.replace(year=year)
            except ValueError:
                return date(year, 2, 28)
        elapsed = years + Decimal((today-boundary(0)).days) / (boundary(1)-boundary(0)).days
        book = price - (price-residual) * min(Decimal(1), elapsed / life)
        gap = max(ZERO, target-residual)
        reserve = None
        if row['replacement']:
            due = date.fromisoformat(row['replacement'])
            months = (due.year-today.year)*12 + due.month-today.month
            reserve = gap / max(1, months)
        entries.append(dict(name=row['name'], category=row['category'], price=price,
                            book=book, replacement=row['replacement'], gap=gap, reserve=reserve))
    return entries
