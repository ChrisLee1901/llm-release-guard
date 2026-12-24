# Phase 8: Làm sâu 4 nhóm output

**Mục tiêu:** Ba nhóm ngoài MASSIVE đủ dữ liệu để kết luận chắc hơn, và lõi chịu được dữ liệu thật của người khác.
**Phụ thuộc:** v0.1. **Song song:** cả phase ∥ Phase 6, 7; 8.1 ∥ 8.2 ∥ 8.3.
**Xong khi:** mọi contract đạt mức phát hiện công bố trong `docs/contracts.md`.

## Cách chạy phase này bằng Sonnet

**Trước khi chạy:** v0.1 đã phát hành. Chạy song song với Phase 6 và 7 được, mỗi phase một worktree.

1. Mở terminal ở `D:\fpt\intern\llm-release-guard`, chạy `claude`, gõ `/model sonnet`.
2. Dán prompt:

```
Dùng skill superpowers:subagent-driven-development để thực thi
docs/superpowers/plans/phases/phase-8-lam-sau.md.
Chỉ đọc: CLAUDE.md, docs/superpowers/plans/phases/00-shared.md và file phase này.
Chỉ mở spec/research khi một task ghi rõ cần, hoặc khi plan chưa rõ.
Làm trên nhánh `phase-8` tách từ main (hoặc nhánh `task-<id>` nếu chạy song song bằng worktree).
Tự làm hết, kể cả push, merge vào main, tạo repo, gắn tag và chạy Kaggle, theo mục
"Tự làm và khi nào hỏi" trong 00-shared.md. Chỉ hỏi tôi ở step có nhãn 👤.
Đánh dấu [x] từng step khi xong. Commit theo từng task.
Xong phase thì tự merge vào main.
```

3. Phase chưa xong mà mở session mới: dán lại đúng prompt trên, thêm dòng "Làm tiếp từ step chưa đánh dấu".
4. Xong phase: gõ `/clear`. Chạy `/graphify . --update` nếu repo đã có `graphify-out/`. Sang phase kế theo bản đồ trong mục lục plan.

---

### Task 8.1: Tăng dữ liệu 🤖

- [ ] XQuAD-vi 600 câu, WikiLingua-vi 300 đoạn, BFCL 300 câu gồm cả loại nhiều công cụ. Bộ nào không đủ thì dùng tối đa hiện có và ghi số thật.
- [ ] Đặt `margin = 0.05` khi có từ 600 câu, `0.08` khi có 300 câu. Chạy lại `selftest`.
- [ ] Mỗi contract thêm 3 bản lỗi khác họ và 2 bản vô hại. Chỉ lấy họ ở cột "Dùng để chỉnh" của Task 9.1; họ giữ kín để dành cho Phase 9. Bản vô hại phải đổi output của ít nhất một câu, vì chạy lại y hệt không thử được gì. Ghi bản nào bị bỏ sót.

### Task 8.2: Kiểm tra khó hơn 🤖

- [ ] `structured`: trường lồng nhau (`address.city`), danh sách không kể thứ tự, giá trị ngày giờ chuẩn hoá qua `options.normalize`, nhiều lệnh gọi công cụ, ca đúng ra không được gọi công cụ.
- [ ] `exact`: nhiều nhãn cùng đúng; đơn vị `%` và tiền Việt.
- [ ] `short_text`: câu không có đáp án, trả lời "không có" là đúng.
- [ ] `free_text`: tỉ lệ độ dài so với bản cũ, thuật ngữ bắt buộc, cụm từ cấm.
- [ ] Mỗi mục có ít nhất một ca đúng và một ca sai trong test. Thêm test thuộc tính: `evaluate` không bao giờ ném lỗi hay trả giá trị ngoài [0,1] với chuỗi ngẫu nhiên, kể cả emoji, ký tự điều khiển và chuỗi 1 MB.

### Task 8.3: Tụt dồn và lát cắt 🤖

- [ ] Bản neo: `releases/<contract>/anchor.toml`, chỉ đổi khi có ADR. Test 600 câu, 10% đổi kết quả: tổng tụt 2 điểm so với neo → qua luật neo; tụt 4 điểm → `HOLD` `anchor_drop`, vì không còn chứng minh được là dưới 5 điểm.
- [ ] Lát cắt dùng chung: câu không dấu, câu dài, câu có số. Người dùng tự gắn qua trường `slices`.
- [ ] `docs/contracts.md`: hướng dẫn thêm contract cho dữ liệu riêng trong 15 phút, có ví dụ đầy đủ. Giao một subagent mới, chỉ được đọc file này, làm theo từ đầu; sửa chỗ nó vướng.
