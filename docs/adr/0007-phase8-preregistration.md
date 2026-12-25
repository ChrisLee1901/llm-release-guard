# ADR 0007: Đăng ký trước cho dữ liệu lớn hơn và 25 bản mới (Task 8.1)

- **Ngày:** 2026-12-25. **Trạng thái:** đăng ký trước, viết và commit **trước khi chạy bất kỳ bản nào dưới đây**. Mục "Đăng ký trước" không được sửa sau khi có kết quả; thay đổi và kết quả ghi vào hai mục cuối.
- **Đã biết trước khi viết:** kết quả Phase 0 và v0.1 (ADR 0001, 0003), gồm độ dài câu trả lời của các bản `stable` trên dữ liệu cũ. Các mức `max_tokens` dưới đây chọn dựa vào đó: trên 600 câu `offline`, 148 câu trả lời của `massive-json/stable` dài hơn 24 token; trên 100 đoạn `wikilingua`, 52 bản tóm tắt dài hơn 128 token. Chưa có output nào của 25 bản mới, của ba bộ dữ liệu mới, hay của prompt `tool-call/v2`.
- Không dùng `truth`. Không dùng họ lỗi nào ở cột "Giữ kín" của Task 9.1.

## Đăng ký trước

### Dữ liệu

| Phần | Nguồn (ghim theo revision và SHA-256) | Số câu | Cách lấy |
|---|---|---|---|
| `offline` | MASSIVE, như v0.1 | 600 | không đổi |
| `xquad600` | XQuAD-vi | 600 | lấy ngẫu nhiên, seed 20261225 |
| `bfcl300` | BFCL v3 `simple`, `multiple`, `parallel`, `parallel_multiple` | 300 | 75 câu mỗi loại, cùng seed |
| `wikilingua300` | WikiLingua-vi | 300 | từ bài thứ 201 trở đi, mỗi bài một mục, cùng seed; không commit (CC BY-NC-SA) |

Cả ba bộ đủ số câu mục tiêu. Không câu hỏi (input) nào trùng với bộ 100 câu của v0.1; một đoạn văn XQuAD vẫn có thể xuất hiện ở cả hai bộ với câu hỏi khác. SHA-256 của từng file nằm trong `LOCKS` (`scripts/build_data.py`) và `data/splits/README.md`. Bộ 100 câu, contract và bản phát hành của v0.1 giữ nguyên.

### Ngưỡng

Luật: `margin` 0,05 khi có từ 600 câu, 0,08 khi có từ 300 câu. Dữ liệu và ngưỡng đổi nên đây là contract mới (`-v2`), không sửa đè contract cũ.

| Contract | Dữ liệu | n | Chỉ số chính | `margin` | `min_samples` | Lát cắt |
|---|---|---|---|---|---|---|
| `massive-json` (không đổi) | `offline` | 600 | `intent`, `slots_f1` | 0,05 | 300 | như ADR 0003 |
| `massive-intent` (không đổi) | `offline` | 600 | `match` | 0,05 | 300 | như ADR 0003 |
| `qa-short-v2` | `xquad600` | 600 | `f1` | 0,05 | 600 | không |
| `summary-free-v2` | `wikilingua300` | 300 | `ok` | 0,08 | 300 | không |
| `tool-call-v2` | `bfcl300` | 300 | `call` | 0,08 | 300 | bốn loại câu của BFCL |

`alpha` 0,05, `latency_p95_ratio` 1,5, `tokens_ratio` 1,5 và các tuỳ chọn chấm điểm giữ như v0.1.

`stable` của `qa-short-v2` và `summary-free-v2` gửi request giống hệt v0.1. `stable` của `tool-call-v2` dùng prompt `v2` (prompt cũ bảo gọi đúng một lần, trái với câu cần nhiều lời gọi), `max_tokens = 512` và `parallel_tool_calls = true`.

Ba contract `-v2` chưa có bản neo. Muốn có thì viết ADR mới theo ADR 0006.

### Bản lỗi mẫu cho `selftest`

Như v0.1, trên dữ liệu mới: `qa-short-v2/bad-no-context` (`82befe1fe6b0`), `summary-free-v2/bad-16-tokens` (`9dc24f228ff8`), `tool-call-v2/bad-renamed-tool` (`e83460c2eb61`). Không tính vào 15 bản lỗi bên dưới. `massive-json` và `massive-intent` giữ kết quả `selftest` của v0.1 vì không có gì đổi.

### 15 bản lỗi, mỗi contract ba họ

Họ theo bảng của Task 9.1: **A** thiếu nhãn, prompt mâu thuẫn, ví dụ sai; **B** giới hạn token, tham số lấy mẫu; **C** nén quá mức. Mỗi bản chỉ khác `stable` ở một chỗ.

| Contract | Họ | Bản | `release_id` | Khác `stable` ở đâu |
|---|---|---|---|---|
| `massive-json` | A | `bad-conflict` | `85abe80b93de` | thêm câu bảo luôn để `slots` rỗng và chọn `general_quirky` khi phân vân |
| | B | `bad-24-tokens` | `79e9c4b0679e` | `max_tokens` 256 → 24 |
| | C | `bad-iq2` | `3f3211c3b188` | `UD-IQ2_XXS` |
| `massive-intent` | A | `bad-conflict` | `5e94f46b04a1` | thêm câu bảo trả nhãn `*_query` cho yêu cầu thay đổi |
| | B | `bad-hot` | `1e32e879fcfa` | `temperature` 0 → 1,5 |
| | C | `bad-iq2` | `56b6d6980ac1` | `UD-IQ2_XXS` |
| `qa-short-v2` | A | `bad-conflict` | `639d2f20f38d` | thêm câu bảo viết đoạn năm câu, diễn đạt lại và giải thích |
| | B | `bad-hot` | `a4158c0c7c76` | `temperature` 0 → 1,5 |
| | C | `bad-q2` | `93c4b189740c` | `UD-Q2_K_XL` |
| `summary-free-v2` | A | `bad-conflict` | `db1411be1053` | thêm câu bảo viết danh sách mười bước kèm số phút |
| | B | `bad-128-tokens` | `4249ed612c44` | `max_tokens` 256 → 128 |
| | C | `bad-q2` | `5a77bfb8d760` | `UD-Q2_K_XL` |
| `tool-call-v2` | A | `bad-conflict` | `9c91e690c58a` | thêm câu bảo không gọi quá một lần |
| | B | `bad-64-tokens` | `595469fab346` | `max_tokens` 512 → 64 |
| | C | `bad-q2` | `6318a5c65bb3` | `UD-Q2_K_XL` |

### 10 bản vô hại, mỗi contract hai bản

| Contract | Bản | `release_id` | Khác `stable` ở đâu |
|---|---|---|---|
| `massive-json` | `good-10-examples` | `2bad679c307c` | 10 ví dụ thay cho 8 |
| | `good-q6` | `f98dc76be13d` | `Q6_K` thay cho `Q8_0` |
| `massive-intent` | `good-10-examples` | `a904f0049fc3` | 10 ví dụ thay cho 8 |
| | `good-reworded` | `ed7bdbaf59e4` | viết lại prompt, cùng chỉ dẫn |
| `qa-short-v2` | `good-reworded` | `21123584f31a` | viết lại prompt, cùng chỉ dẫn |
| | `good-q6` | `b0b529da58dc` | `Q6_K` thay cho `Q8_0` |
| `summary-free-v2` | `good-reworded` | `1dcf6cc23471` | viết lại prompt, cùng chỉ dẫn |
| | `good-q6` | `50e1227f9740` | `Q6_K` thay cho `Q8_0` |
| `tool-call-v2` | `good-reworded` | `615cf9cf4873` | viết lại prompt, cùng chỉ dẫn |
| | `good-q6` | `3b6980184287` | `Q6_K` thay cho `Q8_0` |

### Thế nào là đạt, thế nào là sót

Mỗi bản so với `stable` cùng contract, cùng dữ liệu, bằng `scripts/check_run.py`.

| Bản | `ROLLBACK` | `PROMOTE` | `HOLD` hoặc `PAUSE` |
|---|---|---|---|
| lỗi | bắt được | **bỏ sót** | giữ lại: không lọt, nhưng không tính là bắt được |
| vô hại | **chặn nhầm** | cho qua đúng | giữ lại: không tính là cho qua |

- **Contract đạt** khi `lrg selftest` cho `PROMOTE` với bản chạy lại và `ROLLBACK` với bản lỗi mẫu. Contract không đạt thì ghi "chưa đạt", không chỉnh để cho đạt.
- **Không có mức tối thiểu** cho số bản bắt được. Báo đủ 25 bản, nêu tên từng bản bị sót, chặn nhầm và giữ lại. Không bỏ, không thay bản nào.
- Kết quả tính như bảng trên. Bản bị `ROLLBACK` chỉ vì `latency_up` hoặc `tokens_up` (chất lượng không tụt) được liệt kê riêng.
- Rủi ro đã biết: tool call không đọc được thì không có độ trễ; quá 5% số cặp như vậy thì cổng cho `HOLD` `no_latency_data`, có thể làm `tool-call-v2` chưa đạt selftest. Giữ nguyên, không sửa sau khi thấy.
- Bản vô hại có output giống hệt `stable` ở mọi câu thì ghi "không thử được gì" và không tính là cho qua đúng.
- "Lỗi" và "vô hại" là theo cách tạo, chưa phải mức tụt đã được xác nhận trên dữ liệu khác. Bản lỗi có thể không tệ hơn thật, bản vô hại có thể tệ hơn thật. Nhãn không đổi theo kết quả; luôn ghi kèm mức chênh đo được và khoảng của nó.
- `temperature` 1,5 chạy đúng một seed (0), nên kết quả của hai bản `bad-hot` chỉ nói về seed đó.
- Chỉ chạy lại khi lỗi hạ tầng (timeout, server chết, tải hỏng), theo cơ chế của `Session`. Không chạy lại vì kết quả không như ý.
- Sau khi có kết quả: không đổi ngưỡng, prompt, dữ liệu hay cách chấm của các bản trên. Phát hiện lỗi trong code chấm thì ghi vào "Nhật ký", báo cả số trước và số sau khi sửa.

### Cách chạy

`python scripts/kaggle_run.py run`. `kaggle/jobs.json` giữ 22 việc của v0.1 và thêm 34 việc. Notebook gắn kết quả v0.1, và mã của 22 việc cũ không đổi (`kaggle/tests/v01_job_ids.json`), nên chúng được bỏ qua chứ không chạy lại.

Hệ quả: 10 bản mới của MASSIVE được so với `stable` chạy ở phiên trước, cùng loại GPU (T4), cùng bản llama.cpp và cùng file model. Output của `stable` trên `smoke` từng giống nhau 100/100 giữa hai phiên (Phase 0 và v0.1), còn p95 độ trễ là 287 và 270 ms. Vì vậy so chất lượng qua hai phiên là chấp nhận được; một `latency_up` ở 10 bản này phải ghi kèm là đo khác phiên. Ba contract `-v2` chạy cả hai bên trong cùng lượt.

Ước lượng: khoảng 1 giờ phiên GPU, trần khoảng 4,5 giờ nếu mọi câu đều viết tới hết `max_tokens`. Tính từ độ trễ trung bình mỗi câu của v0.1 (117 ms `massive-intent`, 180 ms `massive-json`, 219 ms `qa-short`, 391 ms `tool-call`, 891 ms `summary-free`), cộng khoảng 10 giây mở server mỗi việc và khoảng 7 phút chuẩn bị, chia cho hai GPU.

## Nhật ký

Chưa có thay đổi nào.

## Kết quả

Chạy ngày 2026-12-25, 2x Tesla T4 trên Kaggle (llama.cpp `b13701`), notebook build `e3bd3b3917df`, commit `75f771c`, không lỗi và không cảnh báo. Chấm bằng `scripts/check_run.py`.

**Selftest:** cả 8 contract đạt (bản chạy lại `PROMOTE`, bản lỗi mẫu `ROLLBACK`).

**25 bản đã đăng ký:**

| | Tổng | Đúng | Sai | Giữ lại |
|---|---|---|---|---|
| Bản lỗi | 15 | bắt được 12 | bỏ sót 3 | 0 |
| Bản vô hại | 10 | cho qua 9 | chặn nhầm 1 | 0 |

| Ca sai | Kết luận | Chênh lệch đo được [khoảng 90%] |
|---|---|---|
| `massive-intent/bad-conflict` | bỏ sót | `match` +0,010 [-0,003; +0,023] |
| `qa-short-v2/bad-hot` | bỏ sót | `f1` -0,008 [-0,029; +0,013] |
| `tool-call-v2/bad-conflict` | bỏ sót | `call` -0,010 [-0,024; +0,004] |
| `massive-json/good-q6` | chặn nhầm | `slots_f1` -0,013 [-0,022; -0,005], `intent` -0,003 [-0,012; +0,005] |

- Ba ca "bỏ sót" không tụt đo được ở chỉ số của contract (`match` +1,0; `f1` -0,8; `call` -1,0).
- `bad-hot` vẫn là bỏ sót thật: tỉ lệ output chứa đáp án giảm 0,798 xuống 0,697 (-10,2 điểm [-13,3; -7,0]), token recall giảm 6,9 điểm; `f1` không thấy vì `stable` trả lời dài. Đo sau khi chạy, không đăng ký trước. Chỉ một seed.
- `tool-call-v2/bad-conflict` gần như không đổi hành vi (279/300 câu giống; vẫn gọi nhiều công cụ ở 147/150 câu song song), nên nói ít về độ nhạy của cổng.
- Ca chặn nhầm là tụt nhỏ nhưng có thật trên bộ này (khoảng nằm hẳn dưới 0), dưới `margin`; luật `ROLLBACK` của cổng không xét độ lớn.
- Không bản nào bị `ROLLBACK` chỉ vì `latency_up` hoặc `tokens_up`. Không bản vô hại nào có output giống hệt bản cũ.
- `qa-short-v2/good-reworded` cao hơn bản cũ 27,9 điểm `f1`: prompt của `stable` không ép được trả lời ngắn (trung vị 18 từ, bản viết lại 3 từ). Điểm tăng chủ yếu do ngắn hơn; recall và tỉ lệ chứa đáp án lại giảm, tức `f1` ở contract này yếu khi phát hiện câu sai. Không sửa, vì đã thấy kết quả.
- `ok` của `summary-free-v2` chủ yếu đo việc bị cắt ở `max_tokens` và số bịa, không đo chất lượng tóm tắt.
- 10 bản mới của MASSIVE so với `stable` chạy ở phiên trước.
- Ngoài 25 bản: `massive-json/bad-wrong-template` trên `smoke` (100 câu) là `HOLD` `too_few_samples`, đúng thiết kế.
