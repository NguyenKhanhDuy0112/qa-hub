# Quy tắc của repo

Xem `git remote get-url origin` để biết đang ở đâu:
- **Trùng `repo` trong `.claude/skills/qa-autotest/template.json`** → đây là repo template, làm theo phần dưới.
- **Khác, hoặc chưa có origin** → đây là hub test của người dùng: dùng skill `qa-autotest`, bỏ qua phần dưới, và không sửa skill tại đây (sửa ở template rồi `qa upgrade`).

## Khi sửa repo template

Repo này public và nhiều hub lấy bản mới từ đây. `qa` = `python3 .claude/skills/qa-autotest/scripts/qa.py`.

1. **Không đưa dữ liệu thật vào:** `projects/` chỉ có `.gitkeep`. Ví dụ dùng "Shop", `example.com`, `ABC-12`; không dùng tên khách hàng, URL nội bộ, email hay tài khoản thật.
2. **Sửa đúng chỗ, đủ cặp:** các file ở gốc (`README.md`, `package.json`, `playwright.config.js`, `.mcp.json`, `.gitignore`, `.claude/settings.json`) phải giống hệt bản mẫu trong `.claude/skills/qa-autotest/assets/hub/`.
3. **Sửa hành vi thì sửa cả tài liệu và test:** `SKILL.md` hoặc `references/`, README nếu người dùng thấy khác, và một test trong `scripts/test_qa.py`. Sửa lỗi thì thêm test tái hiện lỗi đó.
4. **Không nới lỏng lớp an toàn** (chặn `writes`, prod, quét bí mật, `permissions`) nếu người dùng chưa đồng ý rõ ràng.
5. **Luôn tối ưu token, không cần được nhắc:**
   - `SKILL.md` nạp mỗi lần dùng nên chỉ chứa điều cần ở mọi lần; phần ít dùng để trong `references/`. Thêm một ý thì xem có ý nào bỏ hoặc gộp được. `qa check` chặn khi vượt ngân sách ký tự (`BUDGET` trong `qa.py`); đừng nâng ngân sách để né.
   - Lệnh mới chỉ in phần cần để quyết định bước kế: danh sách đi qua `capped()`, nói rõ còn bao nhiêu, không in JSON hay log thô.
   - Việc lặp lại hoặc máy tính làm được thì đưa vào script, đừng bắt Claude đọc rồi tự suy ra.
   - Không đổi độ an toàn hay tính trung thực của kết quả lấy ít token hơn.
6. **Giữ tương thích:** hub cũ vẫn phải đọc được `project.json`, `cases.json`, `runs/`. Trường mới phải có giá trị mặc định. `qa.py` chỉ dùng thư viện chuẩn, chạy được trên Python 3.8 và Windows.
7. **Tăng `version`** trong `template.json`, so với bản đã push gần nhất:
   - `x.y.Z`: sửa lỗi, sửa chữ. `x.Y.0`: thêm tính năng. `X.0.0`: người dùng phải tự làm gì đó sau khi cập nhật.
8. **Ghi `CHANGELOG.md`** (trong thư mục skill) mục `## <version>` ở trên cùng: người dùng được gì, có cần làm gì không (ví dụ chạy lại `npm run setup`).
9. **Kiểm tra trước khi push:** `npm run test:skill` và `qa check` đều phải đạt. Chưa `npm run setup` thì các test Playwright bị bỏ qua, phải nói rõ điều đó.
10. **Commit và push chỉ khi người dùng yêu cầu.** `qa sync` sẽ dừng nếu thiếu bước 2, 7, 8 hoặc vượt ngân sách ở bước 5; `git push` thì không chặn, nên phải chạy `qa check` trước.
