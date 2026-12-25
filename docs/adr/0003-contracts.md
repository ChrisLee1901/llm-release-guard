# ADR 0003: Năm contract, model và bản lỗi mẫu của v0.1

- **Trạng thái:** đăng ký trước. Viết 2026-12-25, **trước khi có bất kỳ kết quả nào** của `run.ipynb`. Mục "Đăng ký trước" không được sửa sau khi có kết quả; mọi thay đổi ghi vào mục "Nhật ký" ở cuối.
- **Đã biết trước khi viết:** chỉ có kết quả Phase 0 (ADR 0001): 100 câu `smoke`, model 0.8B, trên MASSIVE. Chưa đo gì trên `offline`, XQuAD, WikiLingua, BFCL.

## Đăng ký trước

### Ngưỡng

Chung cho cả năm: `alpha = 0.05`, `latency_p95_ratio = 1.5`, `tokens_ratio = 1.5`.

| Contract | Nhóm | Dữ liệu | n | Chỉ số chính | `margin` | `min_samples` | Lát cắt | Tuỳ chọn |
|---|---|---|---|---|---|---|---|---|
| `massive-json` | `structured` | `offline` | 600 | `intent`, `slots_f1` | 0,05 | 300 | calendar, play, qa, email, iot | `required = [intent, slots]` |
| `massive-intent` | `exact` | `offline` | 600 | `match` | 0,05 | 300 | như trên | lấy nhãn trong dấu nháy bằng `pattern` |
| `qa-short` | `short_text` | `xquad` | 100 | `f1` | 0,10 | 100 | không | không |
| `summary-free` | `free_text` | `wikilingua` | 100 | `ok` | 0,10 | 100 | không | `language = vi`, `check_numbers` |
| `tool-call` | `structured` | `bfcl` | 100 | `call` | 0,10 | 100 | không | `mode = tool_call` |

Ba contract 100 câu chỉ bắt được lỗi lớn (từ khoảng 10 điểm), nên chỉ có một chỉ số chính.

### Model

Mọi bản đang dùng (`stable`) chạy `Qwen3.5-0.8B-Q8_0.gguf` với cấu hình ADR 0001: `temperature = 0`, `presence_penalty = 0`, `seed = 0`, tắt thinking, `max_tokens = 256`, `-c 4096`. Bốn nhóm ngoài `massive-json` chưa được đo với model này.

### Bản lỗi mẫu dùng cho `selftest`

| Contract | Bản lỗi | Khác `stable` ở đâu |
|---|---|---|
| `massive-json` | `bad-half-labels` | prompt và schema chỉ còn 30 nhãn, bỏ ví dụ |
| `massive-intent` | `bad-half-labels` | như trên |
| `qa-short` | `bad-no-context` | không đưa đoạn văn vào prompt |
| `summary-free` | `bad-16-tokens` | `max_tokens = 16` |
| `tool-call` | `bad-renamed-tool` | thêm `new_` vào tên công cụ gửi cho model |

30 nhãn bị bỏ là mỗi nhãn thứ hai theo tần suất trong `examples`, đúng cách của Phase 0; chúng chiếm 51/100 câu `smoke`.

**Luật đạt:** `lrg selftest` cho `PROMOTE` với bản chạy lại y hệt và `ROLLBACK` với bản lỗi mẫu.

**Khi không đạt**, thử lần lượt và ghi lại từng lần: (1) sửa prompt hoặc thêm ví dụ cố định; (2) đổi model của riêng nhóm đó sang `Qwen3-1.7B-Q4_K_M`; (3) ghi rõ nhóm đó chưa đạt. Không đổi `margin`, `alpha`, `min_samples`, `[limits]`, chỉ số chính, và không dùng `truth`.

### Bản ghi cho web (Task 3.4)

Tám ca, chọn trước khi có kết quả:

1. Bốn bản lỗi mẫu, mỗi nhóm một: `massive-intent` (`exact`), `tool-call` (`structured`), `qa-short` (`short_text`), `summary-free` (`free_text`).
2. `massive-json`, trên `offline`: `good-reworded` (ca tốt), `bad-q2`, `bad-calendar`, `bad-wrong-template` (dự kiến `HOLD`).

Ca dự phòng, chỉ dùng khi ca chính không ra kết luận cần có, và phải ghi lại kết quả của ca chính:

- Ca tốt không ra `PROMOTE`: thay bằng `good-better-quant`. ADR 0002 dự đoán bản tụt thật 1-2 điểm bị gỡ 18-49% số lần, nên việc này có thể xảy ra. `good-better-quant` cũng có thể bị gỡ vì độ trễ (1,39 lần ở Phase 0).
- Sai template không ra `HOLD` trên 600 câu: thay bằng chính bản đó trên `smoke` (100 câu). Contract cần 300 câu, nên cổng phải trả lời `HOLD`, `too_few_samples`. Đây là ca "chưa đủ bằng chứng" thật, không phải dàn dựng, và phải được gọi đúng tên như vậy.

Văn bản WikiLingua có giấy phép CC BY-NC-SA. Bản ghi `summary-free` không được chứa đầu vào, đáp án hay output, trừ khi có ADR riêng.

### Kiểm tra đầu tiên của lượt chạy

Việc đầu tiên là `massive-json/stable` trên `smoke`. Notebook so với `kaggle/phase0_smoke.json` (100 output của bản `stable` ở Phase 0) và **dừng ngay khi có một output khác**, trước khi chạy các việc còn lại. Request đã được chứng minh giống Phase 0 bằng test: băm lại request theo cách của Phase 0 ra đúng mã việc cũ, cho `stable` và năm bản khác.

Có một khác biệt đã biết: runner gửi câu đầu một lần để làm nóng, nên câu đầu được ghi lại chạy với cache đầy, còn ở Phase 0 nó có 0 token từ cache. Ở Phase 0, câu gửi lại với cache đầy (510 token) cho output y hệt, nên ta không dự đoán có khác biệt. Nếu chỉ câu đầu (`691`) khác thì đây là nghi phạm đầu tiên.

## Lựa chọn khi viết code

- `massive-intent` trả về **một chuỗi JSON** (`"alarm_set"`), schema là `enum` ở gốc. Nhờ vậy vẫn ép được nhãn như `massive-json`. Đường gọi này chưa chạy trên Kaggle.
- `tool-call` để `tool_choice` mặc định (`auto`): model có thể không gọi công cụ, và khi đó bị tính sai.
- llama-server trả HTTP 500 khi model viết lời gọi công cụ hỏng. Ta tính đó là câu trả lời sai của model, không phải lỗi hạ tầng.
- Mã việc có thêm 8 ký tự băm của toàn bộ request, ngoài các phần ghi trong `00-shared.md`. Nếu không, sửa code dựng prompt mà không sửa file release thì phiên sau sẽ dùng lại kết quả cũ.
- Khoá mới trong `[prompt]`: `user` (khuôn câu hỏi), `field` (lấy một khoá của `expected`), `tool_prefix`. Khoá lạ bị từ chối.
- Notebook nhúng code và tự dựng dữ liệu bằng `scripts/build_data.py`, nên không cần push trước khi chạy.

## Nhật ký

Chưa có thay đổi nào sau khi có kết quả.

- **2026-12-25, trước khi có bất kỳ kết quả nào** (review trước lượt chạy). Không đổi ngưỡng, model hay bản lỗi mẫu.
  - `bfcl` chọn lại 100 câu: bộ lọc bỏ sót đáp án có object nằm trong danh sách (`simple_96`), câu mà evaluator không bao giờ chấm đúng được. Bỏ câu này làm mẫu ngẫu nhiên cùng seed đổi theo.
  - Câu `smoke` bị lỗi hạ tầng (timeout, server chết) không còn bị tính là "khác Phase 0": notebook dừng phiên và phiên sau chạy tiếp. Output khác thật thì vẫn dừng như trên.
  - Tải model hỏng chỉ để ngỏ việc đó, không dừng các việc khác.
  - Đã đọc mã nguồn llama.cpp `b13701`: `enum` ở gốc được hỗ trợ khi ép schema, và lời gọi công cụ của Qwen3.5 (dạng XML) được đọc đúng kiểu dữ liệu. Vẫn chưa chạy thật.
- **2026-12-25, sau khi có kết quả.** Không đổi ngưỡng, model, prompt hay bản lỗi mẫu; không chạy lại. Ca `HOLD` chính (`bad-wrong-template` trên `offline`) ra `ROLLBACK`, nên dùng ca dự phòng đã đăng ký (bản đó trên `smoke`). Ca tốt chính (`good-reworded`) ra `PROMOTE`, không cần dự phòng.
- **2026-12-25, trước khi có bất kỳ lượt chạy CI nào.** Thêm contract thứ sáu `ci-massive`, chỉ cho cổng PR (Task 4.1): `smoke` 100 câu, `intent`, `margin = 0.10`, `alpha = 0.05`, `min_samples = 100`, `tokens_ratio = 1.5`, không giới hạn độ trễ vì CPU của runner khác nhau. Không có bản lỗi mẫu; bằng chứng nó bắt được lỗi là PR B ở Task 4.4.
- **2026-12-25, sửa cách gọi.** Khoảng trong mục "Kết quả" từng ghi là 95%. Cổng đặt `alpha` 0,05 ở **mỗi phía**, nên đó là khoảng 90% hai phía. Không số nào và không kết luận nào thay đổi.

## Kết quả (Task 3.3)

Một phiên Kaggle ngày 2026-12-24 (UTC), 2x Tesla T4 (driver 580.178.04), llama.cpp `b13701` (`0f32fc052302`), 22/22 việc xong, không cảnh báo. Model như mục "Model" (`Qwen3.5-0.8B-Q8_0`), riêng `bad-q2` và `good-better-quant` đổi file. `scripts/check_run.py`: output `smoke` giống Phase 0 **100/100**, cả năm `lrg selftest` qua.

### `selftest`: cả năm contract đạt, không phải sửa gì

Bản chạy lại: cả năm ra `PROMOTE`, chênh lệch chỉ số chính 0. Bản lỗi mẫu: cả năm ra `ROLLBACK`.

| Contract | n | Chỉ số | Bản cũ | Bản lỗi mẫu | Chênh lệch [khoảng 90% hai phía] | Lý do |
|---|---|---|---|---|---|---|
| `massive-json` | 600 | `intent` | 0,803 | 0,150 | -0,653 [-0,688; -0,619] | `worse:intent`, `worse:slots_f1`, `errors_up` |
| | | `slots_f1` | 0,600 | 0,165 | -0,436 [-0,471; -0,401] | |
| `massive-intent` | 600 | `match` | 0,760 | 0,167 | -0,593 [-0,628; -0,558] | `worse:match` |
| `qa-short` | 100 | `f1` | 0,369 | 0,070 | -0,298 [-0,344; -0,252] | `worse:f1` |
| `summary-free` | 100 | `ok` | 0,880 | 0,000 | -0,880 [-0,934; -0,827] | `worse:ok`, `errors_up` |
| `tool-call` | 100 | `call` | 0,820 | 0,000 | -0,820 [-0,883; -0,757] | `worse:call` |

### Các bản còn lại của `massive-json` (`offline`, 600 câu, trừ dòng cuối)

| Bản | `intent` | `slots_f1` | p95 so với bản cũ | Kết luận |
|---|---|---|---|---|
| `good-reworded` | 0,795 (-0,008) | 0,619 (+0,019) | 1,01 | `PROMOTE` |
| `good-better-quant` | 0,805 (+0,002) | 0,601 (+0,001) | 1,41 | `PROMOTE` |
| `bad-q2` | 0,690 (-0,113) | 0,359 (-0,242) | 1,23 | `ROLLBACK` |
| `bad-calendar` | 0,687 (-0,117) | 0,561 (-0,039) | 1,16 | `ROLLBACK` |
| `bad-wrong-template` | 0,767 (-0,037) | 0,582 (-0,019) | 1,32 | `ROLLBACK` (`worse:intent`) |
| `bad-wrong-template`, `smoke`, n = 100 | 0,720 (-0,060) | 0,592 (+0,020) | 1,34 | `HOLD` (`too_few_samples`) |

### Đọc kết quả cho đúng

- `bad-wrong-template` bị gỡ dù tụt 3,7 điểm (khoảng 90% hai phía: -5,4 tới -2,0), ít hơn `margin` 5 điểm: cổng gỡ khi khoảng tin cậy nằm hẳn dưới 0, `margin` chỉ quyết định `PROMOTE` hay `HOLD`. Đây là hệ quả đã biết của luật (ADR 0002), không phải lỗi, nhưng `margin` không có nghĩa là "tụt dưới 5 điểm thì được qua". Trong 3,7 điểm có một câu (`15427`) đúng nhãn nhưng JSON trùng khoá nên bị tính hỏng.
- `selftest` là phép thử dễ. Hai bản lỗi hỏng gần như theo định nghĩa: `bad-renamed-tool` sai tên hàm ở mọi lời gọi, `bad-16-tokens` bị cắt ở 100/100 câu. Qua `selftest` chứng minh contract nối đúng dây, không chứng minh bắt được lỗi nhỏ.
- Bản chạy lại cho output y hệt, nên `PROMOTE` ở đó chỉ cho thấy hệ thống lặp lại được, không đo tỉ lệ chặn nhầm. Việc đó thuộc Phase 9.
- `good-reworded` được `PROMOTE` nhưng lát `qa` (65 câu) tụt 4,6 điểm intent, khoảng chưa hiệu chỉnh nằm dưới 0. Sau hiệu chỉnh Holm cho nhiều lát thì không đủ để ra `slice_drop`.
- `good-better-quant` chậm hơn 1,41 lần ở p95, gần giới hạn 1,5; lượt đo khác có thể ra `latency_up`.
- `qa-short` có F1 nền chỉ 0,37: contract bắt được việc mất đoạn văn, không nói model trả lời tốt. Đếm thêm sau khi có kết quả, không dùng để quyết định: 82/100 output của bản cũ có chứa đáp án nhưng chỉ 9/100 trùng khớp, vì model hay viết cả câu thay vì câu trả lời ngắn nhất. F1 ở đây vì vậy phạt độ dài là chính; bản mới viết ngắn hơn có thể tăng F1 mà không trả lời đúng hơn.
- `ok` của `summary-free` chỉ là các luật hình thức, không đo chất lượng tóm tắt.
