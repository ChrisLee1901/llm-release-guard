# ADR 0002: Điều chỉnh plan Phase 2-9 sau Phase 0

- **Trạng thái:** đã chốt, 2026-12-25. Người dùng uỷ quyền cho subagent `opus` xem kết quả và sửa plan.
- **Bằng chứng:** `docs/adr/0001-kha-thi.md`, dữ liệu thô của Phase 0 (n = 100, T4), và một mô phỏng riêng 1.500 lần mỗi ca theo luật 2.2 và 6.1. Mô phỏng chỉ dùng để lập plan; số công bố lấy từ `scripts/simulate_gate.py` (Task 2.3).
- **Không ngưỡng nào của cổng bị đổi:** `margin`, `alpha`, `min_samples`, tỉ lệ 1,5 và thứ tự luật giữ nguyên. Kết quả Phase 0 cũng giữ nguyên (5/6, 0/3).

## Phát hiện chính

**Cổng gỡ cả bản chỉ tụt nhẹ.** Phép kiểm "tệ hơn" so với 0. Mô phỏng `n=600`, hai chỉ số chính cùng tụt và độc lập với nhau, 10% câu đổi kết quả:

| Tụt thật | PROMOTE | HOLD | ROLLBACK |
|---|---|---|---|
| 0 điểm | 96% | 1% | 3% |
| 1 điểm | 80% | 2% | 18% |
| 2 điểm | 49% | 2% | 49% |
| 5 điểm | 0% | 0% | 100% |

Phase 9 gọi bản tụt dưới 2 điểm là "tốt", nên tỉ lệ chặn nhầm có thể cao dù code đúng. Spec mục 5 đã chấp nhận hệ quả này. Ta không đổi luật, mà ghi dự đoán trước và báo tách nhóm.

**600 câu là đủ cho lỗi cỡ "sai chat template".** `HOLD` ở Phase 0 là do n = 100. Nếu bản đó tụt thật 6 điểm với cùng độ dao động (độ lệch chuẩn 0,31), khoảng ở 600 câu là khoảng ±2,7 điểm, đủ để ra `ROLLBACK`. Khoảng đo được ở n = 100 là -12,6 tới +0,6, nên mức tụt thật chưa rõ. Không cần tăng `min_samples`.

## Thay đổi

| Phase | Thay đổi | Bằng chứng | Rủi ro còn lại |
|---|---|---|---|
| 2.2 | Ghi rõ p95 theo hạng gần nhất, trên cặp đủ số | Khớp cách tính Phase 0 | Luật độ trễ vẫn là so điểm, không có khoảng |
| 2.3 | Thêm mức tụt 1 và 2 điểm, hai chỉ số chính, 2-20% câu đổi | Bảng trên; Phase 0 có bản đổi intent ở 0-61% số câu | Mô phỏng coi hai chỉ số độc lập |
| 3.1 | Kiểm hash phần chia đã khoá; lọc input trên 4.000 ký tự | `-c 4096`; các bộ ngoài MASSIVE chưa đo | 4.000 ký tự là ước lượng, chưa đếm token |
| 3.2 | Chuyển code gọi model của Phase 0, làm nóng server, giữ cùng thứ tự câu; `chat_template` viết thẳng trong TOML | Câu đầu của phiên có 0 token cache, các câu khác thường có khoảng 490 | Không |
| 3.3 | Lượt đầu phải ra lại 100 output của Phase 0 | Chạy lại ở Phase 0 giống 100/100 | Chỉ kiểm được khi máy còn `runs/phase0` |
| 3.3 | `bad-calendar` là bản bỏ nhãn `calendar_*` khỏi schema | Phase 0 đổi prompt theo từng câu lịch, tức dùng đáp án; schema khi đó vẫn cho phép các nhãn | Không so trực tiếp được với -13 điểm của Phase 0 |
| 3.3 | Selftest hỏng thì sửa prompt hoặc model, không nới ngưỡng. File ghi lại đổi tên thành ADR 0003 | Plan cũ cho "sửa contract" sau khi thấy kết quả, trái luật cứng 6; số 0002 đã dùng cho file này | Có nhóm có thể không đạt và phải ghi như vậy |
| 3.3 | Ghi rõ định nghĩa `slots_f1` | Trung bình theo câu 57,2%, micro 50,0%; 30/100 câu không có slot | Mức tụt bị pha loãng bởi câu không có slot |
| 3.4 | Bản thử cho `HOLD` là sai template, chạy ở 600 câu | `HOLD` ở n = 100 | Có thể ra `ROLLBACK`; khi đó thay ca khác như plan cũ |
| 4.1 | Báo cáo CI ghi chỉ đáng tin với lỗi từ khoảng 10 điểm | Mô phỏng n = 100, 12% câu đổi: tụt 10 điểm bị gỡ 91%, tụt 5 điểm 30% | Model Q4_K_M của CI chưa đo |
| 6.4 | Traffic mô phỏng vòng kín; ước tính thời gian từ số đo | 0,185-0,264 giây mỗi lượt; câu dài khoảng 1,37 giây (ngoại suy) | Không thử được tình huống quá tải |
| 7.2 | Bài diễn tập `calendar` dùng `bad-calendar` | Như 3.3 | Không |
| 8.1 | Không dùng họ lỗi giữ kín; bản vô hại phải đổi ít nhất một output | Tránh lộ phần giữ kín của Phase 9 | Không |
| 9.1 | Biến thể giữ kín phải mới; công khai hai họ đã thấy | Phase 0 đã chạy sai template và hỏng `calendar` | Họ lỗi không còn kín hoàn toàn |
| 9.1 | Tối đa 3 bản vô hại có output y hệt bản cũ | Chạy lại giống 100/100: đưa nhiều vào sẽ làm đẹp tỉ lệ chặn nhầm | Phải thay bản nếu vượt 3, trước khi khoá protocol |
| 9.1 | Nhãn xấu/tốt xét trên mọi chỉ số chính; nhãn vận hành riêng | Tham số card: intent -7,0, slot -14,8. Bản nén tốt: điểm như cũ nhưng p95 1,39 lần; lấy mẫu lại từ 100 câu thì 10% số lần vượt 1,5 ở n = 600 | Lấy mẫu lại từ 100 câu chỉ là ước lượng thô |
| 9.1 | Đổi "đổi thứ tự ví dụ" thành "đổi số ví dụ"; thêm `prompt.examples_file` | File release chưa mô tả được hai loại này | Thêm một trường vào `config.py` ở Phase 9 |
| 9.2 | Ngân sách 3,5-10,2 giờ, 1-2 phiên; mốc giảm `truth` từ 50 xuống 30 giờ | ADR 0001; hạn mức 30 giờ mỗi tuần | Nhóm viết dài chưa đo, nên chạy thử trước |

## Đã cân nhắc và không làm

- Đổi phép kiểm "tệ hơn" sang so với -2 điểm: giảm chặn nhầm, nhưng là nới luật. Muốn làm thì cần ADR riêng và chạy lại.
- Tăng `truth` hoặc số bản phát hành dù còn dư hạn mức: phần chia đã khoá, và 40 bản là phạm vi đã duyệt.
- Phase 5 và 10, spec, `00-shared.md`: không cần sửa.

## Bổ sung sau review Phase 2 (2026-12-25)

Luật cứng 8 đòi "thiếu bằng chứng thì `HOLD`, không bao giờ `PROMOTE`", nhưng luật 2.2 vẫn cho qua vài ca. Ta sửa theo luật cứng. Các sửa đổi này chỉ biến `PROMOTE` thành `HOLD`; `margin`, `alpha` và tỉ lệ 1,5 giữ nguyên. Kết luận trên dữ liệu Phase 0 và mô phỏng không đổi.

- Contract có `[limits]` mà quá 5% số cặp không lỗi thiếu số đo: `HOLD`, `no_latency_data` hoặc `no_tokens_data`. Trước đây chỉ ghi chú rồi `PROMOTE`. Mốc 5% vì phần thiếu có thể chính là đuôi trên p95. Không có số đo thì bỏ giới hạn đó khỏi contract.
- Điểm bản cũ ≤ `margin` ở một chỉ số chính: `HOLD`, `inconclusive:<metric>`. Bản cũ gần như sai hết thì bản mới không thể tụt quá `margin`, nên phép kiểm luôn qua.
- Bản neo lỗi từ 5% hoặc ít hơn `min_samples` câu: `HOLD`.
- `min_samples` trong contract phải từ 100, đúng giới hạn của phép xấp xỉ chuẩn (Task 2.1).
