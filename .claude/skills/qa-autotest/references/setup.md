# Cài đặt hub, dự án, máy mới

## Tạo hub
Cách thường dùng: từ repo template trên GitHub bấm **Use this template** > tạo repo **Private** > clone về (README phần A). Không bấm Fork, vì fork của repo public cũng là public.

Không dùng GitHub, máy đầu tiên:
```
qa init                       # tạo ~/qa-hub, git init
```
Muốn đồng bộ nhiều máy: người dùng tạo một repo git **private**, rồi `git -C ~/qa-hub remote add origin <url>` và `qa sync`. Hỏi người dùng trước lần push đầu tiên.

`init` cũng chép skill, `.mcp.json` (Playwright MCP), `.claude/settings.json` (cấm đọc file bí mật, hỏi lại trước khi chạy `--allow-write`) và README vào hub; chạy lại trong hub có sẵn thì chỉ thêm file còn thiếu. Sau đó `npm run setup` trong hub, người dùng khởi động lại VS Code và chấp nhận MCP `playwright`. Kiểm tra bằng cách xem có công cụ trình duyệt của Playwright không; chưa có thì hướng dẫn theo README phần F.

Máy khác:
```
qa init --clone <url>         # lấy lại toàn bộ trí nhớ
```
Sau đó chép `.env.<env>` sang bằng kênh an toàn (chúng không nằm trong git), và chạy `npm run setup` trong hub.

Đầu phiên làm việc có remote thì `qa sync` để lấy bản mới. Script tìm hub theo thứ tự: `--hub`, biến `QA_HUB`, thư mục hiện tại trở lên, `~/.qa-hub-path`, `~/qa-hub`.

## Thêm dự án
Hỏi gộp một lần những gì còn thiếu: tên, URL từng môi trường, có cần VPN không, repo ở đâu. Thiếu môi trường nào thì bỏ qua, thêm sau.
```
qa project shop --name "Shop ABC" --alias "abc shop" --stack "Next.js + NestJS" --default-env uat
qa env shop uat  --url https://uat.example.com --vpn "VPN công ty" --vars SHOP_USER,SHOP_PASS
qa env shop prod --url https://example.com
```
- `kind` (dev/uat/prod) suy từ tên môi trường; tên lạ như `preview2` thì phải truyền `--kind`. Môi trường chạy trên dữ liệu thật thì đặt `--kind prod` dù tên là gì.
- Server nội bộ dùng chứng chỉ tự ký: hỏi người dùng rồi thêm `--insecure yes`. Đừng bật cho trang công khai, vì lỗi chứng chỉ ở đó là bug thật.
- `--note` để ghi lưu ý chung ("reset DB mỗi đêm").
- Chạy lại lệnh với tham số khác để sửa; tham số không truyền thì giữ nguyên. Alias được cộng dồn.
- `--vars` là **tên** biến. Người dùng tự tạo `projects/<slug>/.env.uat`:
  ```
  SHOP_USER=...
  SHOP_PASS=...
  ```

Nhiều khách hàng dùng chung một nền tảng nhưng khác phiên bản/source: tạo mỗi khách một dự án, vì hành vi và kết quả khác nhau.

## Dùng trong chat web hoặc điện thoại
Phiên chat chạy trên máy chủ, không thấy ổ đĩa máy người dùng trừ khi thư mục được kết nối. Theo thứ tự:
1. Thư mục hub đã kết nối → dùng thẳng ở đó.
2. Có quyền vào repo git của hub → clone về.
3. Người dùng đính kèm file zip của hub → giải nén, `qa --hub <thư mục> ...`.
4. Không có gì → `qa init` trong thư mục làm việc, và nói rõ trí nhớ này là tạm.

Trường hợp 3 và 4: cuối phiên chạy `qa pack` và gửi file zip cho người dùng, nếu không trí nhớ sẽ mất.

Môi trường cần VPN hoặc localhost chỉ test được từ máy của người dùng.
