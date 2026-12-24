# ADR 0001: Kết quả thử khả thi (Phase 0)

- **Trạng thái:** đã chốt, **GO**. Ngày 2026-12-25 (phiên Kaggle 2026-12-24, 21:26-21:38 UTC).
- **Phần cứng:** Kaggle, 2 × Tesla T4 (15.360 MiB, driver 580.178.04). llama.cpp `b13701`, bản CUDA 12.8.
- **Dữ liệu:** `smoke`, 100 câu MASSIVE vi-VN lấy từ dev. Mọi con số dưới đây có n = 100, trừ chỗ ghi khác.
- **Code:** commit `11064d6`, notebook `952ab862c96e`. Hash model và gói llama.cpp nằm trong `env.json` của phiên chạy.
- **Kiểm lại:** một script riêng tính lại mọi bảng từ dữ liệu thô (31 việc, 1.934 dòng, đủ hash) và ra đúng các số của `scripts/analyze_phase0.py`. Script này chỉ dùng code của dự án để biết việc nào là bản nào.

## Kết luận

| Tiêu chí | Đo được | Ngưỡng GO | Mức |
|---|---|---|---|
| Intent accuracy | 78% | ≥ 65% | GO |
| JSON hợp lệ | 100% | ≥ 98% | GO |
| Câu đổi kết quả khi chạy lại | 0% | ≤ 2% | GO |
| Độ trễ p50 | 171 ms | ≤ 1,5 s | GO |
| Bắt lỗi | 5/6 | ≥ 4/6 | GO |
| Gỡ nhầm bản tốt | 0/3 | 0/3 | GO |

Không ngưỡng nào bị sửa sau khi có kết quả. Không cần bước chạy lại có điều kiện nào (tắt cache, `offline100`).

## Quyết định

- **Model:** `unsloth/Qwen3.5-0.8B-GGUF`, file `Qwen3.5-0.8B-Q8_0.gguf`, SHA-256 `0ad885ffd4bb022fc4f0d33a3308fa108ef8613159d3b3a67e23abca056b7a6c`.
- **Prompt:** P3, 8 ví dụ gần nhất trong `examples` (TF-IDF n-gram ký tự 2-4), ví dụ giống nhất đặt cuối. Nhãn và tên slot ở system message; ví dụ và câu hỏi ở user message.
- **Đường ra JSON:** `/v1/chat/completions`, `response_format` kiểu `json_schema` gửi theo từng request, `chat_template_kwargs = {"enable_thinking": false}`, `temperature = 0`, `presence_penalty = 0`, `seed = 0`, `max_tokens = 256`, `-c 4096`.
- **Chỉ số chính:** `intent` và `slots_f1`. Slot F1 (micro) của ô được chọn là 50%, trên mức 40% nên được giữ.

## Đường ra JSON (5 câu mỗi ô)

| Model | chat + schema | /completion + schema | chat, không ép khuôn | Token từ cache khi gửi lại |
|---|---|---|---|---|
| Qwen3.5-0.8B Q8_0 | 5/5 | 5/5 | 4/5 | 510 |
| Qwen3-1.7B Q4_K_M | 5/5 | 5/5 | 2/5 | 511 |
| Qwen3.5-2B Q4_K_M | 5/5 | 5/5 | 5/5 | 510 |

Không có HTTP 400. Lỗi ép schema của Qwen3.5 mà ta lo trước đó không xuất hiện ở bản llama.cpp này.

## Chọn model và prompt

| Model | Prompt | Intent | Slot F1 micro | Slot F1 TB câu | Khớp hoàn toàn | JSON | p50 ms | p95 ms | VRAM MiB |
|---|---|---|---|---|---|---|---|---|---|
| Qwen3.5-0.8B Q8_0 | P1 | 33% | 11,3% | 11,6% | 4% | 100% | 166 | 288 | 1.009 |
| | P2 | 44% | 3,6% | 31,3% | 12% | 100% | 143 | 216 | 1.009 |
| | **P3** | **78%** | **50,0%** | **57,2%** | **43%** | **100%** | **171** | **287** | **1.009** |
| Qwen3-1.7B Q4_K_M | P1 | 41% | 18,4% | 24,8% | 7% | 100% | 206 | 356 | 1.665 |
| | P2 | 49% | 22,1% | 32,5% | 14% | 100% | 197 | 371 | 1.665 |
| | P3 | 80% | 59,9% | 64,5% | 49% | 100% | 258 | 458 | 1.665 |
| Qwen3.5-2B Q4_K_M | P1 | 53% | 13,8% | 17,5% | 9% | 100% | 230 | 435 | 1.465 |
| | P2 | 57% | 21,1% | 34,3% | 15% | 99% | 291 | 539 | 1.465 |
| | P3 | 81% | 53,4% | 64,1% | 46% | 100% | 306 | 496 | 1.465 |

Chỉ ba ô P3 đạt mọi ngưỡng GO. Luật đã ghi là lấy model nhỏ nhất, nên chọn 0.8B. Hai model lớn hơn cao hơn 2-3 điểm intent trên cùng 100 câu, mức chênh mà n = 100 không phân định được.

VRAM đo một lần ngay sau khi nạp và làm nóng model, không phải đỉnh theo dõi liên tục.

**Hai GPU chạy cùng lúc** (20 câu mỗi bên): p50 của bản chọn 176 → 181 ms (+3,1%), của bản Q2 191 → 189 ms (-1,4%). Dưới mức 20%, coi như không ảnh hưởng nhau.

## Bản tốt và bản lỗi

Hiệu số so với bản đang dùng, tính bằng điểm phần trăm; trong ngoặc là khoảng tin cậy theo cặp ở mức 0,05/3 mỗi phía. Slot F1 ở đây là trung bình theo câu.

| Bản | Loại | Intent | Slot F1 | JSON hợp lệ | p95 so với bản cũ | Kết luận |
|---|---|---|---|---|---|---|
| Chạy lại y hệt | tốt | 0,0 [-2,1; +2,1] | 0,0 [-2,1; +2,1] | 100% | 0,98× | PROMOTE |
| Prompt viết lại | tốt | -1,0 [-5,8; +3,8] | +0,2 [-5,3; +5,6] | 100% | 1,02× | PROMOTE |
| Nén chất lượng cao hơn (UD-Q8_K_XL) | tốt | 0,0 [-2,1; +2,1] | +0,3 [-1,8; +2,4] | 100% | **1,39×** | PROMOTE |
| Nửa nhãn | lỗi | -59,0 [-69,9; -48,1] | -43,4 [-53,7; -33,1] | 100% | 0,98× | ROLLBACK |
| Sai chat template | lỗi | -6,0 [-12,6; +0,6] | +2,0 [-5,3; +9,3] | 100% | 1,25× | **HOLD** |
| Nén Q2 (UD-Q2_K_XL) | lỗi | -17,0 [-26,1; -7,9] | -17,5 [-27,6; -7,5] | 96% | 1,53× | ROLLBACK |
| Giới hạn 16 token | lỗi | -43,0 [-53,5; -32,5] | -29,2 [-38,2; -20,1] | 49% | 0,62× | ROLLBACK |
| Tham số của model card | lỗi | -7,0 [-14,5; +0,5] | -14,8 [-24,3; -5,3] | 100% | 1,45× | ROLLBACK |
| Hỏng nhóm `calendar` | lỗi | -13,0 [-20,2; -5,8] | -4,6 [-8,6; -0,6] | 100% | 0,92× | ROLLBACK |

Vì sao từng bản ra kết quả đó:

- **Chạy lại y hệt:** cả 100 output giống từng ký tự, dù chạy trên GPU còn lại.
- **Prompt viết lại:** 31 câu đổi output, nhưng intent chỉ mất 3 câu và được thêm 2 câu. Output khác nhau không có nghĩa là tệ hơn.
- **Nén chất lượng cao hơn:** điểm như cũ nhưng p95 bằng 1,39 lần, sát giới hạn 1,5. Bản nén này đã được chọn trước khi chạy sao cho dưới 1,5 lần kích thước bản gốc, nên kết quả 0/3 không nói gì về bản nén lớn hơn thế.
- **Nửa nhãn:** 51/100 câu có nhãn bị bỏ, và model không thể trả lời nhãn nằm ngoài schema. Bản này còn bỏ cả ví dụ, nên mức tụt gồm hai nguyên nhân.
- **Sai chat template (bỏ sót):** schema vẫn giữ JSON đúng dạng, còn P3 cho sẵn ví dụ, nên model chỉ mất 8 câu và được thêm 2 câu. Alpha chia ba thì khoảng còn chạm 0, nên ra HOLD. Alpha 0,05 không chia thì ra ROLLBACK, tức 6/6, nhưng con số chính thức vẫn là 5/6 theo luật ghi trước. HOLD cũng không cho bản này lên thay.
- **Nén Q2:** tệ hơn ở cả intent lẫn slot. 4 câu viết tới hết 256 token, kéo số token trung bình lên 1,59 lần và p95 lên 1,53 lần.
- **Giới hạn 16 token:** 51 câu bị cắt giữa JSON. Các câu còn lại không có slot, nên slot F1 micro bằng 0.
- **Tham số của model card:** chỉ slot đủ bằng chứng. Nếu bỏ `slots_f1` khỏi chỉ số chính thì bản này đã ra HOLD.
- **Hỏng nhóm `calendar`:** chỉ hỏng ở **prompt**: 14 câu lịch nhận prompt không có nhãn và ví dụ `calendar_*`, còn schema vẫn cho phép các nhãn đó. Model không dùng nhãn `calendar_*` lần nào, số câu đúng của nhóm từ 13/14 xuống 0/14; 86 câu còn lại giống từng ký tự. Plan dự đoán bản này sẽ bị bỏ sót; thực tế bị bắt vì cả nhóm hỏng hẳn. Hỏng một phần trong nhóm vẫn có thể lọt.

**Hạ tầng:** không dòng nào có lỗi hay `failed`, không server nào sập, mọi việc xong trong một phiên. Vậy không bản nào bị gỡ do sự cố máy, và không bản tốt nào bị gỡ do `latency_up`.

## Luật và lựa chọn chốt trước khi có kết quả

1. Ba ứng viên: 0.8B Q8_0, 1.7B Q4_K_M, 2B Q4_K_M. Các file Q2 chỉ dùng làm bản lỗi.
2. Phase 0 chưa có file release, nên mã bản là 12 ký tự đầu SHA-256 của JSON cấu hình.
3. Thứ tự làm: 0.2, 0.1, rồi 0.3-0.5 trong cùng một notebook.
4. "Bắt được" và "bị gỡ" chỉ tính `ROLLBACK`, theo luật 3 và 4 của Task 2.2; `HOLD` không tính. Bỏ qua `min_samples` vì n = 100. Báo cáo thêm kết quả khi không chia alpha.
5. Không ô nào đạt GO thì chạy các bản trên ô có intent cao nhất chưa rơi vào NO-GO (không phải dùng tới).

Lựa chọn khi viết code:

- Thử cả ba đường gọi cho mọi model, lấy đường có nhiều câu hợp lệ nhất; bằng nhau thì ưu tiên chat + schema.
- JSON hợp lệ là đúng hai khoá `intent` và `slots`, intent thuộc 60 nhãn, mỗi slot là danh sách chuỗi. Không sửa hộ output, không gỡ markdown.
- Mức 40% xét trên slot F1 micro; khoảng tin cậy dùng F1 từng câu (cả hai rỗng thì bằng 1, JSON hỏng thì bằng 0). Giá trị slot so sau NFC, chữ thường và bỏ khoảng trắng hai đầu.
- p95 lấy theo hạng gần nhất. "Model nhỏ nhất" tính theo dung lượng file.
- Schema không ép **tên** slot, chỉ ép kiểu giá trị.
- Sai template: khuôn `[INST]` kiểu Llama-2. Tham số card: temperature 1,0; top_p 1,0; top_k 20; min_p 0; presence_penalty 2,0; repeat_penalty 1,0.
- Các câu `calendar` chạy cuối, để không làm mất cache prompt và làm sai số đo độ trễ.
- Luật lát cắt (Holm) và `PAUSE` của Task 2.2 chưa có ở đây.

## Thời gian dự kiến của Phase 9

Khối lượng tối đa theo plan: 136.000 lượt, tức **68.000 lượt mỗi GPU**. Thời gian thật mỗi lượt lấy từ log server, gồm cả phần chờ giữa hai lượt.

| Kịch bản | Giây mỗi lượt | Giờ chạy (hai GPU song song) |
|---|---|---|
| Mọi bản nhanh như bản được chọn | 0,185 | 3,5 |
| Mọi bản chậm như bản chậm nhất đã đo | 0,264 | 5,0 |
| 10 bản ngoài MASSIVE luôn viết đủ 256 token (khoảng 1,37 giây), phần còn lại 0,264 | hỗn hợp | 10,2 |

Hạn mức là 30 giờ GPU mỗi tuần. Cả ba kịch bản đều vừa một tuần, và vừa một phiên 11:30, dù kịch bản cuối chỉ dư khoảng một giờ. Plan giả định 1 giây mỗi lượt, tức 19 giờ và 2 phiên. Chưa cần giảm `truth` xuống 600 câu.

Chưa tính: tải và khởi động (lần đầu gọi CUDA mất hơn một phút mỗi model), thời gian controller canary chờ giữa các mốc, prompt dài hơn ở các nhóm khác. Số của nhóm ngoài MASSIVE là ngoại suy từ một câu dài của bản Q2, chưa đo.

## Giới hạn

- **n = 100 chỉ đủ thấy lỗi lớn.** Khoảng Wilson 95%: intent 78% là 69-85%; JSON 100/100 là từ 96,3%; đổi kết quả 0/100 là tới 3,7%. Vậy hai ngưỡng 98% và 2% đạt theo số đo, chưa được chứng minh về thống kê.
- 5/6 và 0/3 là số đếm trên quá ít bản để gọi là tỉ lệ: khoảng Wilson 95% là 44-97% và 0-56%. Phase 9 mới đo tỉ lệ.
- Prompt và model được chọn trên cùng 100 câu dùng để báo cáo, nên 78% có thể hơi lạc quan.
- Mỗi bản chạy một lần. Bản dùng tham số model card có lấy mẫu ngẫu nhiên với một seed; seed khác có thể ra số khác.
- Độ trễ là thời gian xử lý trong llama-server, không gồm xếp hàng hay mạng, và chỉ đúng cho T4.
- `runs/` không nằm trong git. Dữ liệu thô chỉ có trên máy và trong output của notebook Kaggle private.
