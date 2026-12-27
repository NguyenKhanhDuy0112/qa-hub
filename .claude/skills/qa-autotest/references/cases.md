# Thiết kế test case

## Chọn case
Từ mỗi tiêu chí AC: một case đường chính, rồi chỉ thêm case có khả năng lộ lỗi *riêng*:
- Dữ liệu: trống, biên (0, 1, tối đa, quá tối đa), sai định dạng, tiếng Việt có dấu, trùng.
- Quyền: chưa đăng nhập, sai vai trò, xem dữ liệu người khác qua URL/ID.
- Trạng thái: bấm hai lần, tải lại giữa chừng, quay lại, hết phiên, hai tab.
- Tích hợp: API lỗi hoặc chậm, tổng tiền/làm tròn, múi giờ.

Gộp biến thể cùng một logic vào một case. Mười case đáng giá hơn năm mươi case lặp. Bug đã sửa luôn để lại một case hồi quy.

Ưu tiên: `P1` hỏng là chặn nghiệp vụ (dùng cho smoke), `P2` quan trọng, `P3` phụ.

## Thêm case
Truyền mảng JSON qua stdin hoặc `--file`. Bỏ `id` để tự đánh số; có `id` thì cập nhật case đó (trường không truyền giữ nguyên).
```
qa case-add shop login <<'JSON'
[{"title":"Đăng nhập đúng","task":"ABC-12","ac":"AC1","pri":"P1",
  "steps":"mở /login > nhập tài khoản hợp lệ > Đăng nhập",
  "expect":"về /home, thấy tên người dùng","writes":false}]
JSON
```
- `expect` phải quan sát được. "Hoạt động đúng" không dùng được.
- `writes` cho biết case tác động dữ liệu thế nào:
  - `false`: chỉ đọc.
  - `"create"`: chỉ tạo mới dữ liệu test. Chạy được trên dev/uat, bị giữ lại trên prod.
  - `true`: sửa, xóa, hoặc gửi ra ngoài. Bị giữ lại trên **mọi** môi trường tới khi người dùng xác nhận. Bỏ trống hoặc không chắc cũng tính là `true`.
- `type`: `ui` (mặc định), `api`, `a11y`, `visual`, `perf`, `security`. Xem `references/types.md`.
- `task`, `ac` nối case với yêu cầu. `qa brief <dự án> --task T` sẽ báo AC chưa có case.
- Không ghi mật khẩu; viết `$SHOP_PASS`. Mật khẩu giả cho case nhập sai: thêm chú thích `qa-ok` trên cùng dòng để `qa check` bỏ qua. Không dùng nó cho mật khẩu thật.

## Phạm vi thường gặp
| Người dùng nói | Lệnh |
|---|---|
| "smoke uat" | `qa plan shop uat --pri P1` |
| "test task ABC-12" | `qa plan shop uat --task ABC-12`, thêm tính năng lân cận nếu bị ảnh hưởng |
| "retest bug" | `qa plan shop uat --failed` |
| "test trên điện thoại" | `qa plan shop uat --feature login --on mobile` |
| "test API" | `qa plan shop uat --type api` |
| "test lại hết" | `qa plan shop uat --all` |
| "test đi" (không rõ) | `qa plan shop uat`: case fail, chưa chạy, hoặc quá 14 ngày |

`qa run` nhận cùng các bộ lọc. Kết quả tính riêng theo môi trường: pass trên dev không có nghĩa là pass trên uat.
