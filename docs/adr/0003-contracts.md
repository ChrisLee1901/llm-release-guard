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
