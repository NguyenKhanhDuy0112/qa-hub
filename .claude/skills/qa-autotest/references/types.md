# Các loại test

Khai `type` khi thêm case: `ui` (mặc định), `api`, `a11y`, `visual`, `perf`, `security`. Lọc bằng `qa plan|run|cases ... --type api`. Chỉ đọc mục cần dùng. Quy tắc dữ liệu (`writes`, `@write`, `@change`) áp dụng cho mọi loại.

Chọn loại theo rủi ro, đừng làm đủ bộ cho mọi tính năng:

| Tính năng có | Nên thêm |
|---|---|
| Tính toán, quyền, trạng thái | `api` trước, `ui` một đường chính |
| Trang công khai, form cho nhiều người dùng | `a11y`, `--on mobile` |
| Giao diện hay vỡ khi sửa CSS | `visual` cho vài màn hình ổn định |
| Dữ liệu cá nhân, nhiều vai trò | `security` |
| Trang bị than chậm | `perf` |

## Thiết bị và trình duyệt
`qa run shop uat --type ui --on mobile`. Có `mobile`, `tablet` (Chromium, không cần cài thêm), `iphone`, `firefox`, `webkit` (cài một lần: `npm run setup -- firefox webkit`). Kết quả lưu riêng từng loại, nên `plan`, `log` cũng phải kèm `--on`. Đây là giả lập, không thay được máy thật; ghi rõ điều đó khi báo cáo.

## API (`api`)
```js
test('[order-01] đơn hàng trả đúng cấu trúc và tổng tiền', async ({ request }) => {
  const r = await request.get('/api/orders/QA_1');
  expect(r.status()).toBe(200);
  const b = await r.json();
  expect(b).toMatchObject({ id: expect.any(String), items: expect.any(Array) });
  expect(b.total).toBe(b.items.reduce((s, i) => s + i.price * i.qty, 0));
});
```
Ngoài đường chính: thiếu trường, sai kiểu, không token, token vai trò khác, phân trang ở biên. Lỗi phải trả 4xx có thông báo, không phải 500. POST sai dữ liệu vẫn có thể ghi được nếu app thiếu kiểm tra, nên khai `writes: "create"`.

## Giao diện khi API lỗi hoặc chậm (`ui`)
Giả lập ngay trong trình duyệt, không đụng server:
```js
await page.route('**/api/orders*', r => r.fulfill({ status: 500, json: { message: 'lỗi' } })); // hoặc json: [] / r.abort()
await page.goto('/orders');
await expect(page.getByText('Không tải được')).toBeVisible();
```
Cũng dùng `page.route` để chặn request ghi khi chỉ cần kiểm tra form: xác nhận payload gửi đi đúng mà không tạo dữ liệu thật.

## Accessibility (`a11y`)
```js
const { AxeBuilder } = require('@axe-core/playwright');

test('[home-02] không có lỗi a11y nghiêm trọng', async ({ page }) => {
  await page.goto('/');
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze();
  const bad = violations.filter(v => ['serious', 'critical'].includes(v.impact));
  expect(bad.map(v => `${v.id} x${v.nodes.length}: ${v.nodes[0].target}`)).toEqual([]);
});
```
Axe chỉ bắt được một phần lỗi. Kiểm tra thêm bằng tay: đi hết luồng chính bằng Tab/Enter/Esc, focus nhìn thấy được, zoom 200% không mất nội dung. Không kết luận "đạt chuẩn WCAG" chỉ từ kết quả axe.

## So ảnh giao diện (`visual`)
```js
await expect(page).toHaveScreenshot('home.png', { fullPage: true, animations: 'disabled',
  maxDiffPixelRatio: 0.01, mask: [page.getByTestId('clock')] });
```
- Lần đầu chưa có ảnh chuẩn thì fail. Xem giao diện, người dùng đồng ý rồi mới `qa run ... --id home-03 --update-snapshots`. Không cập nhật ảnh chỉ để test xanh.
- Ảnh chuẩn nằm ở `projects/<slug>/snapshots/`, được đưa lên git: dùng dữ liệu test, che dữ liệu thật bằng `mask`. Ảnh tách theo hệ điều hành, nên máy Mac và Windows cần ảnh riêng.

## Hiệu năng một trang (`perf`)
```js
test('[home-04] trang chủ tải dưới 3 giây', async ({ page }) => {
  const ms = [];
  for (let i = 0; i < 3; i++) {
    await page.goto('/', { waitUntil: 'load' });
    ms.push(await page.evaluate(() => performance.getEntriesByType('navigation')[0].loadEventEnd));
  }
  expect(ms.sort((a, b) => a - b)[1], `các lần đo: ${ms.map(Math.round)}`).toBeLessThan(3000);
});
```
Ngưỡng lấy từ yêu cầu hoặc hỏi người dùng, đừng tự đặt. Số đo phụ thuộc máy và mạng, nên ghi điều kiện đo. **Test tải (nhiều người dùng ảo) có thể làm sập hệ thống:** không tự làm; phải có xác nhận về môi trường, số lượng và thời gian, và không chạy trên prod.

## Bảo mật cơ bản (`security`)
Chỉ trên hệ thống người dùng có quyền test, bằng tài khoản test của họ:
- Chưa đăng nhập mà mở URL/API nội bộ → 401/403 hoặc về trang đăng nhập.
- Tài khoản A đọc bản ghi của tài khoản test B bằng ID → bị từ chối.
- Vai trò thấp gọi thẳng API đọc của quản trị → 403, không chỉ ẩn nút.
- Nhập `<b>QA_x</b>` → hiện nguyên chữ (tạo dữ liệu, nên khai `writes`).
- Đăng xuất rồi bấm Back hoặc dùng lại phiên cũ → không xem được.
- Cookie phiên có `HttpOnly`, `Secure`; lỗi không lộ stack trace; phản hồi không trả thừa trường nhạy cảm.

Không dò mật khẩu, không quét tự động hàng loạt, không khai thác sâu. Thấy lỗ hổng thì dừng ở mức đủ chứng minh và báo. Đây không phải pentest; nói rõ khi báo cáo.

## Nhiều vai trò
Mỗi vai trò một phiên: `.auth/<env>.<vai trò>.json`.
```js
const auth = role => `${process.env.QA_AUTH_DIR}/${process.env.QA_ENV}.${role}.json`;
test.describe('nhân viên', () => {
  test.use({ storageState: auth('staff') });
  test('[report-02] không xem được báo cáo quản trị', async ({ request }) => {
    expect((await request.get('/api/admin/report')).status()).toBe(403);
  });
});
```

## File, nhiều tab, thời gian
```js
await page.getByLabel('Tệp').setInputFiles({ name: 'QA_a.csv', mimeType: 'text/csv', buffer: Buffer.from('a,b\n1,2') });

const dl = page.waitForEvent('download');           // đăng ký trước khi bấm
await page.getByRole('button', { name: 'Xuất' }).click();
const file = await (await dl).path();               // đọc nội dung, đừng chỉ kiểm tra có tải về

const pop = page.waitForEvent('popup');
await page.getByRole('link', { name: 'In' }).click();
await expect(await pop).toHaveURL(/print/);

await page.clock.setFixedTime(new Date('2026-02-28T23:59:00+07:00')); // chỉ đổi giờ trình duyệt, không đổi giờ server
test.use({ locale: 'vi-VN', timezoneId: 'Asia/Ho_Chi_Minh' });        // đặt ở đầu file
```
Upload lên server là tạo dữ liệu: khai `writes: "create"`.

## Ngoài phạm vi
App điện thoại native (iOS/Android) cần Appium hoặc máy thật, skill này không chạy được; vẫn dùng `case-add` và `qa log` để quản lý test tay. Phần mềm Windows: `references/remote.md`.
