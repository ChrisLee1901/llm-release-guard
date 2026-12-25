# ADR 0005: Sáu bài diễn tập với model thật (Task 7.2)

- **Ngày:** 2026-12-25 (UTC). **Phần cứng:** 2x Tesla T4 trên Kaggle, llama.cpp `b13701`. **Notebook:** `drill.ipynb`, build `a4a80f5a260a` (commit `386ee1d`), một phiên.
- **Model:** `Qwen3.5-0.8B-Q8_0`, contract `massive-json`. **Traffic mô phỏng**, vòng kín một người dùng ảo, input từ `smoke`.

| Bài | Cách gây sự cố | Kỳ vọng | Kết quả |
|---|---|---|---|
| `half-labels` | bản mới còn 30 nhãn | `ROLLBACK` `worse:intent` | `ROLLBACK` (`worse:intent`, `worse:slots_f1`) ở mốc 1 |
| `kill-canary` | tắt server bản mới ở mốc 2 | `ROLLBACK` `canary_down` | đúng; 541 request mô phỏng, người dùng không nhận lỗi nào (3 lượt gọi bản mới hỏng đã được trả lời bằng bản cũ) |
| `slow-canary` | proxy làm bản mới chậm 3 lần | `ROLLBACK` `latency_up` | đúng; p95 probe 269 ms và 804 ms (gồm thời gian chờ do proxy chèn) |
| `kill-both` | tắt cả hai server ở mốc 1 | `PAUSE` | đúng; 6 lần tạm dừng (chờ 2 s thay vì 60 s), không `ROLLBACK` |
| `restart-controller` | tắt controller ở mốc 2 rồi bật lại | đi tiếp đúng mốc | đúng; `PROMOTE` sau 900 cặp |
| `bad-calendar` | bản mới hỏng riêng nhóm lịch | `HOLD` hoặc `ROLLBACK` | `ROLLBACK` (`worse:intent`) ở mốc 1 |

- Sau mỗi `ROLLBACK`, 5 câu kiểm tra qua gateway đều do bản cũ trả lời, xác nhận xong sau 1,6 tới 2,0 giây kể từ lúc quyết định (không gồm thời gian phát hiện).

## Đọc kết quả cho đúng

- Mỗi bài chạy một lần. Đây là kiểm chứng cơ chế, không phải tỉ lệ phát hiện.
- Sự cố do ta tự gây ra. `slow-canary` chèn độ trễ bằng proxy; `kill-both` rút thời gian chờ để bài không kéo dài.
- `bad-calendar` bị gỡ bằng luật chung (`worse:intent`), không cần tới luật lát cắt.
