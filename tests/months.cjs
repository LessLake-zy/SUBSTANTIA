const assert = require('node:assert/strict');

module.exports = async ({page, home, cash, categories, fixed, positions, trades, valuation,
                         year, month, metric, importFile, header, now}) => {
  const button = (tab, name) => tab.getByRole('button',{name, exact:true});
  const choose = async (tab, y, m, fromChart = false) => {
    await tab.locator(fromChart ? '.chart-month' : '.month-open').first().click();
    const popup = tab.locator('.month-popup');
    const current = Number((await popup.locator('.month-year').innerText()).match(/\d{4}/)[0]);
    for (let i=current; i!==y; i+=Math.sign(y-current)) {
      await button(popup, y < current ? '上一年' : '下一年').click();
      await popup.getByText((i+Math.sign(y-current))+'年',{exact:true}).waitFor();
    }
    await button(popup, m+'月').click();
    await popup.waitFor({state:'hidden'});
    await tab.locator('.month-open').filter({hasText:y+'年'+String(m).padStart(2,'0')+'月'}).waitFor();
  };
  const capture = async (tab, name) => {
    if (!process.env.LEDGER_SHOTS) return;
    await tab.waitForTimeout(700);
    await tab.screenshot({path:process.env.LEDGER_SHOTS+'/'+name+'.png',fullPage:true});
  };
  const last = (month === 1 ? year-1 : year)+'-'+String(month === 1 ? 12 : month-1).padStart(2,'0');
  await button(home,'上月').click();
  await metric(home,'上月支出','0.00');
  await importFile('transactions',header+[
    now, '支出,'+last+'-01,37,CNY,餐饮,银行卡,上期午餐,1',
    '收入,'+last+'-02,200,CNY,工资,银行,上期工资,0',
    '支出,2024-12-31,10,CNY,购物,,跨年购物,1',
    '收入,2025-01-01,80,CNY,奖金,,跨年奖金,0',
  ].join('\n'));
  await metric(home,'上月支出','37.00');
  await metric(home,'上月收入','200.00');
  await metric(home,'储蓄率','81.50%');
  await home.getByText('上期午餐',{exact:true}).waitFor();
  await home.getByText('餐饮',{exact:true}).first().waitFor();
  assert(!(await home.getByText('跨年购物',{exact:true}).isVisible()));
  await capture(home,'month-dashboard');
  await button(page,'上月').click();
  await metric(page,'支出','37.00');
  await page.getByText('共 2 条',{exact:true}).waitFor();
  await button(cash,'上月').click();
  await metric(cash,'结余','163.00');
  await button(categories,'上月').click();
  await metric(categories,'关联收支','2');
  await choose(home,2024,12,true);
  await metric(home,'所选期间支出','10.00');
  await home.getByText('收支趋势 · 2024-01 至 2024-12',{exact:true}).waitFor();
  await button(home,'后一个月').click();
  await metric(home,'所选期间收入','80.00');
  await metric(home,'所选期间支出','0.00');
  await button(home,'自定义范围').click();
  const start = home.locator('input[name=start_month]');
  const end = home.locator('input[name=end_month]');
  await start.fill('2025-02');
  await end.fill('2025-01');
  await button(home,'应用范围').click();
  await home.getByText('结束月份不能早于开始月份',{exact:true}).waitFor();
  await start.fill('2024-12');
  await button(home,'应用范围').click();
  await metric(home,'所选期间结余','70.00');
  await home.getByText('收支趋势 · 2024-12 至 2025-01',{exact:true}).waitFor();
  const deep = await page.context().newPage();
  const reportLink = await home.getByRole('link',{name:'收支分析'}).getAttribute('href');
  await deep.goto(new URL(reportLink,home.url()).href);
  await metric(deep,'结余','70.00');
  await deep.close();
  await choose(cash,2024,12,true);
  await metric(cash,'支出','10.00');
  await cash.getByText('购物',{exact:true}).waitFor();
  await choose(categories,2024,12,true);
  await metric(categories,'关联收支','1');
  await choose(fixed,2019,12);
  await metric(fixed,'使用中','0 件');
  await button(fixed,'后一个月').click();
  await metric(fixed,'购入总额','0.00');
  await button(fixed,'后一个月').click();
  await metric(fixed,'购入总额','7,800.00');
  await choose(positions,2021,1);
  await metric(positions,'持仓市值','120.00');
  await choose(trades,2021,1);
  await metric(trades,'持仓市值','330.00');
  await trades.getByText('共 0 条',{exact:true}).waitFor();
  await choose(valuation,2021,1);
  await valuation.getByText('共 2 条',{exact:true}).waitFor();
  await choose(home,2021,1);
  await metric(home,'投资市值','330.00');
  await metric(home,'所选期间收入','0.00');
  await home.setViewportSize({width:390,height:710});
  await button(home,'上月').click();
  await metric(home,'上月支出','37.00');
  await home.evaluate(() => window.scrollTo(0,0));
  await capture(home,'month-mobile');
  assert(await home.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
  await home.setViewportSize({width:1280,height:840});
  assert.equal(await home.getByText(/收入来源/).count(), 0);
  await cash.getByText('收入来源',{exact:true}).waitFor();
  const investments = home.locator('.holdings-panel');
  const checkAsset = async (name, values) => {
    const named = investments.locator('.ag-row').filter({hasText:name});
    await named.waitFor();
    const index = await named.getAttribute('row-index');
    const row = investments.locator('.ag-row[row-index="'+index+'"]');
    for (const [field, text] of Object.entries(values)) {
      await row.locator('[col-id="'+field+'"]').filter({hasText:text}).waitFor();
    }
  };
  await importFile('investments/legacy','name,category,currency,cost,value,updated,notes\n'+
    '基金A,基金,CNY,10000,12000,2024-12-31,\n基金A,基金,CNY,10000,13200,2025-01-31,\n'+
    '基金A,基金,CNY,10000,12345,2025-02-28,\n基金A,基金,USD,500,505,2025-01-31,');
  await choose(home,2025,1);
  await metric(home,'投资市值','13,560.00');
  await checkAsset('基金A',{value:'13,200.00',cost:'10,000.00',roi:'32.00%',ytd:'10.00%'});
  await capture(home,'dashboard-assets');
  await button(investments,'计算说明').click();
  await home.getByText(/年初市值按 2024-12-31/).waitFor();
  await button(home,'知道了').click();
  await button(home,'后一个月').click();
  await checkAsset('基金A',{value:'12,345.00',ytd:'2.88%'});
  await home.locator('.stat-select').click();
  await home.locator('.q-item').getByText('USD',{exact:true}).click();
  await metric(home,'投资市值','505.00');
  await checkAsset('基金A',{value:'505.00',cost:'500.00',roi:'1.00%',ytd:'—'});
  console.log('Dashboard investment details, currency, estimate notes and year returns passed');
  console.log('Monthly filtering, backfill, calendar, cross-year range and historical holdings passed');
};
