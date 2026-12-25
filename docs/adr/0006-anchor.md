# ADR 0006: Bản neo (Task 8.3)

- **Ngày:** 2026-12-25. **Trạng thái:** đã chốt. Số trong ADR này là **mô phỏng**, không đo trên model.
- **Không đổi** luật hay ngưỡng nào của cổng. Luật `anchor_drop` đã có trong `gate.py`; ADR này chỉ chọn bản neo và nói khi nào được đổi.

## Vì sao cần

Mỗi bản mới chỉ được so với bản liền trước, nên nhiều lần tụt nhỏ có thể cộng lại thành tụt lớn mà lần nào cũng qua. Bản neo là một mốc đứng yên: với `--anchor`, bản mới còn phải chứng minh được là không kém mốc đó quá `margin`, nếu không thì `HOLD` `anchor_drop:<chỉ số>`.

## Bản neo

`releases/<contract>/anchor.toml` cho `massive-json`, `massive-intent`, `qa-short`, `summary-free`, `tool-call`. Lúc này model, prompt, tham số và server giống hệt `stable`, chỉ khác `name`. `ci-massive` không có bản neo vì nó so hai nhánh của một PR.

Vì request giống hệt, **không thêm việc GPU nào** vào `kaggle/jobs.json`: file kết quả của `stable` ở lượt chạy `run.ipynb` ngày 2026-12-24 (ADR 0003) cũng là kết quả của bản neo. Khi `stable` đổi còn neo đứng yên, `kaggle/tests/test_run.py` bắt phải thêm việc cho `anchor.toml`.

Bản neo chỉ có tác dụng khi người chạy truyền `lrg gate --anchor <file kết quả của neo>`. Canary, cổng PR trên CI và web demo không tự dùng nó.

## Khi nào được đổi

Chỉ khi có một ADR mới, ghi bản cũ, bản mới, lý do và số đo so hai bản. Lý do chấp nhận được:

1. Bộ dữ liệu hoặc contract đổi, nên kết quả của neo cũ không còn ghép cặp được.
2. Model của neo không còn chạy hoặc không tải được.
3. Chủ dự án quyết định nhận một mức nền mới, ví dụ sau khi một bản `stable` tốt hơn đã chạy ổn.

**Không** đổi neo để một bản mới đang bị `HOLD` được qua (luật cứng 6). Ghi lại kết quả trên phần cứng khác bằng cùng file neo thì không phải đổi neo. `tests/run/test_prompt.py` ghim `release_id` của năm bản neo, nên đổi file, prompt hay schema của neo mà không sửa test là đỏ.

## Luật qua hay giữ thường xuyên thế nào

Mô phỏng 600 câu, mỗi chỉ số có 10% câu đổi kết quả so với neo, bản mới bằng bản liền trước (chỉ luật neo quyết định), seed 20261225, 4.000 lần mỗi ô, `margin` 0,05, `alpha` 0,05. Sai số mô phỏng tới khoảng ±1,5 điểm phần trăm.

| Tổng tụt thật so với neo (điểm) | Qua, 1 chỉ số chính | Qua, 2 chỉ số chính độc lập |
|---|---|---|
| 0 | 98,6% | 97,4% |
| 1 | 92,4% | 85,2% |
| 2 | 75,3% | 56,4% |
| 3 | 46,7% | 21,6% |
| 4 | 19,5% | 3,8% |
| 5 | 5,6% | 0,4% |

Phần còn lại là `HOLD`.

- Ví dụ trong plan đúng khi số **đo được** đúng bằng mức đó: tụt đúng 2 điểm thì qua, đúng 4 điểm thì `HOLD` (test `test_drop_added_up_since_the_anchor`). Với mức tụt **thật** thì không chắc chắn: với một chỉ số, tụt thật 2 điểm vẫn bị giữ khoảng 1/4 số lần, tụt thật 4 điểm vẫn lọt khoảng 1/5 số lần.
- Điều luật bảo đảm là phía `margin`: tụt thật 5 điểm thì qua khoảng 5% số lần trở xuống (5,6% ở đây là xấp xỉ chuẩn cộng sai số mô phỏng).
- Câu đổi kết quả nhiều hơn 10% thì khoảng rộng hơn và bị giữ nhiều hơn.
- Luật neo chỉ xét chỉ số chính, không xét lát cắt, tỉ lệ lỗi, độ trễ hay token.
