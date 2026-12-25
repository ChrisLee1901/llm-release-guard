# ADR 0004: Canary thật trên Kaggle (Task 6.4)

- **Ngày:** 2026-12-25 (UTC). **Phần cứng:** 2x Tesla T4 (driver 580.178.04), bản cũ ở GPU 0, bản mới ở GPU 1. llama.cpp `b13701`. **Code:** commit `7876f88` (`code_build` `02f64549e786`).
- **Model:** `Qwen3.5-0.8B-Q8_0` ở cả hai bên, contract `massive-json`, ba mốc 10% / 50% / 100%, probe `probe1`-`3` (300 câu mỗi phần).
- **Traffic:** **mô phỏng**, vòng kín một người dùng ảo, input từ `smoke`, đi qua gateway. Không có traffic thật.

## Kết quả

| Lần | Bản mới | Kết luận | Mốc | `intent` (cũ, mới) | `slots_f1` (cũ, mới) | p95 probe, ms (cũ, mới) | Request mô phỏng |
|---|---|---|---|---|---|---|---|
| `rerun` | chỉ đổi tên, model, prompt, tham số giống hệt | `PROMOTE` (`not_worse`) | đủ 3 mốc, 900 cặp | 0,769 / 0,768 (-0,001; khoảng -0,004 tới +0,002) | 0,575 / 0,571 (-0,004; khoảng -0,009 tới +0,000) | 271 / 270 | 1.515, lỗi 0 |
| `bad-half-labels` | prompt và schema còn 30 nhãn, bỏ ví dụ | `ROLLBACK` (`worse:intent`, `worse:slots_f1`) | dừng ở mốc 1, 300 cặp | 0,777 / 0,133 (-0,643) | 0,586 / 0,177 (-0,409) | 281 / 347 | 484, lỗi 0 |

- Probe không trả lời được: 0 ở cả hai lần. Một câu của bản lỗi (`6071`) bị cắt ở `max_tokens`, nên `no_error` là 0,997.
- Sau `ROLLBACK`, 5 câu kiểm tra qua gateway đều do bản cũ trả lời; từ lúc quyết định tới lúc xác nhận xong là **1,74 giây**. Số này gồm cả 5 lượt gọi tuần tự và không gồm thời gian phát hiện (mốc 1 xong sau khoảng 3 phút kể cả khởi động server).
- So traffic không ghép cặp: bị bỏ qua ở mốc 1 (mới có 39 request bản mới, cần 50).

## Đọc kết quả cho đúng

- **Hai bản giống hệt nhau vẫn khác output ở 49/900 câu.** Phase 0 chạy lại trên cùng một GPU thì giống 100/100. Ở đây hai bản chạy trên hai GPU và nhận xen kẽ traffic khác nhau, nên trạng thái cache prompt khác nhau. Chưa tách được nguyên nhân nào. Hệ quả: nhiễu của hệ thống không bằng 0, và `rerun` được `PROMOTE` là một lần đo, không phải tỉ lệ chặn nhầm.
- Một lần cho mỗi ca, một loại lỗi dễ (bỏ nửa nhãn). Chưa đo lỗi nhỏ; đó là việc của Phase 9.
- p95 của bản lỗi cao hơn (347 so với 281 ms) dù prompt ngắn hơn; chưa tìm hiểu vì sao, và quyết định không dựa vào nó.

## Việc sửa sau lượt chạy (chỉ đổi nhãn số liệu, không đổi quyết định)

Review code tìm ra: `probes_answered` đếm cả probe lỗi, `duration_s` gồm cả thời gian khởi động, vài số của traffic mô phỏng chưa gắn nhãn, canary `PAUSE` không xuất bằng chứng. Sửa trong `kaggle/src/canary.py`, không chạy lại vì số trong bảng trên không đổi (không có probe lỗi).
