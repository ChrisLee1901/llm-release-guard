# Phase 9: Thí nghiệm và ra mắt v1.0

**Mục tiêu:** Trả lời bằng số: cổng bắt được bao nhiêu bản xấu, chặn nhầm bao nhiêu bản tốt, có hơn cách đơn giản không.
**Phụ thuộc:** Phase 6, 7, 8. **Song song:** tuần tự 9.1 → 9.2 → 9.3 → 9.4; việc viết README ∥ 9.2.
**Xong khi:** bảng kết quả tái tạo được từ dữ liệu trong repo, tag `v1.0.0`.

## Cách chạy phase này bằng Sonnet

**Trước khi chạy:** Phase 6, 7 và 8 đã merge vào `main`.

1. Mở terminal ở `D:\fpt\intern\llm-release-guard`, chạy `claude`, gõ `/model sonnet`.
2. Dán prompt:

```
Dùng skill superpowers:subagent-driven-development để thực thi
docs/superpowers/plans/phases/phase-9-thi-nghiem.md.
Chỉ đọc: CLAUDE.md, docs/superpowers/plans/phases/00-shared.md và file phase này.
Chỉ mở spec/research khi một task ghi rõ cần, hoặc khi plan chưa rõ.
Làm trên nhánh `phase-9` tách từ main (hoặc nhánh `task-<id>` nếu chạy song song bằng worktree).
Tự làm hết, kể cả push, merge vào main, tạo repo, gắn tag và chạy Kaggle, theo mục
"Tự làm và khi nào hỏi" trong 00-shared.md. Chỉ hỏi tôi ở step có nhãn 👤.
Task 9.1 và 9.3: giao thêm một subagent opus kiểm lại công thức và số liệu trước khi đánh dấu xong.
Đánh dấu [x] từng step khi xong. Commit theo từng task.
Xong phase thì tự merge vào main.
```

3. Phase chưa xong mà mở session mới: dán lại đúng prompt trên, thêm dòng "Làm tiếp từ step chưa đánh dấu".
4. Xong phase: gõ `/clear`. Chạy `/graphify . --update` nếu repo đã có `graphify-out/`. Sang phase kế theo bản đồ trong mục lục plan.

---

### Task 9.1: Khoá thiết kế trước khi chạy 🤖, subagent `opus` duyệt

**Files:** Create `experiments/gate/{protocol.md,releases/*.toml}`

- [ ] 40 bản: 30 bản MASSIVE, 10 bản chia cho ba nhóm còn lại.

| Họ lỗi (20 bản) | Dùng để chỉnh | Giữ kín |
|---|---|---|
| Thiếu nhãn, prompt mâu thuẫn, ví dụ gắn nhãn sai | 5 | |
| Giới hạn token, tham số lấy mẫu | 4 | |
| Nén quá mức | 3 | |
| Sai chat template | | 3 |
| Prompt cũ lệch schema | | 3 |
| Hỏng riêng một nhóm câu | | 2 |

- [ ] 20 bản vô hại cùng tỉ lệ chỉnh/giữ kín: viết lại prompt, đổi thứ tự ví dụ, nén nhẹ, đổi tham số không ảnh hưởng, chạy lại.
- [ ] Bốn cổng: (1) chỉ sống/chết; (2) thêm lỗi, độ trễ, token; (3) điểm trung bình tụt quá 5 điểm thì gỡ; (4) cổng của repo.
- [ ] Nhãn thật: mức tụt trên 1.000 câu `truth` (MASSIVE); nhóm khác dùng phần dữ liệu chưa từng dùng, ít hơn thì ghi rõ. Tụt > 5 điểm là xấu, < 2 điểm là tốt, còn lại là vùng xám.
- [ ] Commit và gắn tag `protocol-v1` **trước** khi chạy bản giữ kín. Đổi sau đó phải ghi lý do công khai.

### Task 9.2: Chạy trên Kaggle 🤖

**Files:** Create `experiments/gate/{run.py,jobs.json}`, `kaggle/experiment.ipynb`

- [ ] Khối lượng tối đa nếu cả 40 bản dùng cỡ MASSIVE: 136.000 lượt. Hai GPU làm song song:
  - 40 × (600 offline + 1.000 truth) = 64.000 lượt, chia đôi → 32.000 lượt mỗi GPU.
  - 40 × 900 thăm dò, bản cũ và bản mới chạy cùng lúc → 36.000 lượt mỗi GPU.
- [ ] Tổng 68.000 lượt mỗi GPU. Ở mức **giả định** 1 giây mỗi lượt là khoảng 19 giờ, tức 2 phiên. Thay bằng độ trễ đo ở Phase 0.
- [ ] Dừng ở 11:30 và chạy tiếp bằng `Session`; bỏ qua mọi file đã xong. Một lần canary không chia qua hai phiên.
- [ ] Trước phiên dài, chạy thử 2 bản trọn vẹn để bắt lỗi sớm.
- [ ] Chế độ thí nghiệm cho bản bị chặn offline vẫn đi vào canary, để đo riêng từng lớp. Cờ này không có trong CLI thường.
- [ ] Dự kiến vượt 50 giờ GPU thì giảm `truth` xuống 600 câu trước khi khoá protocol, không cắt giữa chừng.

### Task 9.3: Phân tích 🤖

**Files:** Create `experiments/gate/analyze.py`, `docs/results.md`; Test `tests/test_analyze.py`

- [ ] Với mỗi cổng: bắt đúng, bỏ sót, chặn nhầm, `HOLD`, kèm khoảng Wilson 95%; tách bản chỉnh và bản giữ kín; tách theo nhóm output; vùng xám để riêng.
- [ ] Test Wilson: 0/20 → cận trên khoảng 16,1%; 20/20 → cận dưới khoảng 83,9%.
- [ ] Lấy mẫu lại từ output đã ghi để vẽ đường "số câu ↔ khả năng bắt lỗi", không cần gọi model thêm.
- [ ] Đo thời gian rollback: trung vị và lớn nhất.
- [ ] Mục "Cổng sai ở đâu": liệt kê từng ca bỏ sót và chặn nhầm. Cổng (3) thắng thì viết đúng như vậy ngay đầu trang.
- [ ] Giao subagent `opus` kiểm lại số từ dữ liệu gốc trước khi công bố.

### Task 9.4: Ra mắt v1.0 🤖

- [ ] Web: thêm dòng thời gian canary (weight, điểm, kết luận) và trang kết quả.
- [ ] README: bảng kết quả lên đầu, sơ đồ kiến trúc (skill `diagram-design`), GIF rollback, giới hạn.
- [ ] Ảnh Docker lên GHCR; thử từ thư mục sạch, tải ảnh **không đăng nhập**. Ảnh còn private mà không đổi được bằng lệnh thì 👤 bấm đổi sang public một lần.
- [ ] Đủ điều kiện ở `00-shared.md` thì gắn tag `v1.0.0`. Dòng CV, điền số thật: *"Built a canary release system for self-hosted LLMs with automatic rollback; caught X/N harmful releases with Y/M false rollbacks across 4 output types."*
