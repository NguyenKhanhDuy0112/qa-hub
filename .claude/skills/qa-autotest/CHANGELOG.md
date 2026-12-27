# Thay đổi của template

Mỗi lần sửa template: tăng `version` trong `template.json` và thêm một mục ở đây, nếu không các hub sẽ không được báo.

## 1.2.0
- Tiết kiệm token: skill luôn tự chọn cách ít tốn nhất; mỗi danh sách in tối đa 30 mục, xem hết bằng `--limit 0`.
- Dành cho người bảo trì: `CLAUDE.md` ghi quy tắc sửa template. Trong repo template, `qa check` và `qa sync` báo khi quên tăng version, quên ghi changelog hoặc file mẫu bị lệch.
- Hub test không phải làm gì thêm.

## 1.1.0
- Thêm `qa upgrade` để hub lấy bản mới của template; `qa sync` báo khi có bản mới.
- `qa sync` không cho đẩy dữ liệu dự án lên repo template.

## 1.0.0
- Bản đầu tiên.
