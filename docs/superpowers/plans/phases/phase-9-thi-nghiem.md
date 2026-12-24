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

- [ ] Bản giữ kín phải là biến thể chưa từng chạy: không dùng khuôn `[INST]` (Phase 0) hay nhóm `calendar` (Phase 0, 3, 7). `protocol.md` nói rõ hai họ này đã được thấy ở Phase 0, chỉ biến thể là mới.
- [ ] "Ví dụ gắn nhãn sai" cần một trường mới `prompt.examples_file`, tính vào `release_id` theo nội dung file.
- [ ] 20 bản vô hại cùng tỉ lệ chỉnh/giữ kín: viết lại prompt, đổi số ví dụ (6 hoặc 10 thay cho 8), nén nhẹ, đổi tham số không ảnh hưởng, chạy lại. Tối đa 3 bản có output giống hệt bản cũ (ở Phase 0, chạy lại cho 100/100 câu giống từng ký tự, nên cổng không thể sai với chúng). Báo tỉ lệ chặn nhầm cả khi tính và khi bỏ các bản này.
- [ ] Bản có lấy mẫu ngẫu nhiên chạy một seed, ghi trước trong `protocol.md`.
- [ ] Bốn cổng: (1) chỉ sống/chết; (2) thêm lỗi, độ trễ, token; (3) điểm trung bình tụt quá 5 điểm thì gỡ; (4) cổng của repo.
- [ ] Nhãn thật: mức tụt trên 1.000 câu `truth` (MASSIVE); nhóm khác dùng phần dữ liệu chưa từng dùng, ít hơn thì ghi rõ. Tụt > 5 điểm ở **bất kỳ** chỉ số chính nào là xấu, < 2 điểm ở **mọi** chỉ số chính là tốt, còn lại là vùng xám. Dùng cùng chỉ số theo câu với cổng, kèm khoảng tin cậy của mức tụt.
- [ ] Nhãn vận hành, tách khỏi nhãn chất lượng: p95 hoặc token trung bình trên `truth` vượt `[limits]` là "vượt giới hạn". Bản tốt về chất lượng nhưng vượt giới hạn mà bị gỡ vì `latency_up`/`tokens_up` thì đếm riêng, không tính là chặn nhầm; không vượt mà vẫn bị gỡ thì là chặn nhầm. Giữ nguyên tỉ lệ 1,5, không loại bản nào vì độ trễ sau khi đã chạy.
- [ ] Ghi dự đoán trước khi chạy, lấy từ `docs/gate-power.md`: bản "tốt" tụt thật 1-2 điểm vẫn hay bị gỡ. Chặn nhầm báo tách hai nhóm: tụt ≤ 0 điểm và tụt từ trên 0 tới dưới 2 điểm.
- [ ] Commit và gắn tag `protocol-v1` **trước** khi chạy bản giữ kín. Đổi sau đó phải ghi lý do công khai.

### Task 9.2: Chạy trên Kaggle 🤖

**Files:** Create `experiments/gate/{run.py,jobs.json}`, `kaggle/experiment.ipynb`

- [ ] Khối lượng tối đa nếu cả 40 bản dùng cỡ MASSIVE: 136.000 lượt. Hai GPU làm song song:
  - 40 × (600 offline + 1.000 truth) = 64.000 lượt, chia đôi → 32.000 lượt mỗi GPU.
  - 40 × 900 thăm dò, bản cũ và bản mới chạy cùng lúc → 36.000 lượt mỗi GPU.
- [ ] Tổng 68.000 lượt mỗi GPU. Theo số đo Phase 0 (0,185-0,264 giây mỗi lượt) là 3,5-5 giờ; tới 10,2 giờ nếu 10 bản ngoài MASSIVE luôn viết đủ 256 token. Dự trù 1-2 phiên. Không bật traffic mô phỏng ở phần này, vì con số trên chưa tính nó.
- [ ] Dừng ở 11:30 và chạy tiếp bằng `Session`; bỏ qua mọi file đã xong. Một lần canary không chia qua hai phiên.
- [ ] Trước phiên dài, chạy thử 2 bản trọn vẹn để bắt lỗi sớm: một bản MASSIVE và một bản của nhóm viết dài nhất (`summary-free`), cả hai thuộc phần dùng để chỉnh. Tính lại tổng giờ từ hai bản này.
- [ ] Chế độ thí nghiệm cho bản bị chặn offline vẫn đi vào canary, để đo riêng từng lớp. Cờ này không có trong CLI thường.
- [ ] Dự kiến vượt 30 giờ GPU (hạn mức một tuần) thì giảm `truth` xuống 600 câu trước khi khoá protocol, không cắt giữa chừng.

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
