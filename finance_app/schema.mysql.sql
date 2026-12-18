-- MySQL 8.4. Statement delimiter is a semicolon, no destructive migrations.
CREATE TABLE IF NOT EXISTS categories (
  id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  kind VARCHAR(8) NOT NULL,
  name VARCHAR(191) NOT NULL,
  UNIQUE KEY category_key (kind, name),
  CHECK (kind IN ('收入','支出')),
  CHECK (CHAR_LENGTH(TRIM(name)) > 0)
) ENGINE=InnoDB COMMENT='收支分类';

CREATE TABLE IF NOT EXISTS tx (
  id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  kind VARCHAR(8) NOT NULL,
  day DATE NOT NULL,
  amount DECIMAL(15,2) NOT NULL,
  currency CHAR(3) NOT NULL,
  category VARCHAR(191) NOT NULL,
  account VARCHAR(255),
  description TEXT,
  necessary TINYINT NOT NULL DEFAULT 0,
  INDEX tx_date (day, id),
  INDEX tx_summary (currency, kind, day),
  CONSTRAINT tx_category FOREIGN KEY (kind, category)
    REFERENCES categories (kind, name) ON UPDATE CASCADE ON DELETE RESTRICT,
  CHECK (amount > 0),
  CHECK (necessary IN (0,1))
) ENGINE=InnoDB COMMENT='日常收入与支出';

CREATE TABLE IF NOT EXISTS investments (
  id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(191) NOT NULL,
  category VARCHAR(191) NOT NULL,
  currency CHAR(3) NOT NULL,
  cost DECIMAL(15,2) NOT NULL,
  value DECIMAL(15,2) NOT NULL,
  updated DATE NOT NULL,
  notes TEXT,
  INDEX valuation_history (name, currency, updated, id),
  CHECK (cost >= 0 AND value >= 0)
) ENGINE=InnoDB COMMENT='投资估值历史';

CREATE TABLE IF NOT EXISTS trades (
  id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(191) NOT NULL,
  currency CHAR(3) NOT NULL,
  day DATE NOT NULL,
  action VARCHAR(16) NOT NULL,
  quantity DECIMAL(19,6) NOT NULL DEFAULT 0,
  price DECIMAL(19,6) NOT NULL,
  fee DECIMAL(15,2) NOT NULL DEFAULT 0,
  notes TEXT NOT NULL,
  INDEX trade_history (name, currency, day, id),
  CHECK (action IN ('买入','卖出','更新市价','分红','手续费')),
  CHECK (price > 0 OR (price = 0 AND action = '更新市价')),
  CHECK ((action IN ('买入','卖出') AND quantity > 0 AND fee >= 0)
         OR (action NOT IN ('买入','卖出') AND quantity = 0 AND fee = 0))
) ENGINE=InnoDB COMMENT='投资交易与市价记录';

CREATE TABLE IF NOT EXISTS fixed (
  id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(191) NOT NULL,
  category VARCHAR(191) NOT NULL,
  purchased DATE NOT NULL,
  price DECIMAL(15,2) NOT NULL,
  life DECIMAL(15,2) NOT NULL,
  residual DECIMAL(15,2) NOT NULL DEFAULT 0,
  replacement DATE NULL,
  target DECIMAL(15,2) NOT NULL DEFAULT 0,
  status VARCHAR(16) NOT NULL DEFAULT '使用中',
  INDEX replacement_plan (status, replacement),
  CHECK (price > 0 AND life > 0 AND residual BETWEEN 0 AND price AND target >= 0),
  CHECK (replacement IS NULL OR replacement >= purchased),
  CHECK (status IN ('使用中','已出售','已报废'))
) ENGINE=InnoDB COMMENT='固定资产与更新计划';
