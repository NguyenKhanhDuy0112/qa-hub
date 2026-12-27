// Dùng chung cho mọi dự án. `qa run` truyền biến môi trường vào đây.
const fs = require('fs');
const path = require('path');
const { defineConfig, devices } = require('@playwright/test');

const { QA_PROJECT, QA_ENV, QA_GREP, QA_BLOCK, QA_WRITES, QA_ON, QA_ALLOW_WRITE, QA_UPDATE_SNAPSHOTS, QA_JSON } = process.env;
if (!QA_PROJECT || !QA_ENV) throw new Error('Thiếu QA_PROJECT / QA_ENV, hãy chạy qua `qa run`');

const dir = path.join(__dirname, 'projects', QA_PROJECT);
const env = JSON.parse(fs.readFileSync(path.join(dir, 'project.json'), 'utf8')).envs[QA_ENV];
if (!env) throw new Error(`Dự án ${QA_PROJECT} không có môi trường ${QA_ENV}`);
const auth = path.join(dir, '.auth', `${QA_ENV}.json`);

// Khớp với VARIANTS trong qa.py. mobile, tablet chạy bằng Chromium nên không phải cài thêm.
const variants = {
  mobile: devices['Pixel 7'],
  tablet: devices['Galaxy Tab S4'],
  iphone: devices['iPhone 15'],
  firefox: devices['Desktop Firefox'],
  webkit: devices['Desktop Safari'],
};
const device = QA_ON ? variants[QA_ON] : devices['Desktop Chrome'];
if (!device) throw new Error(`Không có thiết bị/trình duyệt '${QA_ON}'`);

const allow = QA_ALLOW_WRITE === '1';
const only = QA_GREP || '.';
const writes = [QA_WRITES, '@write', '@change'].filter(Boolean).join('|');
const blocked = [
  // @change (sửa/xóa) bị chặn mọi nơi, @write (tạo mới) bị chặn trên prod
  ...(allow ? [] : [env.kind === 'prod' ? /@write|@change/ : /@change/]),
  // id chưa được phép chạy, kể cả khi nằm chung spec với id được phép
  ...(QA_BLOCK ? [new RegExp(QA_BLOCK)] : []),
];

module.exports = defineConfig({
  testDir: path.join(dir, 'specs'),
  outputDir: path.join(__dirname, 'test-results', `${QA_PROJECT}-${QA_ENV}${QA_ON ? `-${QA_ON}` : ''}`),
  snapshotPathTemplate: path.join(dir, 'snapshots', QA_ENV, `${QA_ON || 'desktop'}-{platform}`, '{testFileName}', '{arg}{ext}'),
  // thiếu ảnh chuẩn là fail, không tự tạo rồi coi như đạt
  updateSnapshots: QA_UPDATE_SNAPSHOTS === '1' ? 'changed' : 'none',
  workers: 2,
  reporter: QA_JSON ? [['json', { outputFile: QA_JSON }]] : 'line',
  use: {
    ...device,
    baseURL: env.url,
    ignoreHTTPSErrors: env.insecure === true,
    storageState: fs.existsSync(auth) ? auth : undefined,
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'read', retries: 1, grep: new RegExp(only), grepInvert: [...blocked, new RegExp(writes)] },
    // chạy lại là ghi dữ liệu lần nữa, nên case có ghi chỉ chạy đúng một lần
    { name: 'write', retries: 0, grep: new RegExp(`(?=.*(?:${only}))(?=.*(?:${writes}))`, 's'), grepInvert: blocked },
  ],
});
