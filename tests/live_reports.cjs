// Run against a fresh disposable ledger via LEDGER_REPORTS_ONLY=1 python tests/browser.py.
const assert = require('node:assert/strict');

module.exports = async function checkReports(page, base) {
  const open = async (route, ready = '.stat-strip') => {
    const tab = await page.context().newPage();
    tab.setDefaultTimeout(6000);
    await tab.goto(base + '/' + route);
    await tab.locator(ready).first().waitFor();
    return tab;
  };
  const metric = async (tab, label, value, strip = 0) => {
    const cell = tab.locator('.stat-strip').nth(strip).locator('.stat-cell')
      .filter({has:tab.getByText(label, {exact:true})});
    await cell.getByText(value, {exact:true}).waitFor();
  };
  async function select(tab, index, option) {
    await tab.locator('.stat-select').nth(index).click();
    await tab.locator('.q-item').getByText(option, {exact:true}).click();
  }
  async function importFile(route, csv, replace = false) {
    if (page.url() !== base + '/' + route) await page.goto(base + '/' + route);
    const click = text => page.getByText(text, {exact:true}).click();
    await click('数据工具');
    await click('导入 CSV');
    if (replace) await click('全量导入');
    await page.locator('input[type=file]').setInputFiles({
      name:'records.csv', mimeType:'text/csv', buffer:Buffer.from(csv),
    });
    await page.locator('.import-grid .ag-row').first().waitFor();
    if (replace) await click('我已核对预览，确认替换本模块全部记录');
    await click(replace ? '确认全量替换' : '确认导入');
    await page.locator('.entry-card').waitFor({state:'hidden'});
  }

  const cash = await open('transactions/analysis');
  const categories = await open('settings/analysis');
  const home = await open('');
  const header = 'kind,day,amount,currency,category,account,description,necessary\n';
  const old = '支出,2020-01-01,25,CNY,餐饮,银行卡,午餐,1';
  await importFile('transactions', header + old);
  await metric(page,'支出','25.00');
  await metric(home,'本月支出','0.00');
  await metric(categories,'关联收支','1');
  await select(cash,0,'2020年');
  await metric(cash,'支出','25.00');
  const day = await page.locator('.q-header').innerText();
  const [,year,month,date] = day.match(/(\d+)年(\d+)月(\d+)日/);
  const now = '收入,' + [year,month,date].join('-') + ',100,CNY,工资,银行,薪资,0';
  await importFile('transactions', header + now);
  await metric(page,'结余','75.00');
  await metric(page,'储蓄率','75.00%');
  await metric(cash,'结余','-25.00');
  await metric(categories,'关联收支','2');
  await metric(home,'本月收入','100.00');
  await select(cash,0,'全部时间');
  await metric(cash,'结余','75.00');
  await page.getByText('本月',{exact:true}).click();
  await metric(page,'结余','100.00');
  await importFile('transactions', header + now.replace('100,CNY','55,USD'));
  await metric(page,'结余','100.00');
  await metric(page,'结余','55.00',1);
  await page.getByText('全部时间',{exact:true}).click();
  await metric(page,'结余','75.00');
  await select(cash,1,'USD');
  await metric(cash,'收入','55.00');
  await select(home,0,'USD');
  await metric(home,'本月收入','55.00');
  if (process.env.LEDGER_SHOTS)
    await page.screenshot({path:process.env.LEDGER_SHOTS + '/live-cash.png'});
  await importFile('transactions', header + old, true);
  await metric(page,'结余','-25.00');
  assert.equal(await page.locator('.stat-strip').count(),1);
  await metric(cash,'结余','-25.00');
  await metric(home,'本月收入','0.00');
  await metric(categories,'关联收支','1');
  await importFile('settings','kind,name\n支出,度假');
  await metric(categories,'已配置分类','17');
  console.log('Historical and current cash, currency separation, replacement and category totals passed');

  const fixed = await open('fixed/analysis');
  const fixedHeader = 'name,category,purchased,price,life,residual,replacement,target,status\n';
  await importFile('fixed', fixedHeader + '手机,电子,2020-01-01,1000,5,0,,0,使用中\n相机,摄影,2020-01-01,3000,5,0,,0,已出售');
  await metric(fixed,'使用中','1 件');
  await metric(fixed,'购入总额','1,000.00');
  await importFile('fixed',fixedHeader + '电脑,电子,2020-02-01,7800,4,500,,0,使用中',true);
  await metric(fixed,'购入总额','7,800.00');
  console.log('Fixed asset activity and replacement passed');

  const positions = await open('investments/analysis','.stat-select');
  const trades = await open('investments/trades','.ledger-grid');
  const valuation = await open('investments/valuations','.ledger-grid');
  const values = 'name,category,currency,cost,value,updated,notes\n';
  await importFile('investments/legacy',values + 'B,基金,CNY,100,120,2021-01-01,');
  for (const tab of [page, positions, trades, valuation]) await metric(tab,'持仓市值','120.00');
  await metric(home,'投资市值','120.00');
  await select(positions,2,'B');
  await importFile('investments/legacy', values + 'A,基金,CNY,200,210,2021-01-01,');
  await metric(positions,'持仓市值','120.00');
  await metric(trades,'持仓市值','330.00');
  const deals = 'name,currency,day,action,quantity,price,fee,notes\n';
  await importFile('investments/trades',deals + 'B,CNY,2022-01-01,买入,100,10,0,\nB,CNY,2023-01-01,更新市价,,12,,');
  await metric(positions,'持仓市值','1,200.00');
  await metric(positions,'累计收益率','20.00%');
  for (const tab of [page, trades, valuation]) await metric(tab,'持仓市值','1,410.00');
  await metric(home,'投资市值','1,410.00');
  await importFile('investments/trades',deals + 'B,CNY,2023-01-01,买入,10,15,0,',true);
  await metric(positions,'持仓市值','150.00');
  await metric(valuation,'持仓市值','360.00');
  await metric(home,'投资市值','360.00');
  console.log('Investment snapshots, trades, selected asset identity and dashboard passed');
  await require('./months.cjs')({page, home, cash, categories, fixed, positions, trades, valuation,
    year:Number(year), month:Number(month), metric, importFile, header, now});
};
