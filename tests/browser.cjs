// Run via tests/browser.py, which supplies an isolated NiceGUI server.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

async function exercise(page) {
  const base = process.env.LEDGER_TEST_URL;
  assert(process.env.LEDGER_TEST_TOKEN);
  const identity = await page.request.get(base + '/test-instance');
  assert.equal(await identity.json(), process.env.LEDGER_TEST_TOKEN);
  if (process.env.LEDGER_MARKET_ONLY) return require('./market.cjs')(page,base);
  if (process.env.LEDGER_INVEST_ONLY) return require('./investing.cjs')(page,base);
  if (process.env.LEDGER_BUDGET_ONLY) return require('./budget.cjs')(page, base);
  if (process.env.LEDGER_REPORTS_ONLY) return require('./live_reports.cjs')(page, base);
  const text = value => page.getByText(value, {exact: true});
  const click = value => text(value).click();
  const wait = value => text(value).waitFor();
  const rows = page.locator('.ag-selection-checkbox');
  const dialog = page.locator('.entry-card');
  async function capture(name) {
    if (process.env.LEDGER_SHOTS) {
      await page.waitForTimeout(900);
      await page.screenshot({path: process.env.LEDGER_SHOTS + '/' + name + '.png', fullPage:true});
    }
  }

  async function go(route) {
    await page.goto(base + '/' + route);
    await page.locator(route==='investments'?'.holding-switch':'.ag-root').first().waitFor();
  }

  async function fill(fields) {
    for (const [key, value] of Object.entries(fields))
      await dialog.locator('input[name="' + key + '"]').fill(value);
  }

  async function category(name) {
    await dialog.locator('.q-select').click();
    await page.locator('.q-item').getByText(name, {exact:true}).click();
  }

  async function close(label) {
    await click(label);
    await dialog.waitFor({state:'hidden'});
  }

  async function selectOne() {
    await rows.first().click();
    await wait('编辑');
  }

  async function remove() {
    await click('删除');
    await close('确认删除');
  }

  async function checkImports() {
    await go('transactions');
    const upload = async lines => {
      await page.locator('input[type=file]').setInputFiles({
        name:'收支.csv', mimeType:'text/csv',
        buffer:Buffer.from('kind,day,amount,currency,category,account,description,necessary\n' + lines.join('\n')),
      });
      await dialog.locator('.import-grid .ag-row').first().waitFor();
    };
    const original = '支出,2026-01-01,25,CNY,餐饮,银行卡,午餐,1';
    const pending = '支出,2025-08-01,11.2,CNY,工资,现金,早饭,1';
    await click('数据工具');
    await click('导入 CSV');
    if (process.env.LEDGER_IMPORT_ONLY) {
      await upload([original]);
      await close('确认导入');
      await click('数据工具');
      await click('导入 CSV');
    }
    await upload([original, pending, pending]);
    await wait('错误 2');
    assert(await page.getByRole('button',{name:'确认导入'}).isDisabled());
    await click('错误 2');
    await capture('import-preview');
    await dialog.locator('.ag-cell[col-id=status]').filter({hasText:'错误'}).first().waitFor();
    await dialog.locator('.ag-cell[col-id=status]').filter({hasText:'跳过'}).waitFor({state:'hidden'});
    await category('餐饮');
    await click('修改并校验');
    await wait('跳过 2');
    await wait('待导入 1 条');
    await close('确认导入');
    await wait('共 2 条');
    await wait('早饭');
    await click('数据工具');
    await click('导入 CSV');
    await upload([original, original]);
    await wait('全部记录均已存在，无需重复导入');
    await click('全量导入');
    await wait('错误 1');
    await click('更换文件');
    await upload([original]);
    await wait('我已核对预览，确认替换本模块全部记录');
    assert(await page.getByRole('button',{name:'确认全量替换'}).isDisabled());
    await close('取消');
    await wait('共 2 条');
    await click('数据工具');
    await click('导入 CSV');
    await upload([original]);
    await click('全量导入');
    await click('我已核对预览，确认替换本模块全部记录');
    await capture('import-replace');
    await close('确认全量替换');
    await go('transactions');
    await wait('共 1 条');
    await wait('午餐');
    assert(!await text('早饭').isVisible());
    await page.setViewportSize({width:390, height:710});
    await go('transactions');
    await click('数据工具');
    await click('导入 CSV');
    await upload([...Array.from({length:30}, (_, i) => original.replace('午餐', '早餐' + i)), pending]);
    await dialog.locator('.q-pagination').getByText('2', {exact:true}).click();
    await dialog.locator('.ag-cell[col-id=line]').filter({hasText:'32'}).waitFor();
    await click('错误 1');
    await dialog.locator('.q-pagination').waitFor({state:'hidden'});
    await dialog.locator('.ag-cell[col-id=line]').filter({hasText:'32'}).waitFor();
    await capture('import-mobile');
    assert(await dialog.locator('.entry-body').evaluate(el => el.scrollWidth <= el.clientWidth + 1));
    assert(await dialog.locator('.entry-foot').evaluate(el => el.getBoundingClientRect().bottom <= innerHeight));
    await close('取消');
    await page.setViewportSize({width:1280, height:840});
    console.log('Import preview, correction, duplicates, cancel and full replacement passed');
  }
  if (process.env.LEDGER_IMPORT_ONLY) return checkImports();

  await go('transactions');
  if (process.env.LEDGER_EXPECT_MYSQL)
    await page.getByText(/^MySQL · FM_test_/).waitFor();
  await click('新增收支记录');
  await fill({amount:'-20'});
  await click('保存');
  await wait('请填写分类');
  await category('餐饮');
  await click('保存');
  await wait('金额必须大于 0');
  await fill({amount:'13.25', description:'工作午餐'});
  await close('保存');
  await wait('工作午餐');
  await selectOne();
  await click('编辑');
  await fill({description:'午饭'});
  await close('保存修改');
  await wait('午饭');
  await click('新增收支记录');
  await dialog.locator('.entry-kind').getByText('收入').click();
  await fill({amount:'9500'});
  await category('工资');
  await close('保存');
  await go('transactions');
  await wait('工资');
  await wait('午饭');
  await click('统计分析');
  await wait('收入来源');
  await page.locator('.stat-number').getByText('9,486.75').waitFor();
  await wait('储蓄率趋势');
  await page.locator('.stat-select').first().click();
  await page.locator('.q-item').getByText('本月', {exact:true}).click();
  await page.locator('.stat-number').getByText('9,486.75').waitFor();
  await text('储蓄率趋势').waitFor({state:'hidden'});
  await capture('cash-report');
  await go('transactions');
  await selectOne();
  await rows.nth(1).click();
  await wait('已选 2 条');
  assert(!await text('编辑').isVisible());
  await click('删除');
  await close('取消');
  await wait('已选 2 条');
  await remove();
  await wait('共 0 条');
  console.log('Transactions, validation, selection, persistence, delete and cancel passed');

  for (const [route, label, fields] of [
    ['investments/legacy', '投资估值', {name:'组合一', category:'基金', cost:'4000', value:'4560'}],
    ['fixed', '固定资产', {name:'相机', category:'摄影', price:'5000', life:'5'}],
    ['settings', '分类', {name:'A-咖啡'}],
  ]) {
    await go(route);
    await click('新增' + label);
    await fill(fields);
    await close('保存');
    await wait(fields.name);
    await selectOne();
    await click('编辑');
    await fill({name:'A-编辑'});
    await close('保存修改');
    await wait('A-编辑');
    await selectOne();
    await remove();
    await text('A-编辑').waitFor({state:'hidden'});
    console.log(route, 'CRUD passed');
  }

  await go('settings');
  await selectOne();
  await click('取消选择');
  await wait('共 16 条');
  await page.locator('.ag-header-select-all').first().click();
  await wait('已选 15 条');
  await page.locator('.ag-paging-button[data-ref="btNext"], .ag-paging-button[ref="btNext"]').first().click();
  await wait('共 16 条');
  assert(!await text('删除').isVisible());
  console.log('Current-page selection and clearing passed');

  await go('investments');
  await click('交易流水');
  for (const [day, quantity, price] of [['2025-01-01','100','10'], ['2025-03-01','300','12'],
                                       ['2026-01-01',null,'15']]) {
    await click('新增投资交易');
    // Keep these lots in the CSV template's 默认账户 for the same-account valuation test below.
    const platform = dialog.locator('.entry-field').filter({hasText:'交易平台'}).locator('.q-select');
    await platform.getByText('支付宝',{exact:true}).waitFor();
    await platform.click();
    await page.locator('.q-item').getByText('其他',{exact:true}).click();
    await dialog.getByText('默认账户',{exact:true}).waitFor();
    if (quantity) await fill({quantity});
    else {
      await dialog.locator('.entry-field').filter({hasText:'交易类型'}).locator('.q-select').click();
      await page.locator('.q-item').getByText('更新市价',{exact:true}).click();
    }
    await fill({day, name:'股票A', price});
    await close('保存');
  }
  await wait('35.52%');
  await click('资产分析');
  await page.locator('.stat-number').getByText('6,000.00').waitFor();
  await page.locator('.stat-number').getByText('30.43%').waitFor();
  await page.locator('.stat-number').getByText('35.52%').waitFor();
  await page.locator('.performance-book .ag-cell[col-id=value]').getByText('6,000.00').waitFor();
  await go('investments/trades');
  await wait('-3,600.00');
  await wait('-1,000.00');
  await go('investments/analysis');
  await capture('investment-report');
  await go('');
  await page.locator('.stat-number').getByText('6,000.00').waitFor();
  await go('investments/trades');
  await selectOne();
  await click('编辑');
  await fill({price:'16'});
  await close('保存修改');
  await wait('6,400.00');
  await selectOne();
  await remove();
  await wait('4,800.00');
  console.log('Investment trades, ROI, XIRR and dashboard passed');

  for (const [route, expected] of [
    ['investments/legacy', '宽基基金'], ['transactions', '午餐'], ['fixed','笔记本电脑'], ['settings','宠物用品'],
    ['investments/trades', '22,500.00']
  ]) {
    await go(route);
    await click('数据工具');
    const download = page.waitForEvent('download');
    await click('下载 CSV 模板');
    const file = await download;
    const buffer = require('node:fs').readFileSync(await file.path());
    assert.equal(buffer.subarray(0, 3).toString('hex'), 'efbbbf', route);
    const csv = new TextDecoder('utf-8', {fatal:true}).decode(buffer);
    assert(!csv.startsWith('\uFEFF'), 'Duplicate UTF-8 BOM: ' + route);
    assert(csv.includes(route === 'investments/trades' ? '股票A' : expected), route);
    await click('数据工具');
    await click('导入 CSV');
    await page.locator('input[type=file]').setInputFiles({
      name:file.suggestedFilename(), mimeType:'text/csv',
      buffer,
    });
    await dialog.locator('.import-grid .ag-row').first().waitFor();
    await close('确认导入');
    await wait(expected);
    console.log(route, 'CSV template and import passed');
  }

  await go('fixed/analysis');
  await wait('折旧与更新计划');
  await go('settings/analysis');
  await wait('分类使用情况 · 全部时间');
  await go('investments/analysis');
  await page.locator('.inv-filters .stat-select').nth(1).click();
  await page.locator('.q-item').getByText('股票A',{exact:true}).click();
  await page.locator('.stat-number').getByText('12,000.00').waitFor();
  await checkImports();
  await go('');
  await wait('财务总览');
  await page.setViewportSize({width:390, height:710});
  for (const route of ['investments/analysis','transactions/analysis','fixed/analysis','settings/analysis']) {
    await go(route);
    await page.locator('.stat-strip').waitFor();
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), route);
  }
  for (const [route, label] of [['transactions','收支记录'], ['fixed','固定资产'],
                                ['settings','分类'], ['investments/legacy','投资估值'], ['investments/trades','投资交易']]) {
    await go(route);
    await click('新增' + label);
    await dialog.waitFor();
    await page.waitForTimeout(350); // Finish the Quasar dialog transition before measuring.
    assert(await page.locator('.entry-body').evaluate(el => el.scrollWidth <= el.clientWidth + 1));
    assert(await page.locator('.entry-foot').evaluate(el => el.getBoundingClientRect().bottom <= innerHeight));
    await close('取消');
  }
  console.log('Dashboard and narrow screen dialogs passed');
}

(async () => {
  const browser = await chromium.launch({channel:'chrome', headless:true});
  try {
    const context = await browser.newContext({viewport:{width:1280, height:840}});
    const page = await context.newPage();
    page.setDefaultTimeout(6000);
    const errors = [];
    context.on('weberror', event => errors.push(event.error().message));
    context.on('console', message => {
      if (message.type() === 'error') errors.push(message.text());
    });
    await exercise(page);
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
