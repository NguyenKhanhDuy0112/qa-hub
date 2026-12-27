# Playwright

## Cài một lần trong hub
`qa init` đã đặt sẵn `package.json` và `playwright.config.js`.
```
cd ~/qa-hub && npm run setup
```

## Viết spec
Đặt tại `projects/<slug>/specs/<tính năng>.spec.js`. **Tiêu đề phải có `[id-case]`** vì script dựa vào đó để chọn case và ghi kết quả. Case tạo mới thêm `@write`, case sửa/xóa thêm `@change`, để config chặn thêm một lớp và không tự chạy lại khi fail (case chỉ đọc được thử lại một lần). Nên để mỗi spec một id: nếu một id trong tiêu đề chưa được phép thì cả spec không chạy.
```js
const { test, expect } = require('@playwright/test');

test('[login-01] đăng nhập đúng', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('Email').fill(process.env.SHOP_USER);
  await page.getByLabel('Mật khẩu').fill(process.env.SHOP_PASS);
  await page.getByRole('button', { name: 'Đăng nhập' }).click();
  await expect(page).toHaveURL(/home/);
});

test('[order-03] tạo đơn @write', async ({ request }) => {
  const r = await request.post('/api/orders', { data: { name: 'QA_order' } });
  expect(r.status()).toBe(201);
});
```
- URL tương đối; `baseURL` lấy từ môi trường, nên một spec chạy được mọi môi trường. URL có đường dẫn con (`https://x.vn/app/`) thì để dấu `/` cuối và dùng `goto('login')` không có `/` đầu.
- Locator: `getByRole` / `getByLabel` / `getByTestId` trước, CSS sau cùng, tránh XPath theo vị trí.
- Chờ bằng `expect(...)`, không dùng `waitForTimeout`.
- Mỗi test tự lập: tự tạo dữ liệu. Không tự xóa trong `afterEach`/`afterAll`; xóa là việc phải được xác nhận, nên tách thành case riêng `@change`.

## Đăng nhập dùng chung
Đăng nhập nhiều lần vừa chậm vừa dễ bị khóa tài khoản. Lưu phiên vào `projects/<slug>/.auth/<env>.json`; config tự nạp nếu file tồn tại. Với SSO, OTP, captcha, để người dùng tự đăng nhập một lần:
```
npx playwright codegen --save-storage=projects/shop/.auth/uat.json https://uat.example.com
```
File phiên có giá trị như mật khẩu: đã gitignore, đừng đọc hay gửi đi. Test của chính trang đăng nhập cần phiên trống: `test.use({ storageState: { cookies: [], origins: [] } })`.

## Chạy và xem lỗi
```
qa run shop uat --feature login      # chỉ in lỗi, tự ghi kết quả
```
Không kết nối được hoặc lỗi chứng chỉ được ghi `blocked`. Khi fail, ảnh và trace nằm trong `test-results/`. Đọc thông báo lỗi trước, chỉ mở ảnh khi thông báo chưa đủ.
