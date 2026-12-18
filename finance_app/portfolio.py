"""Dated investment cash flows, moving average cost and manual valuations."""
from collections import defaultdict
from datetime import date
from decimal import Decimal
from math import exp, expm1, fsum

from .records import records

ZERO = Decimal(0)


def trade_view(row):
    """Signed, fee-adjusted investment cash flow, excluding valuation marks."""
    qty, price, fee = (Decimal(row[k]) for k in ('quantity', 'price', 'fee'))
    net = {'买入': -(qty*price+fee), '卖出': qty*price-fee, '更新市价': ZERO,
           '分红': price, '手续费': -price}[row['action']]
    return dict(row, net=float(net))


def xirr(flows):
    """Actual/365. Solve discounted cash flows in log(1+r) to allow losses."""
    totals = defaultdict(Decimal)
    for day, amount in flows:
        totals[date.fromisoformat(day)] += Decimal(str(amount))
    entries = sorted((day, float(v)) for day, v in totals.items() if v)
    if len(entries) < 2 or entries[0][1] >= 0 or entries[-1][1] <= 0:
        return None
    days = [((d - entries[0][0]).days / 365, v) for d, v in entries]
    last = days[-1][0]

    def npv(log_rate):
        # Scale all terms equally to keep the exponent non-positive.
        origin = last if log_rate < 0 else 0
        return fsum(v * exp((origin - t) * log_rate) for t, v in days)

    lo, hi = -32.0, 32.0
    if npv(lo) <= 0 or npv(hi) >= 0:
        return None
    # An ordinary stream has one sign change. With reinvestment, avoid
    # reporting one arbitrary root when multiple crossings are detected.
    if any(a > 0 and b < 0 for (_, a), (_, b) in zip(days, days[1:])):
        signs = [v > 0 for i in range(-320, 321) if (v := npv(i / 10)) != 0]
        if sum(a != b for a, b in zip(signs, signs[1:])) != 1:
            return None
    for _ in range(90):
        mid = (lo + hi) / 2
        value = npv(mid)
        if value == 0:
            break
        if value > 0:
            lo = mid
        else:
            hi = mid
    return expm1(mid)


def ratio(profit, capital):
    return float(profit / capital) if capital else None


def position(name, currency, trades, snapshot, *, compute_annual=True):
    if not trades:
        cost, value = (Decimal(str(snapshot[k])) for k in ('cost', 'value'))
        return dict(name=name, currency=currency, invested=cost, cost=cost, value=value,
                    profit=value-cost, roi=ratio(value-cost, cost), annual=None, flows=[],
                    day=snapshot['updated'], source='仅有估值', units=None, price=None,
                    average=None, realized=None, floating=value-cost, purchases=0)

    units = invested = cost = realized = price = ZERO
    flows = []
    purchases = 0
    source = ''
    last_day = trades[-1]['day']
    for row in trades:
        action, day = row['action'], row['day']
        qty, amount, fee = (Decimal(row[k]) for k in ('quantity', 'price', 'fee'))
        if action == '买入':
            paid = qty * amount + fee
            invested += paid
            cost += paid
            units += qty
            flows.append((day, -paid))
            purchases += 1
        elif action == '卖出':
            proceeds = qty * amount - fee
            basis = cost if qty == units else cost * qty / units
            cost -= basis
            units -= qty
            realized += proceeds - basis
            flows.append((day, proceeds))
        elif action in ('分红', '手续费'):
            net = amount if action == '分红' else -amount
            realized += net
            flows.append((day, net))
        if action in ('买入', '卖出', '更新市价'):
            price, mark_day = amount, day
            source = '手动市价' if action == '更新市价' else '成交价估算'

    # A snapshot is the whole holding at the end of its date, never a second holding.
    value = units * price
    if not units:
        price, mark_day, source = None, last_day, '已清仓'
    elif snapshot and (snapshot['updated'] > mark_day or
                       (snapshot['updated'] == mark_day and source != '手动市价')):
        value = Decimal(str(snapshot['value']))
        price, mark_day, source = value / units, snapshot['updated'], '总市值估值'
    profit = realized + value - cost
    stale = mark_day < last_day
    if units and not stale:
        flows.append((mark_day, value))
    return dict(name=name, currency=currency, units=units, average=cost/units if units else None,
                invested=invested, cost=cost, price=price, value=value, realized=realized,
                floating=value-cost, profit=profit, roi=ratio(profit, invested),
                annual=xirr(flows) if compute_annual and not stale else None,
                day=mark_day, flows=[] if stale else flows,
                source=source + (' · 待更新' if stale else ''), purchases=purchases)


def _histories(as_of):
    """Group trades oldest first and valuation snapshots newest first, inclusive of as_of."""
    cutoff = as_of.isoformat() if as_of else None
    groups = defaultdict(list)
    snapshots = defaultdict(list)
    for row in reversed(records('trades')):
        if cutoff and row['day'] > cutoff:
            continue
        groups[row['name'], row['currency']].append(row)
    for row in records('investments'):
        if cutoff and row['updated'] > cutoff:
            continue
        snapshots[row['name'], row['currency']].append(row)
    for key in sorted(groups.keys() | snapshots.keys()):
        yield key, groups[key], snapshots[key]


def positions(as_of=None):
    """Rebuild holdings from all history up to and including the requested day."""
    return [position(*key, trades, marks[0] if marks else None)
            for key, trades, marks in _histories(as_of)]


def _year_return(item, trades, marks, start):
    """Year profit / (opening market value + fee-inclusive purchases this year)."""
    if item['day'] < start:
        return None, '本年没有新的估值或成交价'
    prior = [t for t in trades if t['day'] < start]
    mark = next((m for m in marks if m['updated'] < start), None)
    if not trades:
        if not mark:
            return None, '缺少年初市值或首次买入流水'
        if any(Decimal(str(m['cost'])) != Decimal(str(mark['cost']))
               for m in marks if m['updated'] >= start):
            return None, '年内估值成本发生变化，请补录买卖流水'
    elif not prior and mark and (mark['cost'] or mark['value']):
        return None, '年初已有估值，缺少对应的历史买入流水'

    if prior or mark:
        opening = position(item['name'], item['currency'], prior, mark, compute_annual=False)
        # Subtracting cumulative profit cancels all pre-year gains and losses,
        # including realized gains. Sale proceeds never count as new capital.
        gain = item['profit'] - opening['profit']
        capital = opening['value'] + (item['invested'] - opening['invested'])
        note = f"年初市值按 {opening['day']} 的记录估算" if opening['value'] else '年初市值为零'
    else:
        gain, capital = item['profit'], item['invested']
        note = '本年首次买入，按累计买入成本计算'
    if not capital:
        return None, '年初市值与本年买入成本合计为零'
    return ratio(gain, capital), note


def dashboard_positions(as_of):
    """Active assets for the selected period end, with calendar-year returns."""
    start = as_of.replace(month=1, day=1).isoformat()
    items = []
    for key, trades, marks in _histories(as_of):
        item = position(*key, trades, marks[0] if marks else None, compute_annual=False)
        if item['units'] == ZERO:  # Snapshot-only holdings have no unit count.
            continue
        item['ytd'], item['ytd_note'] = _year_return(item, trades, marks, start)
        items.append(item)
    return sorted(items, key=lambda row: -row['value'])


def summarize(items):
    total = {k: sum((p[k] for p in items), ZERO)
             for k in ('invested', 'cost', 'value', 'profit')}
    total['roi'] = ratio(total['profit'], total['invested'])
    # Pool actual cash flows only if open positions have a common valuation date.
    dates = {p['day'] for p in items if p['units']}
    if len(items) == 1:
        total['annual'] = items[0]['annual']
    elif len(dates) <= 1 and all(p['flows'] for p in items):
        total['annual'] = xirr([flow for p in items for flow in p['flows']])
    else:
        total['annual'] = None
    return total
