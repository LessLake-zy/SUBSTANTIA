from datetime import date
from ..db import all_rows, scalar
from ..ui import page, money, e, table

def render():
    month=date.today().strftime('%Y-%m')
    income=scalar("SELECT SUM(amount) FROM tx WHERE kind='收入' AND substr(day,1,7)=?",(month,))
    expense=scalar("SELECT SUM(amount) FROM tx WHERE kind='支出' AND substr(day,1,7)=?",(month,))
    rate=(income-expense)/income*100 if income else 0
    investment=scalar("SELECT SUM(i.value) FROM investments i WHERE i.id=(SELECT MAX(j.id) FROM investments j WHERE j.name=i.name AND j.currency=i.currency)")
    cash_delta=scalar("SELECT SUM(CASE WHEN kind='收入' THEN amount ELSE -amount END) FROM tx")
    fixed=scalar("SELECT SUM(MAX(residual,price-(price-residual)*MIN(1,MAX(0,(julianday('now')-julianday(purchased))/(365.25*life))))) FROM fixed WHERE status='使用中'")
    cards=[('净资产估算',money(investment+cash_delta+fixed),'按已记录数据估算'),('投资资产',money(investment),'最近一次估值'),('本月收入',money(income),month),('本月支出',money(expense),'储蓄率 %.1f%%'%rate)]
    metrics=''.join('<article class="metric"><span>%s</span><strong>%s</strong><small>%s</small></article>'%(e(a),e(b),e(c)) for a,b,c in cards)
    points=[]
    for offset in range(11,-1,-1):
        index=date.today().year*12+date.today().month-1-offset
        y,m=index//12,index%12+1
        key='%04d-%02d'%(y,m)
        inc=scalar("SELECT SUM(amount) FROM tx WHERE kind='收入' AND substr(day,1,7)=?",(key,))
        exp=scalar("SELECT SUM(amount) FROM tx WHERE kind='支出' AND substr(day,1,7)=?",(key,))
        points.append((key,inc,exp,(inc-exp)/inc*100 if inc else None))
    maxval=max([max(a,b) for _,a,b,_ in points]+[1])
    trend='<div class="chart-legend"><span><i class="dot green"></i>收入</span><span><i class="dot amber"></i>支出</span></div><div class="columns">'
    for key,inc,exp,_ in points:
        trend+='<div class="month-col" title="%s 收入 %s / 支出 %s"><div class="col-pair"><i class="income-col" style="height:%.1f%%"></i><i class="expense-col" style="height:%.1f%%"></i></div><small>%s</small></div>'%(key,money(inc),money(exp),inc/maxval*100,exp/maxval*100,key[5:]+'月')
    trend+='</div>'
    ratevals=[(key,value) for key,_,_,value in points if value is not None]
    ratechart=''
    if ratevals:
        w=600; h=150; coords=[]
        for i,(key,value) in enumerate(ratevals):
            x=12+i*(576/max(1,len(ratevals)-1)); y=130-max(0,min(100,value))*1.15
            coords.append('%.1f,%.1f'%(x,y))
        ratechart='<svg viewBox="0 0 600 150" role="img" aria-label="储蓄率趋势"><polyline points="%s" fill="none" stroke="#356b56" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>%s</svg><div class="chart-axis">%s</div>'%(' '.join(coords),''.join('<circle cx="%s" cy="%s" r="4" fill="#356b56"/>'%tuple(p.split(',')) for p in coords),''.join('<span>%s</span>'%(key[5:]+'月') for key,_ in ratevals))
    cats=all_rows("SELECT category,SUM(amount) total FROM tx WHERE kind='支出' AND substr(day,1,7)=? GROUP BY category ORDER BY total DESC",(month,))
    colors=['#356b56','#84a995','#b9c9bf','#dfaa70','#8d9b94','#d6dfd9']
    total=sum(r['total'] for r in cats)
    pie=''
    if total:
        acc=0; stops=[]
        for i,r in enumerate(cats):
            end=acc+r['total']/total*100
            stops.append('%s %.1f%% %.1f%%'%(colors[i%len(colors)],acc,end)); acc=end
        gradient='conic-gradient('+','.join(stops)+')'
        legends=''.join('<div class="pie-legend"><i style="background:%s"></i><span>%s</span><b>%s</b></div>'%(colors[i%len(colors)],e(r['category']),money(r['total'])) for i,r in enumerate(cats))
        pie='<div class="pie-layout"><div class="pie" style="background:%s"><span>%s<br><small>本月支出</small></span></div><div class="pie-list">%s</div></div>'%(gradient,money(total),legends)
    else: pie='<div class="empty">本月暂无支出记录</div>'
    recent=all_rows('SELECT * FROM tx ORDER BY day DESC,id DESC LIMIT 8')
    recent_rows=''.join('<tr><td>%s</td><td>%s</td><td>%s</td><td class="%s">%s</td></tr>'%(e(r['day']),e(r['description'] or r['category']),e(r['category']),'positive' if r['kind']=='收入' else '',money(r['amount'])) for r in recent) or '<tr><td colspan="4" class="empty">还没有收支记录</td></tr>'
    body='<section class="metrics">%s</section><section class="dashboard-grid"><article class="panel"><div class="panel-head"><div><h2>收支趋势</h2><p>近 12 个月</p></div></div>%s</article><article class="panel"><div class="panel-head"><div><h2>支出类别</h2><p>%s · 按类别汇总</p></div></div>%s</article><article class="panel"><div class="panel-head"><div><h2>储蓄率趋势</h2><p>月度收入减支出 ÷ 月收入</p></div></div>%s</article><article class="panel recent"><div class="panel-head"><div><h2>最近记录</h2><p>最新 8 笔收支</p></div><a href="/transactions">查看全部 →</a></div>%s</article></section>'%(metrics,trend,month,pie,ratechart or '<div class="empty">有收入记录后显示趋势</div>',table(['日期','描述','类别','金额'],recent_rows))
    return page('财务总览',body,'总览')
