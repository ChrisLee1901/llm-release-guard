# Phase 2: Bộ quyết định

**Mục tiêu:** Từ điểm theo cặp ra một trong 4 kết luận, có giải thích.
**Phụ thuộc:** 2.1-2.3 chỉ cần Task 1.1, làm ∥ 1.2-1.4. 2.4 cần 1.2, 1.3, 1.4. Trong phase làm tuần tự.
**Xong khi:** mô phỏng đạt tỉ lệ sai đã định và `lrg gate` chạy trên hai file mẫu.

## Cách chạy phase này bằng Sonnet

**Trước khi chạy:** Phase 1 đã merge vào `main`.

1. Mở terminal ở `D:\fpt\intern\llm-release-guard`, chạy `claude`, gõ `/model sonnet`.
2. Dán prompt:

```
Dùng skill superpowers:subagent-driven-development để thực thi
docs/superpowers/plans/phases/phase-2-quyet-dinh.md.
Chỉ đọc: CLAUDE.md, docs/superpowers/plans/phases/00-shared.md và file phase này.
Chỉ mở spec/research khi một task ghi rõ cần, hoặc khi plan chưa rõ.
Làm trên nhánh `phase-2` tách từ main (hoặc nhánh `task-<id>` nếu chạy song song bằng worktree).
Tự làm hết, kể cả push, merge vào main, tạo repo, gắn tag và chạy Kaggle, theo mục
"Tự làm và khi nào hỏi" trong 00-shared.md. Chỉ hỏi tôi ở step có nhãn 👤.
Task 2.1-2.3: giao thêm một subagent opus kiểm lại công thức và số liệu trước khi đánh dấu xong.
Đánh dấu [x] từng step khi xong. Commit theo từng task.
Xong phase thì tự merge vào main.
```

3. Phase chưa xong mà mở session mới: dán lại đúng prompt trên, thêm dòng "Làm tiếp từ step chưa đánh dấu".
4. Xong phase: gõ `/clear`. Chạy `/graphify . --update` nếu repo đã có `graphify-out/`. Sang phase kế theo bản đồ trong mục lục plan.

---

### Task 2.1: Khoảng tin cậy theo cặp 🤖

**Files:** Create `src/lrg/core/stats.py`; Test `tests/core/test_stats.py`
**Produces:** `paired_interval(deltas: Sequence[float], alpha: float) -> tuple[float, float, float]` trả `(mean, low, high)`, mỗi phía một mức alpha.

Công thức: `se = sqrt(max(Σ(d-mean)², 1)) / n`; `low/high = mean ∓ z(1-alpha)·se`, `z` lấy từ `statistics.NormalDist`. Chặn dưới bằng 1 để dữ liệu toàn hoà không cho khoảng rộng bằng 0.

- [x] Test với `n=300`, `alpha=0.05`, sai số `1e-3`: 
  - toàn 0 → `(0, -0.0055, 0.0055)`.
  - 30 câu tụt, 0 câu tăng → mean `-0.1`, high `-0.0715`.
  - 22 tụt, 16 tăng → mean `-0.02`, low `-0.0537`, high `0.0137`.
- [x] `n=0` → `ValueError`.
- [x] Ghi `# shortcut:` xấp xỉ chuẩn, cần `min_samples` ≥ 100; muốn n nhỏ hơn thì đổi sang phép kiểm chính xác.

### Task 2.2: Cổng offline 🤖

**Files:** Create `src/lrg/core/gate.py`; Test `tests/core/test_gate.py`
**Produces:** `decide_scores(contract: Contract, pairs: Sequence[ScoredPair], *, stable_id: str, candidate_id: str, anchor: Sequence[ScoredPair] | None = None) -> Verdict`. Hàm này chỉ nhìn điểm; mô phỏng, canary và phân tích đều gọi nó. Test dựng `ScoredPair` trực tiếp.

Thứ tự luật, gặp luật nào trước thì dừng:

1. Tỉ lệ dòng của bản cũ có `stable_error` (timeout, 5xx, mất kết nối; **không** tính `hard_fail`) ≥ 5% → `PAUSE`, `infra_unhealthy`.
2. `n < min_samples` → `HOLD`, `too_few_samples`.
3. Với `m` chỉ số chính cộng 1 chỉ số lỗi (1 = không lỗi, không `hard_fail`): `high < 0` ở mức `alpha/(m+1)` → `ROLLBACK`, `worse:<metric>` hoặc `errors_up`.
4. p95 độ trễ hoặc trung bình token vượt tỉ lệ trong `[limits]` → `ROLLBACK`, `latency_up` hoặc `tokens_up`. p95 lấy theo hạng gần nhất như Phase 0, chỉ trên các cặp có đủ số của cả hai bản. Thiếu số liệu (quá 5% số cặp không lỗi) thì không `PROMOTE`: `HOLD`, `no_latency_data` hoặc `no_tokens_data` (sửa khi review, ADR 0002).
5. Lát cắt có từ 30 câu, kiểm "tệ hơn" theo Holm trên mọi lát cắt → `HOLD`, `slice_drop:<slice>`.
6. Có bản neo: neo lỗi ≥ 5% → `HOLD`, `infra_unhealthy`; neo ít hơn `min_samples` → `HOLD`, `too_few_samples`; `low ≤ -margin` so với neo → `HOLD`, `anchor_drop:<metric>`.
7. Mọi chỉ số chính có `low > -margin` ở mức `alpha` → `PROMOTE`, `not_worse`, trừ khi bản cũ có điểm ≤ `margin` (không thể tụt quá `margin` nên không chứng minh được gì). Còn lại → `HOLD`, `inconclusive:<metric>`.

- [x] Test một ca cho mỗi luật với `n=300`: 30/0 → `ROLLBACK`; 22/16 → `HOLD` `inconclusive`; giống hệt → `PROMOTE`; `n=50` → `HOLD`; cả hai lỗi 10% → `PAUSE`; candidate thiếu 40 câu → `ROLLBACK`; trung bình ổn nhưng một lát cắt 40 câu tụt 15 câu, các lát cắt khác tăng bù 15 câu → `HOLD` `slice_drop`; p95 gấp đôi → `ROLLBACK` `latency_up`.
- [x] Test bản cũ có 10% `hard_fail` nhưng không lỗi hạ tầng, bản mới giống hệt → `PROMOTE`, không `PAUSE`.
- [x] Test lý do: `reasons` không rỗng ở mọi kết luận.

### Task 2.3: Mô phỏng tỉ lệ sai 🤖

**Files:** Create `scripts/simulate_gate.py`; Test `tests/core/test_gate_simulation.py`

- [x] Seed cố định, 800 lần mỗi ca, `n=600`, 10% câu đổi kết quả, một chỉ số chính, không lát cắt, chỉ số lỗi không đổi. Assert: không đổi → `ROLLBACK` ≤ 7%; `PROMOTE` ≥ 85%; tụt 10 điểm → `ROLLBACK` ≥ 99%; tụt đúng 5 điểm → `PROMOTE` ≤ 7%.
- [x] Assert thêm với hai chỉ số chính (đúng cấu hình `massive-json`), `n=600`, không đổi, 2% và 20% câu đổi kết quả: `ROLLBACK` ≤ 7% ở cả hai.
- [x] Script (ghi đè `min_samples` theo từng `n`) in bảng theo `n` ∈ {100, 300, 600, 900} và mức tụt ∈ {0, 1, 2, 3, 5, 10, 20}, cho một và hai chỉ số chính, ở 10% câu đổi; thêm bảng `n=600` ở 2%, 5% và 20% câu đổi (bỏ ô có mức tụt lớn hơn tỉ lệ đổi). Ghi `docs/gate-power.md`, nêu rõ ngay đầu: bản tụt thật 1-2 điểm bị gỡ khá thường xuyên, vì phép kiểm "tệ hơn" so với 0 (ADR 0002). Không sửa luật để số này đẹp hơn. Phải xong trong khoảng một phút.

### Task 2.4: `decide`, `lrg gate` và `lrg selftest` 🤖

**Files:** Modify `src/lrg/cli.py`, `src/lrg/core/gate.py`; Create `src/lrg/core/report.py`, `examples/{stable,good,bad}.jsonl`; Test `tests/test_cli.py`
**Produces:** `score_pairs(contract, pairs: list[tuple[Row, Row]]) -> list[ScoredPair]`; `decide(contract, pairs, *, stable_id, candidate_id, anchor=None) -> Verdict` = `score_pairs` rồi `decide_scores`; `find_failures(contract, pairs, limit: int) -> list[Failure]`; `verdict_json(v) -> str`; `verdict_markdown(v, failures: Sequence[Failure], lang: Literal["vi","en"]) -> str`.

- [x] Test mã thoát 0, 1, 2, 3 đúng bảng CLI; lỗi đầu vào in ra stderr có số dòng, không in traceback.
- [x] `selftest` qua khi chạy lại cho `PROMOTE` **và** bản lỗi cho `ROLLBACK`; còn lại thoát 1 và nói vế nào hỏng.
- [x] Markdown có: kết luận, một câu giải thích, bảng chỉ số kèm khoảng, tối đa 5 câu bị sai. Output của model đặt trong code fence dài hơn chuỗi backtick dài nhất trong output.
