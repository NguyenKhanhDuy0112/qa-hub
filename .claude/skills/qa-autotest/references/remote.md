# Test qua cửa sổ Remote Desktop (computer use)

Chỉ dùng khi không có cách nào tốt hơn (đường hầm SSH, Playwright chạy ngay trên server), hoặc khi test phần mềm Windows. Mỗi bước tốn một ảnh, và mọi cú bấm có thể rơi nhầm chỗ, nên làm chậm và chắc.

## Trước khi bắt đầu
- Người dùng tự đăng nhập mọi lớp remote và ứng dụng, tự nhập mật khẩu/OTP. Hỏi một lần xem bên quản lý server đã đồng ý chưa, vì ảnh màn hình được gửi ra ngoài để xử lý.
- Chụp một ảnh và xác nhận **đang đứng ở đúng server, đúng môi trường** qua tên máy, URL hoặc tiêu đề ứng dụng. Hai lớp remote nhìn rất giống nhau. Không xác định được thì dừng và hỏi.
- Ghi tên máy và cách nhận biết môi trường vào `--note` của môi trường để lần sau dùng lại.

## Khi thao tác
- Trước cú bấm quan trọng, xem lại ảnh mới nhất; màn hình đã đổi hoặc còn đang tải thì chụp lại, không bấm theo ảnh cũ.
- Sau khi gõ, kiểm tra ô nhập hiện đúng chữ, nhất là tiếng Việt có dấu.
- Tránh phím tắt hệ thống (Alt+F4, Ctrl+W, phím Windows, Delete): chúng có thể tác động nhầm lớp remote.
- Không bấm Enter hay nút mặc định trong hộp thoại chưa đọc hết. Hộp thoại xóa/ghi đè/lưu bất ngờ → bấm Hủy hoặc dừng lại hỏi.
- Chỉ ở trong ứng dụng cần test. Không mở công cụ quản trị DB, Services, Registry, PowerShell trên server.
- Bấm nhầm thì dừng, nói rõ đã bấm gì, đừng tự sửa.

## Tiết kiệm và ghi kết quả
- Phóng vào vùng cần xem thay vì chụp cả màn hình. Gộp các bước chắc chắn, chụp ở điểm cần kiểm tra.
- Chỉ chạy case P1 hoặc case người dùng chọn; chạy hết regression kiểu này quá tốn.
- Mất kết nối, màn hình khóa → `blocked`. Chữ mờ không đọc được → chưa kết luận, đừng ghi `pass`.
- Ghi bằng `qa log`. Vị trí nút không lưu theo tọa độ mà theo mô tả ("nút Lưu, góc phải dưới màn hình Đơn hàng").
