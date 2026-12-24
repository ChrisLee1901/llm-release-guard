# Thiết kế: llm-release-guard

Ngày: 2026-12-25. Trạng thái: được duyệt khi người dùng dán prompt chạy plan. Nguồn và số liệu: `docs/research/2026-12-25-research.md`.

## 1. Vì sao làm

Web lỗi thường trả 500. LLM hỏng vẫn trả 200 OK nhưng sai nội dung, nên giám sát thông thường không thấy. Repo này là "trạm kiểm định": bản mới (prompt, bản nén, chat template, tham số, LoRA, model) phải chứng minh không tệ hơn bản cũ mới được phục vụ người dùng; tệ hơn thì tự bị gỡ.

Mục đích: dự án cá nhân cho CV AI Engineer, có phần ops thật (Docker, CI/CD, giám sát, rollback).

## 2. Người dùng đã quyết

- Chi phí 0 USD tuyệt đối, cả khi xây lẫn khi dùng. Không Kubernetes, không Terraform.
- Hai đợt phát hành. **v0.1:** trạm kiểm định offline, CI/CD, web demo. **v1.0:** canary, tự rollback, giám sát, thí nghiệm lớn.
- 4 nhóm output có ngay ở v0.1 và được làm sâu hơn ở v1.0.
- Web demo trên GitHub Pages: phát lại bản ghi thật và cho người xem tự thử file của họ. UI thiết kế bằng `/design`.
- LoRA là phase tuỳ chọn cuối.
- Phase 0 là thử khả thi với 100 câu MASSIVE tiếng Việt trên Kaggle.
- Mọi số liệu và model chạy trên Kaggle T4 x2, không chạy trên máy cá nhân. Docker chỉ là gói để người khác tải về. (Người dùng đổi ngày 2026-12-25; trước đó Phase 0 dự kiến chạy trên máy.)

## 3. Mục tiêu và giới hạn

| Mục tiêu | Không làm |
|---|---|
| Cổng quyết định không phụ thuộc dạng output | LLM chấm LLM |
| Kết luận có thống kê, biết nói "chưa đủ bằng chứng" | Chạy code do model sinh ra |
| Đo chính cổng: bắt được bao nhiêu, chặn nhầm bao nhiêu | RAG, hội thoại nhiều lượt, streaming, đa máy |
| Người lạ dùng được với dữ liệu của họ | MLflow (trùng với log sự kiện SQLite) |

**Điều sẽ làm dự án thất bại dù chạy được:** số liệu từ model giả mà trình bày như thật; tuyên bố "đầu tiên"; giấu kết quả khi cách đơn giản thắng.

## 4. Các hướng đã cân nhắc

| Hướng | Đánh đổi | Kết quả |
|---|---|---|
| A. Offline trước, canary sau | Có sản phẩm sớm; phần khác biệt nhất đến sau | **Người dùng chọn** |
| B. Làm trọn một lần | Mạnh ngay từ đầu; lâu mới có thứ để khoe | Loại |
| C. Chỉ offline | Nhanh; giống nhiều repo đã có | Loại |

## 5. Kiến trúc

```
v0.1   release.toml ─► runner ─► outputs.jsonl ─┐
                                                ├─► evaluator (4 nhóm) ─► cổng ─► verdict.json ─► CI, web
       contract.toml ───────────────────────────┘
v1.0   client ─► gateway ─90%─► stable        controller ─► cổng (3 mốc 10/50/100) ─► đổi con trỏ
                        └10%─► canary         SQLite (trạng thái + sự kiện) ─► Prometheus/Grafana, bản ghi cho web
```

- **Hợp đồng output (contract):** file TOML mô tả nhóm output, chỉ số chính, mức cho phép tụt, lát cắt dữ liệu. Evaluator trả điểm 0-1 cho từng câu. Cổng chỉ nhìn điểm theo cặp, nên thêm dạng output mới không phải sửa cổng.
- **Bản phát hành (release):** file TOML gồm model, prompt, tham số, cờ server. Mã bản = hash của toàn bộ nội dung.
- **Lõi chỉ dùng thư viện chuẩn Python**, để chính code đó chạy trong trình duyệt qua Pyodide.

### 4 nhóm output

| Nhóm | Dùng cho | Chấm bằng | Dữ liệu |
|---|---|---|---|
| `exact` | nhãn, trắc nghiệm, số | khớp sau chuẩn hoá, số có sai số | MASSIVE (intent) |
| `structured` | JSON, gọi công cụ | hợp lệ, khớp trường, F1 | MASSIVE (JSON), BFCL |
| `short_text` | câu trả lời ngắn | F1 theo từ | XQuAD-vi |
| `free_text` | tóm tắt, viết tự do | bất biến: rỗng, bị cắt, lặp, sai ngôn ngữ, số bịa; chrF nếu có đáp án mẫu | WikiLingua-vi |

Thêm một điểm cắm cho hàm chấm Python của người dùng.

**Tự kiểm hợp đồng:** 5 điểm chrF không tương đương 5 điểm accuracy. Vì vậy mỗi hợp đồng phải kèm một bản lỗi đã biết, và chỉ được chấp nhận khi bản cũ so với chính nó thì qua, còn bản lỗi thì bị chặn.

### Bốn kết luận

| Kết luận | Khi nào |
|---|---|
| `ROLLBACK` | Có bằng chứng bản mới tệ hơn bản cũ, hoặc canary sập |
| `PROMOTE` | Có bằng chứng bản mới không tụt quá mức cho phép (mặc định 5 điểm) |
| `HOLD` | Chưa đủ bằng chứng, hoặc một lát cắt dữ liệu tụt |
| `PAUSE` | Bản cũ cũng đang lỗi: sự cố hạ tầng, không đổ cho bản mới |

**Quy tắc 3 mốc canary:** ở mỗi mốc chỉ kiểm "có tệ hơn không" với alpha/3, chia tiếp cho (số chỉ số chính + 1). Chỉ ở mốc cuối mới kiểm "không tụt quá mức cho phép", trên toàn bộ câu thăm dò. Mô phỏng (300 câu mỗi mốc, 10% câu đổi kết quả): bản không đổi được duyệt 96%, chặn nhầm khoảng 4%, bản tụt 10 điểm bị gỡ ở mọi lần chạy. Nếu đòi chứng minh ở cả 3 mốc thì chỉ duyệt được 72%.

**Hệ quả cần ghi trong README:** bản tụt thật 3 điểm vẫn có thể bị gỡ, vì phép kiểm "tệ hơn" so với 0.

### Bằng chứng khi canary

Traffic thật không có đáp án. Vì vậy bằng chứng chất lượng đến từ **câu thăm dò có đáp án** gửi tới cả hai bản. Traffic thật chỉ cho biết lỗi, độ trễ, số token và các bất biến. README phải nói rõ điều này, và nói rõ traffic trong demo là mô phỏng.

## 6. Tình huống phải xử lý

1. **Sai mà vẫn 200 OK:** prompt sai, template sai, nén quá tay, tham số sai, nhãn thiếu.
2. **Hỏng định dạng:** JSON lỗi, thừa chữ, thiếu trường, bị cắt.
3. **Hỏng cục bộ:** chỉ một nhóm câu tụt, trung bình vẫn đẹp.
4. **Vận hành:** chậm, timeout, sập, tốn token.
5. **Bằng chứng yếu:** ít dữ liệu, thiếu cặp, cả hai bản cùng lỗi, evaluator lỗi.
6. **Điều khiển:** controller khởi động lại giữa chừng, hai lần phát hành cùng lúc, huỷ tay.
7. **Tụt dồn:** nhiều bản liên tiếp mỗi bản tụt một ít. So thêm với một bản neo cố định.

## 7. Thí nghiệm chính (v1.0)

40 bản phát hành: 20 bản cố ý làm hỏng, 20 bản vô hại. So 4 cổng: chỉ kiểm sống/chết; thêm lỗi và độ trễ; ngưỡng trung bình đơn giản; cổng của repo.

- Làm hỏng chưa chắc gây hại, nên "bản xấu" được xác định bằng mức tụt đo trên 1.000 câu test riêng: tụt trên 5 điểm là xấu, dưới 2 điểm là tốt, ở giữa là vùng xám báo riêng.
- Họ lỗi giữ kín được khoá trước khi chỉnh cổng.
- Báo khoảng tin cậy. Công bố cả khi ngưỡng đơn giản thắng.

Cách nói được phép: "đo tỉ lệ bỏ sót và chặn nhầm của canary tự rollback, trên bản phát hành thật của model chạy tại chỗ, qua nhiều dạng output". Không viết "đầu tiên" hay "duy nhất".

## 8. Rủi ro

| Rủi ro | Cách xử lý |
|---|---|
| Model nhỏ quá yếu để thấy sự tụt | Phase 0 có ngưỡng dừng; dùng ví dụ truy hồi hoặc 18 nhóm thay vì 60 nhãn |
| Qwen3.5 lỗi khi ép JSON | Thử theo request, rồi `/completion`, rồi Qwen3-1.7B |
| Kaggle phải xếp hàng, hết hạn mức hoặc bị ngắt | Ghi từng câu, chạy tiếp được; chạy thử ngắn trước phiên dài |
| Người xem tưởng số liệu đo qua Docker | README ghi rõ đo trên Kaggle, chạy tiến trình trực tiếp |
| Trùng ý tưởng repo khác | Dẫn link repo gần nhất, chỉ tuyên bố điều đo được |
| MASSIVE dễ hơn cho bộ phân loại thường | Ghi rõ: MASSIVE là dụng cụ đo, không phải lý do dùng LLM |

## 9. Tôi tự quyết, người dùng có thể đổi

- Tên giữ `llm-release-guard`; package và lệnh là `lrg`. README tiếng Anh kèm bản tóm tắt tiếng Việt; web song ngữ VI/EN.
- Mức cho phép tụt mặc định 5 điểm, chỉnh được trong contract.
- TOML thay YAML (Python đọc sẵn). SQLite thay MLflow. React + Vite cho web.
- Giấy phép code MIT. Dữ liệu giữ giấy phép gốc.
