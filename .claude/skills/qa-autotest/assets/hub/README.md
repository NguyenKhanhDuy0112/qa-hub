# QA Hub

Nơi lưu dự án, môi trường, tính năng, test case và kết quả test. Claude làm việc với thư mục này qua skill **qa-autotest**.

> **Đây là repo template (public), không chứa dữ liệu test.** Mỗi người hoặc mỗi nhóm tạo một repo **private** riêng từ template này rồi test trong đó. Không ghi mật khẩu vào bất kỳ file nào ngoài `.env.*`.

```
template (public)  --Use this template-->  hub của bạn (private): skill + projects/
        \-------------- qa upgrade ------------^   chỉ cập nhật skill, không đụng projects/
```

## A. Máy đầu tiên

**1. Cài phần mềm:** VS Code, Google Chrome, Git, Python 3.8+, Node.js bản LTS.
- Mac: `xcode-select --install` cài sẵn Git và Python.
- Windows: khi cài Python, tick "Add Python to PATH".

**2. Cài Claude:** trong VS Code, mở Extensions, tìm **Claude Code** của Anthropic, cài và đăng nhập.

**3. Tạo hub riêng.** Trên trang GitHub của template, bấm **Use this template** > **Create a new repository**, chọn **Private**. **Đừng bấm Fork**, vì fork của repo public cũng là public. Rồi mở Terminal:
```
git clone <link repo private của bạn> qa-hub
cd qa-hub
npm run setup
```
Không thấy nút đó: tạo repo private trống, clone template, rồi chạy `git remote set-url origin <link repo private của bạn>`.

**4. Mở thư mục `qa-hub` bằng VS Code** (File > Open Folder), mở Claude. Nếu được hỏi có tin thư mục này và có cho phép MCP **playwright** không, chọn đồng ý. Rồi dán:
> Dùng qa-autotest, chạy init cho hub này và kiểm tra Playwright MCP đã kết nối chưa.

Dự án của công ty hoặc khách hàng: hỏi trước xem có được lưu trên GitHub không.

### Playwright MCP là gì?
Nó cho Claude mở trình duyệt, bấm, điền và đọc trang web. Cấu hình nằm sẵn trong `.mcp.json`, nên **không cần gõ lệnh cài MCP**. Gõ `/mcp` trong Claude để xem trạng thái. Nếu không thấy, cài tay rồi khởi động lại VS Code (lệnh này cần Claude Code bản terminal):
```
claude mcp add playwright -- npx @playwright/mcp@latest
```
Khi trang cần đăng nhập, bạn tự nhập mật khẩu trong cửa sổ trình duyệt mà Claude mở.

## B. Máy thứ hai trở đi (hub private đã có trên GitHub)

1. Làm bước 1 và 2 ở phần A.
2. Chạy:
   ```
   git clone <link repo private của bạn> qa-hub
   cd qa-hub
   npm run setup
   ```
3. Làm bước A4.
4. Tạo lại các file `.env.*`, vì chúng không nằm trên GitHub.

## C. Thêm dự án

> Thêm dự án Shop, uat là https://..., prod là https://..., cần VPN. Tài khoản test dùng biến SHOP_USER, SHOP_PASS.

Tự tạo file `projects/shop/.env.uat`, không gửi mật khẩu vào chat:
```
SHOP_USER=...
SHOP_PASS=...
```

## D. Câu nói hằng ngày

| Muốn | Nói với Claude |
|---|---|
| Bắt đầu / kết thúc ngày | "đồng bộ hub" |
| Test theo task | "Test đăng nhập Shop trên uat theo task ABC-12: ..." |
| Test nhanh | "smoke Shop uat" |
| Test trên điện thoại | "test đăng nhập Shop trên uat bằng mobile" (hoặc iphone, firefox, webkit) |
| Test loại khác | "test API / accessibility / so ảnh giao diện / tốc độ / bảo mật cơ bản cho Shop" |
| Test lại lỗi | "retest các case đang fail của Shop trên uat" |
| Xem đã test gì | "Shop đã test gì rồi?" |
| Xem việc dở | "dự án nào đang dở?" |
| Lấy bản mới của skill | "cập nhật qa-autotest từ template" |
| Sang chat mới | "Dùng qa-autotest, tiếp tục Shop" |
| Dặn dò lâu dài | "Lưu quy tắc cho dự án Shop: ..." |

Chat dài thì tốn token: khi Claude báo, mở chat mới (hoặc gõ `/clear`) và dùng câu "tiếp tục".

## E. Quy tắc dữ liệu

| Thao tác | dev / uat | prod |
|---|---|---|
| Xem, đọc | Được | Được |
| Tạo mới dữ liệu test (`QA_`) | Được | Phải hỏi |
| Sửa, xóa, ghi thẳng vào DB | Phải hỏi | Phải hỏi |

Nên cấp cho Claude tài khoản DB chỉ có quyền đọc và tài khoản test ít quyền.

## F. Gặp lỗi

| Hiện tượng | Cách xử lý |
|---|---|
| Claude không nhận ra skill | Phải mở đúng thư mục `qa-hub`, không mở thư mục cha. Khởi động lại VS Code |
| `/mcp` không có playwright, hoặc báo lỗi | Chạy `npm run setup` trong `qa-hub`, khởi động lại VS Code, đồng ý khi được hỏi |
| MCP báo không tìm thấy Chrome | Cài Google Chrome |
| "chưa cài Playwright" | Chạy `npm run setup` trong `qa-hub` |
| "chưa cài trình duyệt cho iphone/firefox/webkit" | Chạy `npm run setup -- firefox webkit` |
| "Lỗi chứng chỉ" trên server nội bộ | Nói "server này dùng chứng chỉ tự ký, bỏ qua lỗi chứng chỉ" |
| "không vào được https://..." | Bật VPN, thử mở trang bằng trình duyệt |
| "origin đang là repo template" khi đồng bộ | Tạo repo private riêng, chạy `git remote set-url origin <link>` |
| "nghi có bí mật" khi đồng bộ | Thay mật khẩu/token bằng tên biến, ví dụ `$SHOP_PASS`. Mật khẩu giả thì thêm chú thích `qa-ok` ở cùng dòng |

## G. Cập nhật từ template

Repo của bạn không tự thay đổi khi template có bản mới. Khi bạn nói "đồng bộ hub", Claude sẽ báo nếu có bản mới; bạn đồng ý thì Claude mới cập nhật.

- Chỉ skill và file cấu hình được thay, `projects/` giữ nguyên.
- File cấu hình bạn đã tự sửa được giữ lại và liệt kê để gộp tay.
- **Người bảo trì template:** làm theo `CLAUDE.md`. Quan trọng nhất là tăng `version` và ghi `CHANGELOG.md`, nếu không các hub sẽ không được báo.

## H. Có gì trong repo

| Đường dẫn | Là gì |
|---|---|
| `.claude/skills/qa-autotest/` | Bộ quy tắc và script. Cập nhật bằng `qa upgrade`, đừng sửa trực tiếp trong hub |
| `.claude/settings.json` | Cấm Claude đọc file bí mật, hỏi bạn trước khi chạy case sửa/xóa |
| `CLAUDE.md` | Quy tắc cho Claude khi sửa repo template; hub test bỏ qua |
| `.mcp.json` | Cấu hình Playwright MCP |
| `playwright.config.js`, `package.json` | Cấu hình chạy test tự động |
| `projects/` | Dữ liệu từng dự án |
