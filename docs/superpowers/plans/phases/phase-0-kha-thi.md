# Phase 0: Thử khả thi với 100 câu trên Kaggle

**Mục tiêu:** Biết bằng số đo ý tưởng có khả thi không, trước khi dựng repo.
**Phụ thuộc:** không. **Song song:** 0.1 ∥ 0.2; rồi viết 0.3-0.5 vào cùng một notebook.
**Xong khi:** `docs/adr/0001-kha-thi.md` có số thật và kết luận GO, ADJUST hoặc NO-GO.
**Không cần:** Docker, GitHub, tải model về máy. 👤 chỉ đăng nhập Kaggle một lần.

Notebook tự chạy hết 0.3 → 0.5 theo luật đã ghi, không dừng để hỏi. Lỗi ở một model thì ghi lại và chạy tiếp model khác.

## Cách chạy phase này bằng Sonnet

**Trước khi chạy (một lần cho cả dự án):** 👤 gõ `uvx kaggle auth login` và đăng nhập trên trình duyệt. Tài khoản Kaggle cần đã xác minh số điện thoại để dùng GPU và Internet.

1. Mở terminal ở `D:\fpt\intern\llm-release-guard`, chạy `claude`, gõ `/model sonnet`.
2. Dán prompt:

```
Dùng skill superpowers:subagent-driven-development để thực thi
docs/superpowers/plans/phases/phase-0-kha-thi.md.
Chỉ đọc: CLAUDE.md, docs/superpowers/plans/phases/00-shared.md và file phase này.
Chỉ mở spec/research khi một task ghi rõ cần, hoặc khi plan chưa rõ.
Làm trên nhánh `phase-0` tách từ main (hoặc nhánh `task-<id>` nếu chạy song song bằng worktree).
Tự làm hết, kể cả push, merge vào main, tạo repo, gắn tag và chạy Kaggle, theo mục
"Tự làm và khi nào hỏi" trong 00-shared.md. Chỉ hỏi tôi ở step có nhãn 👤.
Nếu thư mục chưa có git: chạy `git init -b main`, tạo .gitignore (runs/, .env, *.gguf),
commit tài liệu hiện có vào main rồi mới tạo nhánh. Chưa tạo repo GitHub ở phase này.
Đánh dấu [x] từng step khi xong. Commit theo từng task.
Xong phase thì tự merge vào main.
```

3. Phase chưa xong mà mở session mới: dán lại đúng prompt trên, thêm dòng "Làm tiếp từ step chưa đánh dấu".
4. Xong phase: gõ `/clear`. Chạy `/graphify . --update` nếu repo đã có `graphify-out/`. Kết luận NO-GO thì dừng, không sang Phase 1.

---

### Task 0.1: Notebook, công cụ và model 🤖

**Files:** Create `kaggle/build_notebooks.py`, `kaggle/src/{session,phase0}.py`, `kaggle/phase0.ipynb`, `scripts/kaggle_run.py`; Test `kaggle/tests/{test_session,test_phase0,test_kaggle_run}.py`

- [ ] Notebook tải llama.cpp và GGUF vào `/kaggle/temp`, đối chiếu SHA-256 với Hugging Face:
  - `unsloth/Qwen3.5-0.8B-GGUF`: `Q8_0`, `UD-Q2_K_XL`
  - `unsloth/Qwen3.5-2B-GGUF`: `Q4_K_M`, `UD-Q2_K_XL`
  - `unsloth/Qwen3-1.7B-GGUF`: `Q4_K_M` (đối chứng, kiến trúc cũ hơn)
- [ ] Viết `scripts/kaggle_run.py <tên notebook>` theo mục Kaggle và "Dừng và chạy tiếp" trong `00-shared.md`. Test bằng lệnh `kaggle` giả: phiên một còn việc → phiên hai dùng notebook kia và gắn output phiên một; đang có lần chạy dở → không đẩy bản mới; notebook lỗi → tải log về và báo lỗi; phiên không tiến triển → dừng.
- [ ] Trước lần chạy thật, đẩy một notebook dưới 5 phút để xác nhận: thấy đủ 2 GPU, có Internet, notebook b đọc được output của a, tải kết quả về được. Hai notebook không gắn được nhau thì chuyển sang đưa kết quả qua một dataset private.
- [ ] Ô đầu chạy `llama-server --list-devices`. Không thấy đủ 2 GPU thì dừng ngay với thông báo rõ, để không phí hạn mức.
- [ ] Viết `session.py` theo mục "Dừng và chạy tiếp" trong `00-shared.md`. Test bằng đồng hồ giả và server giả:
  - tới 11:20 → không gửi câu mới; tới 11:30 → server đã tắt, có `results.zip` và `progress.json`.
  - lượt gọi bị treo lúc 11:25 → vẫn đóng gói xong trước 11:30.
  - ngắt ở câu 40/100 rồi chạy phiên hai → chỉ gọi 60 câu, tổng 100 `id` không trùng.
  - việc đã `.done` → 0 lượt gọi; `.done` sai hash → làm lại.
  - dòng cuối bị cắt giữa chừng → xoá và gọi lại đúng câu đó.
  - chia làm ba phiên → file cuối giống hệt khi chạy một phiên (cùng server giả).
- [ ] Trước khi giao cho người dùng: chạy toàn bộ luồng trên máy với server giả và 5 câu; mọi hàm chấm có test.

### Task 0.2: Chuẩn bị 100 câu 🤖

**Files:** Create `kaggle/src/data.py`, `kaggle/data/{smoke,examples}.jsonl` (nhúng vào notebook)

- [x] Tải `amazon-massive-dataset-1.1.tar.gz` (40 MB), lấy `vi-VN.jsonl`.
- [x] Bỏ trùng và chia theo bảng trong `00-shared.md`. Phần `smoke` lấy 100 câu dev theo tỉ lệ 18 nhóm.
- [x] Đổi `[time : bảy giờ sáng]` thành `{"time": ["bảy giờ sáng"]}`; slot lặp thì giữ thành danh sách.
- [x] Assert: đúng 100 dòng, `id` không trùng, không câu nào nằm trong `examples`, và hàm chuyển đổi biến `đặt báo thức lúc [time : chín giờ sáng]` thành `{"time":["chín giờ sáng"]}` (câu này không nằm trong dev, chỉ dùng để thử hàm).

### Task 0.3: Tìm đường ra JSON 🤖

Đây là rủi ro lớn nhất, làm trước khi đo hàng loạt. Dùng 5 câu cho mỗi model.

- [ ] Thử `/v1/chat/completions` với `response_format` dạng `json_schema` gửi theo từng request, `enable_thinking=false`.
- [ ] Nếu HTTP 400: thử `/completion` với `json_schema` và prompt tự dựng theo chat template.
- [ ] Nếu vẫn lỗi: thử không ép khuôn, chỉ dặn trong prompt.
- [ ] Ghi đường dùng được của từng model. Không đường nào chạy thì loại model đó.
- [ ] Gửi lại cùng một câu hai lần, ghi số token lấy từ cache. Kỳ vọng lớn hơn 0; bằng 0 thì ghi nhận độ trễ sẽ cao.

### Task 0.4: Chọn model và prompt 🤖

- [ ] Chạy 3 model × 3 prompt × 100 câu = 900 lượt: **P1** không ví dụ; **P2** 8 ví dụ cố định; **P3** 8 ví dụ gần nhất lấy từ `examples` (TF-IDF n-gram ký tự).
- [ ] Mỗi ô đo: intent accuracy, slot F1, khớp hoàn toàn, tỉ lệ JSON hợp lệ, độ trễ p50/p95, VRAM đỉnh.
- [ ] Chọn theo luật: trong các ô đạt mọi ngưỡng GO, lấy **model nhỏ nhất**, rồi prompt có intent accuracy cao nhất. Lý do: CI chạy bằng CPU và người tải Docker về cũng cần model nhẹ.
- [ ] Bật đồng thời hai server trên hai GPU (bản chọn và bản Q2 của nó), gửi 20 câu cho mỗi bên. So độ trễ với lúc chạy một mình: chênh trên 20% thì ghi nhận hai GPU ảnh hưởng nhau.

### Task 0.5: Bản tốt, bản lỗi và kết luận 🤖

- [ ] Với tổ hợp đã chọn, chạy thêm 100 câu cho từng bản:
  - **Tốt (3):** chạy lại y hệt; prompt viết lại cùng nghĩa; bản nén chất lượng cao hơn (tải thêm nếu cần, tối đa 2 GB).
  - **Lỗi (6):** **nửa nhãn** (chỉ còn 30 nhãn trong prompt, `examples = 0`, và schema riêng có `enum` đúng 30 nhãn đó; 30 nhãn bị bỏ chiếm ít nhất 40% số câu `smoke`); sai chat template; bản Q2; giới hạn 16 token; tham số mặc định của model card; hỏng riêng nhóm `calendar`.
- [ ] Tính kết luận bằng khoảng tin cậy theo cặp, công thức ở Task 2.1, alpha 0,05.
- [ ] Đối chiếu bảng. Ngưỡng là phán đoán ban đầu, **không sửa sau khi thấy kết quả**.

| Tiêu chí | GO | ADJUST | NO-GO |
|---|---|---|---|
| Intent accuracy | ≥ 65% | 45-65%: dùng P3 hoặc gộp còn 18 nhóm | < 45% ở mọi prompt |
| JSON hợp lệ | ≥ 98% | thấp hơn: đổi đường gọi hoặc model | không đường nào chạy |
| Câu đổi kết quả khi chạy lại | ≤ 2% | 2-5%: tắt cache prompt | > 5% sau khi đã tắt |
| Độ trễ p50 | ≤ 1,5 s | 1,5-3 s: đổi sang 0.8B | > 3 s |
| Bắt lỗi | ≥ 4/6 | 3/6 | ≤ 2/6 |
| Gỡ nhầm bản tốt | 0/3 | 1/3: chạy lại bản đó trên 100 câu dev khác (lấy từ `offline`), theo kết quả lần hai | ≥ 2/3 |

- [ ] Slot F1 dưới 40% thì bỏ `slots_f1` khỏi `primary`, chỉ báo cáo.
- [ ] Ghi ADR: bảng số, model, prompt, đường ra JSON, và **thời gian dự kiến của Phase 9** = số lượt gọi × độ trễ đo được, so với hạn mức GPU mỗi tuần.
- [ ] Subagent `opus` tính lại bảng từ dữ liệu thô. GO hoặc ADJUST thì tự đi tiếp và báo người dùng một đoạn ngắn. 👤 Chỉ khi NO-GO: dừng, đề xuất hướng khác, không sang Phase 1.

**Kỳ vọng thực tế:** 100 câu chỉ đủ thấy lỗi lớn. Bản hỏng riêng nhóm `calendar` nhiều khả năng bị bỏ sót, và điều đó là bình thường ở bước này.
