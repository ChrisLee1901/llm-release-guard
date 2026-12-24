# Phase 3: Chạy model thật cho cả 4 nhóm

**Mục tiêu:** Bốn contract chạy với Qwen thật, mỗi contract đã qua `selftest`.
**Phụ thuộc:** Phase 1, 2. **Song song:** 3.1 ∥ 3.2; rồi 3.3; 3.4 cuối. Task 5.1 chạy ∥ được.
**Xong khi:** `lrg selftest` qua cho đủ 4 nhóm và có 8 bản ghi cho web.

## Cách chạy phase này bằng Sonnet

**Trước khi chạy:** Phase 1 và 2 đã merge vào `main`.

1. Mở terminal ở `D:\fpt\intern\llm-release-guard`, chạy `claude`, gõ `/model sonnet`.
2. Dán prompt:

```
Dùng skill superpowers:subagent-driven-development để thực thi
docs/superpowers/plans/phases/phase-3-chay-that.md.
Chỉ đọc: CLAUDE.md, docs/superpowers/plans/phases/00-shared.md và file phase này.
Chỉ mở spec/research khi một task ghi rõ cần, hoặc khi plan chưa rõ.
Làm trên nhánh `phase-3` tách từ main (hoặc nhánh `task-<id>` nếu chạy song song bằng worktree).
Tự làm hết, kể cả push, merge vào main, tạo repo, gắn tag và chạy Kaggle, theo mục
"Tự làm và khi nào hỏi" trong 00-shared.md. Chỉ hỏi tôi ở step có nhãn 👤.
Đánh dấu [x] từng step khi xong. Commit theo từng task.
Xong phase thì tự merge vào main.
```

3. Phase chưa xong mà mở session mới: dán lại đúng prompt trên, thêm dòng "Làm tiếp từ step chưa đánh dấu".
4. Xong phase: gõ `/clear`. Chạy `/graphify . --update` nếu repo đã có `graphify-out/`. Sang phase kế theo bản đồ trong mục lục plan.

---

### Task 3.1: Chuẩn bị dữ liệu 🤖

**Files:** Create `scripts/build_data.py`, `data/splits/*.jsonl`, `data/splits/README.md`, `data/ATTRIBUTION.md`; Test `tests/test_data.py`

- [ ] MASSIVE: chuyển logic từ Phase 0, sinh đủ các phần trong `00-shared.md`.
- [ ] XQuAD-vi 100 câu (`short_text`), WikiLingua-vi 100 đoạn (`free_text`), BFCL loại `simple` 100 câu (gọi công cụ, tiếng Anh): ghép `possible_answer/` theo `id`, đổi kiểu `dict` thành `object`, đổi dấu chấm trong tên hàm thành `_` ở cả câu hỏi lẫn đáp án. Phase 8 sẽ tăng số lượng.
- [ ] Test: các phần không giao nhau theo `id` và theo câu đã chuẩn hoá; chạy lại cho file giống từng byte; mỗi nguồn có tên, link, giấy phép, và thay đổi đã làm trong `ATTRIBUTION.md`.
- [ ] Đọc lại trang giấy phép gốc của từng bộ trước khi commit phần trích. Chưa rõ thì chỉ commit script tải, không commit dữ liệu.

### Task 3.2: Runner 🤖

**Files:** Create `src/lrg/run/{prompt,client,runner,server}.py`, `scripts/fetch_model.py`, `kaggle/src/run.py`, `kaggle/run.ipynb`, `tests/fakes/llama.py`; Test `tests/run/`
**Consumes:** `load_release`, `release_id`, `Row`.
**Produces:** `build_messages(release, item, examples) -> list[dict]`; `run_split(release, items, base_url, out: Path) -> RunSummary`; context manager `llama_server(release, port) -> str` trả URL.

- [ ] Server giả nói đúng giao thức OpenAI, điều khiển được: trả lời đúng/sai theo `id`, trễ, lỗi 500, đóng kết nối. Trả cả `timings` để thử được ca chậm.
- [ ] Test: bị ngắt sau 40/100 câu rồi chạy lại → chỉ gọi 60 câu còn lại; file đầu ra ghi `release_id`, khác `release_id` thì từ chối ghi tiếp; timeout 30 s thành `error="timeout"`, không dừng cả lượt.
- [ ] Test: lệnh dựng server có đủ cờ bắt buộc trong `00-shared.md`; hash model sai → từ chối chạy.
- [ ] `run.ipynb` nhận danh sách việc `jobs.json` (`release`, `split`), chia cho 2 GPU, xuất `results.zip`. Dùng `Session` để dừng và chạy tiếp. Phase 8 và 9 dùng lại notebook này.
- [ ] `fetch_model.py` ghi vào file tạm rồi đổi tên sau khi khớp hash.

### Task 3.3: Bốn contract và bản lỗi mẫu 🤖

**Files:** Create `contracts/{massive-json,massive-intent,qa-short,summary-free,tool-call}.toml`, `releases/<contract>/{stable,bad-*}.toml`, `prompts/**`

- [ ] `massive-json` và `tool-call` thuộc `structured`; `massive-intent` thuộc `exact`.
- [ ] Bản lỗi mẫu: `massive-*` **nửa nhãn**: chỉ còn 30 nhãn trong prompt, `examples = 0`, và schema riêng có `enum` đúng 30 nhãn đó; 30 nhãn bị bỏ chiếm ít nhất 40% số câu `smoke`. Nếu còn ví dụ truy hồi thì model vẫn đoán được nhãn bị bỏ, nên bắt buộc `examples = 0`. Các nhóm khác: `qa-short` không đưa đoạn văn vào prompt; `summary-free` giới hạn 16 token; `tool-call` đổi tên công cụ trong mô tả.
- [ ] Contract có 100 câu đặt `min_samples = 100` và `margin = 0.10`; README ghi các contract này chỉ bắt được lỗi lớn. Contract nhỏ chỉ có một chỉ số chính.
- [ ] Chạy `run.ipynb` bằng `scripts/kaggle_run.py` cho mọi bản của task này. Chạy `lrg selftest` cho từng contract trên kết quả đó. Không qua thì sửa contract hoặc prompt trên dữ liệu gate, tuyệt đối không dùng `truth`. Ghi mọi lần sửa vào `docs/adr/0002-contracts.md`.

### Task 3.4: Tám bản ghi cho v0.1 🤖

**Files:** Create `scripts/export_replay.py`, `web/public/data/{index,<id>}.json`; Test `tests/test_replay.py`
**Produces:** `ReplayRecord` JSON: `{schema: 1, id, title: {vi, en}, contract, change: {vi, en}, recorded_at, hardware, verdict, failures: [{input, expected, stable, candidate}] (tối đa 20)}`.

- [ ] Ghi 8 ca: mỗi nhóm một bản lỗi; MASSIVE thêm một bản tốt, một bản Q2, một bản chỉ hỏng nhóm `calendar`, một bản cho kết luận `HOLD`. Kết quả thật không ra `HOLD` thì thay bằng ca khác, không dàn dựng.
- [ ] Test: mọi file khớp schema, tổng dưới 2 MB, không chứa đường dẫn máy hay tên người dùng Windows.
