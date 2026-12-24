# Phase 10 (tuỳ chọn): Kiểm định một bản LoRA

**Mục tiêu:** Cho model tự huấn luyện đi qua đúng trạm kiểm định này.
**Phụ thuộc:** v1.0. Hỏng ở bất kỳ bước nào thì dừng, v1.0 không bị ảnh hưởng.

## Cách chạy phase này bằng Sonnet

**Trước khi chạy:** v1.0 đã phát hành.

1. Mở terminal ở `D:\fpt\intern\llm-release-guard`, chạy `claude`, gõ `/model sonnet`.
2. Dán prompt:

```
Dùng skill superpowers:subagent-driven-development để thực thi
docs/superpowers/plans/phases/phase-10-lora.md.
Chỉ đọc: CLAUDE.md, docs/superpowers/plans/phases/00-shared.md và file phase này.
Chỉ mở spec/research khi một task ghi rõ cần, hoặc khi plan chưa rõ.
Làm trên nhánh `phase-10` tách từ main (hoặc nhánh `task-<id>` nếu chạy song song bằng worktree).
Tự làm hết, kể cả push, merge vào main, tạo repo, gắn tag và chạy Kaggle, theo mục
"Tự làm và khi nào hỏi" trong 00-shared.md. Chỉ hỏi tôi ở step có nhãn 👤.
Đánh dấu [x] từng step khi xong. Commit theo từng task.
Xong phase thì tự merge vào main.
```

3. Phase chưa xong mà mở session mới: dán lại đúng prompt trên, thêm dòng "Làm tiếp từ step chưa đánh dấu".
4. Xong phase: gõ `/clear`. Chạy `/graphify . --update` nếu repo đã có `graphify-out/`. Đây là phase cuối.

---

### Task 10.1: Huấn luyện 🤖

- [ ] Chạy trên Kaggle T4 x2, cùng quy tắc ở `00-shared.md`. Hết hạn mức thì chờ tuần sau, không mua thêm. Lưu checkpoint kèm trạng thái optimizer mỗi 30 phút để phiên sau train tiếp.
- [ ] Train trên `examples` (train của MASSIVE), không dùng dev và test. Lưu thêm một checkpoint sớm và một bản cố ý train trên nhãn xáo 30% làm bản lỗi.
- [ ] Thử chuyển định dạng **trước** khi train lâu: train 20 bước, đổi adapter sang GGUF, nạp vào llama-server, so 10 câu với bản gốc. Không chạy được thì dừng phase.

### Task 10.2: Phát hành qua canary 🤖

- [ ] Thêm `lora = {file, sha256, scale}` vào `[model]` của release, tính vào `release_id`.
- [ ] Đưa 3 bản (LoRA tốt, checkpoint sớm, nhãn xáo) qua offline và canary. Ghi kết quả thật vào `docs/results.md`, tách khỏi thí nghiệm chính.
