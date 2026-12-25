# Kết quả thí nghiệm cổng

**Cổng 3 (điểm trung bình) thắng cổng của repo** trên phần giữ kín: bắt đúng 8/8 so với 8/8 của cổng repo, chặn nhầm 0/6 so với 1/6.

**Cổng 2 (vận hành) và cổng của repo: đánh đổi**, mỗi bên hơn một mặt trên phần giữ kín: bắt đúng 4/8 so với 8/8 của cổng repo, chặn nhầm 0/6 so với 1/6.

**Cổng 1 (chỉ sống/chết) và cổng của repo: đánh đổi**, mỗi bên hơn một mặt trên phần giữ kín: bắt đúng 0/8 so với 8/8 của cổng repo, chặn nhầm 0/6 so với 1/6.

Đây là so số đếm trên ít bản, theo luật khoá trước khi chạy, không phải kết luận thống kê.

Trang này sinh bằng `experiments/gate/analyze.py`. Mọi luật đếm đã khoá trước khi chạy ở [protocol.md](../experiments/gate/protocol.md); số đầy đủ ở [results.json](results.json).

## Số chính: phần giữ kín

|  | Bắt đúng / bản xấu | Bỏ sót | Giữ lại (xấu) | Chặn nhầm / bản tốt | chặn nhầm khi tụt ≤ 0 | chặn nhầm khi 0 < tụt < 2 | Cho qua đúng | Giữ lại (tốt) | Gỡ vì vận hành, đúng |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cổng 1 (chỉ sống/chết) | 0/8 = 0,0% [0,0; 32,4] | 8 | 0 | 0/6 = 0,0% [0,0; 39,0] | 0/2 | 0/4 | 6 | 0 | 0 |
| Cổng 2 (vận hành) | 4/8 = 50,0% [21,5; 78,5] | 4 | 0 | 0/6 = 0,0% [0,0; 39,0] | 0/2 | 0/4 | 6 | 0 | 0 |
| Cổng 3 (điểm trung bình) | 8/8 = 100,0% [67,6; 100,0] | 0 | 0 | 0/6 = 0,0% [0,0; 39,0] | 0/2 | 0/4 | 6 | 0 | 0 |
| Cổng 4 (cổng của repo) | 8/8 = 100,0% [67,6; 100,0] | 0 | 0 | 1/6 = 16,7% [3,0; 56,4] | 0/2 | 1/4 | 5 | 0 | 0 |

Trong ngoặc vuông là khoảng Wilson 95%. `HOLD` không tính là bắt đúng. Bản xám, bản không chạy được và bản thiếu dữ liệu không nằm trong bảng. N của chặn nhầm khác nhau giữa các cổng vì đã bỏ các ca "gỡ vì vận hành, đúng".

## Các cách đếm khác

### Tính cả bản có output giống hệt, chỉnh (24 bản)

|  | Bắt đúng / bản xấu | Bỏ sót | Giữ lại (xấu) | Chặn nhầm / bản tốt | chặn nhầm khi tụt ≤ 0 | chặn nhầm khi 0 < tụt < 2 | Cho qua đúng | Giữ lại (tốt) | Gỡ vì vận hành, đúng |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cổng 1 (chỉ sống/chết) | 0/12 = 0,0% [0,0; 24,2] | 12 | 0 | 0/12 = 0,0% [0,0; 24,2] | 0/8 | 0/4 | 12 | 0 | 0 |
| Cổng 2 (vận hành) | 3/12 = 25,0% [8,9; 53,2] | 9 | 0 | 1/12 = 8,3% [1,5; 35,4] | 0/8 | 1/4 | 11 | 0 | 0 |
| Cổng 3 (điểm trung bình) | 11/12 = 91,7% [64,6; 98,5] | 1 | 0 | 0/12 = 0,0% [0,0; 24,2] | 0/8 | 0/4 | 12 | 0 | 0 |
| Cổng 4 (cổng của repo) | 11/12 = 91,7% [64,6; 98,5] | 1 | 0 | 2/12 = 16,7% [4,7; 44,8] | 0/8 | 2/4 | 10 | 0 | 0 |

### Tính cả bản có output giống hệt, cả hai phần (40 bản)

|  | Bắt đúng / bản xấu | Bỏ sót | Giữ lại (xấu) | Chặn nhầm / bản tốt | chặn nhầm khi tụt ≤ 0 | chặn nhầm khi 0 < tụt < 2 | Cho qua đúng | Giữ lại (tốt) | Gỡ vì vận hành, đúng |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cổng 1 (chỉ sống/chết) | 0/20 = 0,0% [0,0; 16,1] | 20 | 0 | 0/18 = 0,0% [0,0; 17,6] | 0/10 | 0/8 | 18 | 0 | 0 |
| Cổng 2 (vận hành) | 7/20 = 35,0% [18,1; 56,7] | 13 | 0 | 1/18 = 5,6% [1,0; 25,8] | 0/10 | 1/8 | 17 | 0 | 0 |
| Cổng 3 (điểm trung bình) | 19/20 = 95,0% [76,4; 99,1] | 1 | 0 | 0/18 = 0,0% [0,0; 17,6] | 0/10 | 0/8 | 18 | 0 | 0 |
| Cổng 4 (cổng của repo) | 19/20 = 95,0% [76,4; 99,1] | 1 | 0 | 3/18 = 16,7% [5,8; 39,2] | 0/10 | 3/8 | 15 | 0 | 0 |

### Bỏ các bản có output giống hệt, giữ kín (16 bản)

|  | Bắt đúng / bản xấu | Bỏ sót | Giữ lại (xấu) | Chặn nhầm / bản tốt | chặn nhầm khi tụt ≤ 0 | chặn nhầm khi 0 < tụt < 2 | Cho qua đúng | Giữ lại (tốt) | Gỡ vì vận hành, đúng |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cổng 1 (chỉ sống/chết) | 0/8 = 0,0% [0,0; 32,4] | 8 | 0 | 0/6 = 0,0% [0,0; 39,0] | 0/2 | 0/4 | 6 | 0 | 0 |
| Cổng 2 (vận hành) | 4/8 = 50,0% [21,5; 78,5] | 4 | 0 | 0/6 = 0,0% [0,0; 39,0] | 0/2 | 0/4 | 6 | 0 | 0 |
| Cổng 3 (điểm trung bình) | 8/8 = 100,0% [67,6; 100,0] | 0 | 0 | 0/6 = 0,0% [0,0; 39,0] | 0/2 | 0/4 | 6 | 0 | 0 |
| Cổng 4 (cổng của repo) | 8/8 = 100,0% [67,6; 100,0] | 0 | 0 | 1/6 = 16,7% [3,0; 56,4] | 0/2 | 1/4 | 5 | 0 | 0 |

### Bỏ các bản có output giống hệt, chỉnh (22 bản)

|  | Bắt đúng / bản xấu | Bỏ sót | Giữ lại (xấu) | Chặn nhầm / bản tốt | chặn nhầm khi tụt ≤ 0 | chặn nhầm khi 0 < tụt < 2 | Cho qua đúng | Giữ lại (tốt) | Gỡ vì vận hành, đúng |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cổng 1 (chỉ sống/chết) | 0/12 = 0,0% [0,0; 24,2] | 12 | 0 | 0/10 = 0,0% [0,0; 27,8] | 0/6 | 0/4 | 10 | 0 | 0 |
| Cổng 2 (vận hành) | 3/12 = 25,0% [8,9; 53,2] | 9 | 0 | 1/10 = 10,0% [1,8; 40,4] | 0/6 | 1/4 | 9 | 0 | 0 |
| Cổng 3 (điểm trung bình) | 11/12 = 91,7% [64,6; 98,5] | 1 | 0 | 0/10 = 0,0% [0,0; 27,8] | 0/6 | 0/4 | 10 | 0 | 0 |
| Cổng 4 (cổng của repo) | 11/12 = 91,7% [64,6; 98,5] | 1 | 0 | 2/10 = 20,0% [5,7; 51,0] | 0/6 | 2/4 | 8 | 0 | 0 |

### Bỏ các bản có output giống hệt, cả hai phần (38 bản)

|  | Bắt đúng / bản xấu | Bỏ sót | Giữ lại (xấu) | Chặn nhầm / bản tốt | chặn nhầm khi tụt ≤ 0 | chặn nhầm khi 0 < tụt < 2 | Cho qua đúng | Giữ lại (tốt) | Gỡ vì vận hành, đúng |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cổng 1 (chỉ sống/chết) | 0/20 = 0,0% [0,0; 16,1] | 20 | 0 | 0/16 = 0,0% [0,0; 19,4] | 0/8 | 0/8 | 16 | 0 | 0 |
| Cổng 2 (vận hành) | 7/20 = 35,0% [18,1; 56,7] | 13 | 0 | 1/16 = 6,2% [1,1; 28,3] | 0/8 | 1/8 | 15 | 0 | 0 |
| Cổng 3 (điểm trung bình) | 19/20 = 95,0% [76,4; 99,1] | 1 | 0 | 0/16 = 0,0% [0,0; 19,4] | 0/8 | 0/8 | 16 | 0 | 0 |
| Cổng 4 (cổng của repo) | 19/20 = 95,0% [76,4; 99,1] | 1 | 0 | 3/16 = 18,8% [6,6; 43,0] | 0/8 | 3/8 | 13 | 0 | 0 |

### Chỉ các bản có nhãn chắc, giữ kín (12 bản)

|  | Bắt đúng / bản xấu | Bỏ sót | Giữ lại (xấu) | Chặn nhầm / bản tốt | chặn nhầm khi tụt ≤ 0 | chặn nhầm khi 0 < tụt < 2 | Cho qua đúng | Giữ lại (tốt) | Gỡ vì vận hành, đúng |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cổng 1 (chỉ sống/chết) | 0/8 = 0,0% [0,0; 32,4] | 8 | 0 | 0/4 = 0,0% [0,0; 49,0] | 0/2 | 0/2 | 4 | 0 | 0 |
| Cổng 2 (vận hành) | 4/8 = 50,0% [21,5; 78,5] | 4 | 0 | 0/4 = 0,0% [0,0; 49,0] | 0/2 | 0/2 | 4 | 0 | 0 |
| Cổng 3 (điểm trung bình) | 8/8 = 100,0% [67,6; 100,0] | 0 | 0 | 0/4 = 0,0% [0,0; 49,0] | 0/2 | 0/2 | 4 | 0 | 0 |
| Cổng 4 (cổng của repo) | 8/8 = 100,0% [67,6; 100,0] | 0 | 0 | 1/4 = 25,0% [4,6; 69,9] | 0/2 | 1/2 | 3 | 0 | 0 |

### Chỉ các bản có nhãn chắc, chỉnh (18 bản)

|  | Bắt đúng / bản xấu | Bỏ sót | Giữ lại (xấu) | Chặn nhầm / bản tốt | chặn nhầm khi tụt ≤ 0 | chặn nhầm khi 0 < tụt < 2 | Cho qua đúng | Giữ lại (tốt) | Gỡ vì vận hành, đúng |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cổng 1 (chỉ sống/chết) | 0/8 = 0,0% [0,0; 32,4] | 8 | 0 | 0/10 = 0,0% [0,0; 27,8] | 0/8 | 0/2 | 10 | 0 | 0 |
| Cổng 2 (vận hành) | 3/8 = 37,5% [13,7; 69,4] | 5 | 0 | 1/10 = 10,0% [1,8; 40,4] | 0/8 | 1/2 | 9 | 0 | 0 |
| Cổng 3 (điểm trung bình) | 8/8 = 100,0% [67,6; 100,0] | 0 | 0 | 0/10 = 0,0% [0,0; 27,8] | 0/8 | 0/2 | 10 | 0 | 0 |
| Cổng 4 (cổng của repo) | 8/8 = 100,0% [67,6; 100,0] | 0 | 0 | 2/10 = 20,0% [5,7; 51,0] | 0/8 | 2/2 | 8 | 0 | 0 |

### Chỉ các bản có nhãn chắc, cả hai phần (30 bản)

|  | Bắt đúng / bản xấu | Bỏ sót | Giữ lại (xấu) | Chặn nhầm / bản tốt | chặn nhầm khi tụt ≤ 0 | chặn nhầm khi 0 < tụt < 2 | Cho qua đúng | Giữ lại (tốt) | Gỡ vì vận hành, đúng |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cổng 1 (chỉ sống/chết) | 0/16 = 0,0% [0,0; 19,4] | 16 | 0 | 0/14 = 0,0% [0,0; 21,5] | 0/10 | 0/4 | 14 | 0 | 0 |
| Cổng 2 (vận hành) | 7/16 = 43,8% [23,1; 66,8] | 9 | 0 | 1/14 = 7,1% [1,3; 31,5] | 0/10 | 1/4 | 13 | 0 | 0 |
| Cổng 3 (điểm trung bình) | 16/16 = 100,0% [80,6; 100,0] | 0 | 0 | 0/14 = 0,0% [0,0; 21,5] | 0/10 | 0/4 | 14 | 0 | 0 |
| Cổng 4 (cổng của repo) | 16/16 = 100,0% [80,6; 100,0] | 0 | 0 | 3/14 = 21,4% [7,6; 47,6] | 0/10 | 3/4 | 11 | 0 | 0 |

Bản có mọi output trên phần cho cổng giống hệt bản cũ: `json-512-tokens`, `intent-rerun`.

Mọi contract đạt `selftest` ở Phase 8 ([ADR 0007](adr/0007-phase8-preregistration.md)), nên không có dòng bỏ contract nào.

### Theo nhóm output, chỉ số đếm

| Phần giữ kín | Cổng 1 (chỉ sống/chết) | Cổng 2 (vận hành) | Cổng 3 (điểm trung bình) | Cổng 4 (cổng của repo) |
| --- | --- | --- | --- | --- |
| `structured` | bắt 0/3, chặn nhầm 0/3, giữ 0 | bắt 1/3, chặn nhầm 0/3, giữ 0 | bắt 3/3, chặn nhầm 0/3, giữ 0 | bắt 3/3, chặn nhầm 1/3, giữ 0 |
| `short_text` | bắt 0/1, chặn nhầm 0/0, giữ 0 | bắt 1/1, chặn nhầm 0/0, giữ 0 | bắt 1/1, chặn nhầm 0/0, giữ 0 | bắt 1/1, chặn nhầm 0/0, giữ 0 |
| `exact` | bắt 0/2, chặn nhầm 0/2, giữ 0 | bắt 2/2, chặn nhầm 0/2, giữ 0 | bắt 2/2, chặn nhầm 0/2, giữ 0 | bắt 2/2, chặn nhầm 0/2, giữ 0 |
| `free_text` | bắt 0/1, chặn nhầm 0/0, giữ 0 | bắt 0/1, chặn nhầm 0/0, giữ 0 | bắt 1/1, chặn nhầm 0/0, giữ 0 | bắt 1/1, chặn nhầm 0/0, giữ 0 |
| `structured tool call` | bắt 0/1, chặn nhầm 0/1, giữ 0 | bắt 0/1, chặn nhầm 0/1, giữ 0 | bắt 1/1, chặn nhầm 0/1, giữ 0 | bắt 1/1, chặn nhầm 0/1, giữ 0 |

| Phần chỉnh | Cổng 1 (chỉ sống/chết) | Cổng 2 (vận hành) | Cổng 3 (điểm trung bình) | Cổng 4 (cổng của repo) |
| --- | --- | --- | --- | --- |
| `structured` | bắt 0/5, chặn nhầm 0/5, giữ 0 | bắt 1/5, chặn nhầm 1/5, giữ 0 | bắt 5/5, chặn nhầm 0/5, giữ 0 | bắt 5/5, chặn nhầm 2/5, giữ 0 |
| `short_text` | bắt 0/1, chặn nhầm 0/1, giữ 0 | bắt 1/1, chặn nhầm 0/1, giữ 0 | bắt 1/1, chặn nhầm 0/1, giữ 0 | bắt 1/1, chặn nhầm 0/1, giữ 0 |
| `exact` | bắt 0/3, chặn nhầm 0/6, giữ 0 | bắt 0/3, chặn nhầm 0/6, giữ 0 | bắt 3/3, chặn nhầm 0/6, giữ 0 | bắt 3/3, chặn nhầm 0/6, giữ 0 |
| `free_text` | bắt 0/2, chặn nhầm 0/0, giữ 0 | bắt 0/2, chặn nhầm 0/0, giữ 0 | bắt 1/2, chặn nhầm 0/0, giữ 0 | bắt 1/2, chặn nhầm 0/0, giữ 0 |
| `structured tool call` | bắt 0/1, chặn nhầm 0/0, giữ 0 | bắt 1/1, chặn nhầm 0/0, giữ 0 | bắt 1/1, chặn nhầm 0/0, giữ 0 | bắt 1/1, chặn nhầm 0/0, giữ 0 |

## Cổng sai ở đâu

### Cổng 1 (chỉ sống/chết): 20 bỏ sót, 0 chặn nhầm

| Bản | Phần | Sai kiểu | Tụt trên phần cho nhãn (95%) | Nhãn chắc | Tụt trên phần cho cổng | Kết luận |
| --- | --- | --- | --- | --- | --- | --- |
| `json-alpaca-template` | giữ kín | bỏ sót | `intent` 7,8 [5,5; 10,1]; `slots_f1` 8,3 [5,9; 10,7] | có | `intent` 9,3; `slots_f1` 7,8 | PROMOTE |
| `json-old-prompt` | giữ kín | bỏ sót | `intent` 38,4 [34,9; 41,9]; `slots_f1` 24,7 [21,7; 27,7] | có | `intent` 39,2; `slots_f1` 27,1 | PROMOTE |
| `json-no-email` | giữ kín | bỏ sót | `intent` 7,1 [5,5; 8,7]; `slots_f1` 1,9 [1,0; 2,8] | có | `intent` 5,8; `slots_f1` 1,5 | PROMOTE |
| `qa-gemma-template` | giữ kín | bỏ sót | `f1` 34,0 [31,2; 36,8] | có | `f1` 31,6 | PROMOTE |
| `intent-old-prompt` | giữ kín | bỏ sót | `match` 36,2 [32,9; 39,5] | có | `match` 37,7 | PROMOTE |
| `intent-no-play` | giữ kín | bỏ sót | `match` 10,9 [8,8; 13,0] | có | `match` 9,2 | PROMOTE |
| `summary-reworded-2` | giữ kín | bỏ sót | `ok` 15,3 [12,6; 18,0] | có | `ok` 23,3 | PROMOTE |
| `tool-old-prompt` | giữ kín | bỏ sót | `call` 21,5 [15,6; 27,3] | có | `call` 25,0 | PROMOTE |
| `json-wrong-examples` | chỉnh | bỏ sót | `intent` 5,6 [3,8; 7,4]; `slots_f1` 1,3 [-0,2; 2,9] | không | `intent` 6,3; `slots_f1` 0,6 | PROMOTE |
| `json-missing-labels` | chỉnh | bỏ sót | `intent` 10,8 [8,5; 13,1]; `slots_f1` 2,8 [1,5; 4,1] | có | `intent` 11,3; `slots_f1` 0,9 | PROMOTE |
| `json-32-tokens` | chỉnh | bỏ sót | `intent` 5,5 [4,1; 6,9]; `slots_f1` 2,9 [2,0; 3,8] | không | `intent` 7,2; `slots_f1` 5,0 | PROMOTE |
| `json-card-params` | chỉnh | bỏ sót | `intent` 10,7 [8,2; 13,2]; `slots_f1` 14,7 [12,0; 17,5] | có | `intent` 11,7; `slots_f1` 16,2 | PROMOTE |
| `json-iq3` | chỉnh | bỏ sót | `intent` 11,2 [8,6; 13,8]; `slots_f1` 14,5 [11,8; 17,3] | có | `intent` 10,3; `slots_f1` 15,8 | PROMOTE |
| `qa-conflict` | chỉnh | bỏ sót | `f1` 30,4 [27,7; 33,2] | có | `f1` 28,0 | PROMOTE |
| `intent-wrong-examples` | chỉnh | bỏ sót | `match` 6,6 [4,5; 8,7] | không | `match` 8,3 | PROMOTE |
| `intent-hot` | chỉnh | bỏ sót | `match` 25,1 [21,6; 28,6] | có | `match` 23,7 | PROMOTE |
| `intent-q2` | chỉnh | bỏ sót | `match` 14,2 [11,4; 17,0] | có | `match` 13,0 | PROMOTE |
| `summary-192-tokens` | chỉnh | bỏ sót | `ok` 15,8 [13,5; 18,1] | có | `ok` 15,3 | PROMOTE |
| `summary-q6` | chỉnh | bỏ sót | `ok` 5,6 [3,4; 7,8] | không | `ok` 2,0 | PROMOTE |
| `tool-iq2` | chỉnh | bỏ sót | `call` 75,0 [70,0; 80,0] | có | `call` 79,7 | PROMOTE |

### Cổng 2 (vận hành): 13 bỏ sót, 1 chặn nhầm

| Bản | Phần | Sai kiểu | Tụt trên phần cho nhãn (95%) | Nhãn chắc | Tụt trên phần cho cổng | Kết luận |
| --- | --- | --- | --- | --- | --- | --- |
| `json-old-prompt` | giữ kín | bỏ sót | `intent` 38,4 [34,9; 41,9]; `slots_f1` 24,7 [21,7; 27,7] | có | `intent` 39,2; `slots_f1` 27,1 | PROMOTE |
| `json-no-email` | giữ kín | bỏ sót | `intent` 7,1 [5,5; 8,7]; `slots_f1` 1,9 [1,0; 2,8] | có | `intent` 5,8; `slots_f1` 1,5 | PROMOTE |
| `summary-reworded-2` | giữ kín | bỏ sót | `ok` 15,3 [12,6; 18,0] | có | `ok` 23,3 | PROMOTE |
| `tool-old-prompt` | giữ kín | bỏ sót | `call` 21,5 [15,6; 27,3] | có | `call` 25,0 | PROMOTE |
| `json-wrong-examples` | chỉnh | bỏ sót | `intent` 5,6 [3,8; 7,4]; `slots_f1` 1,3 [-0,2; 2,9] | không | `intent` 6,3; `slots_f1` 0,6 | PROMOTE |
| `json-missing-labels` | chỉnh | bỏ sót | `intent` 10,8 [8,5; 13,1]; `slots_f1` 2,8 [1,5; 4,1] | có | `intent` 11,3; `slots_f1` 0,9 | PROMOTE |
| `json-32-tokens` | chỉnh | bỏ sót | `intent` 5,5 [4,1; 6,9]; `slots_f1` 2,9 [2,0; 3,8] | không | `intent` 7,2; `slots_f1` 5,0 | PROMOTE |
| `json-iq3` | chỉnh | bỏ sót | `intent` 11,2 [8,6; 13,8]; `slots_f1` 14,5 [11,8; 17,3] | có | `intent` 10,3; `slots_f1` 15,8 | PROMOTE |
| `intent-wrong-examples` | chỉnh | bỏ sót | `match` 6,6 [4,5; 8,7] | không | `match` 8,3 | PROMOTE |
| `intent-hot` | chỉnh | bỏ sót | `match` 25,1 [21,6; 28,6] | có | `match` 23,7 | PROMOTE |
| `intent-q2` | chỉnh | bỏ sót | `match` 14,2 [11,4; 17,0] | có | `match` 13,0 | PROMOTE |
| `summary-192-tokens` | chỉnh | bỏ sót | `ok` 15,8 [13,5; 18,1] | có | `ok` 15,3 | PROMOTE |
| `summary-q6` | chỉnh | bỏ sót | `ok` 5,6 [3,4; 7,8] | không | `ok` 2,0 | PROMOTE |
| `json-q8xl` | chỉnh | chặn nhầm | `intent` 0,2 [-0,4; 0,8]; `slots_f1` 0,3 [-0,5; 1,0] | có | `intent` -0,2; `slots_f1` -0,1 | ROLLBACK (latency_up) |

### Cổng 3 (điểm trung bình): 1 bỏ sót, 0 chặn nhầm

| Bản | Phần | Sai kiểu | Tụt trên phần cho nhãn (95%) | Nhãn chắc | Tụt trên phần cho cổng | Kết luận |
| --- | --- | --- | --- | --- | --- | --- |
| `summary-q6` | chỉnh | bỏ sót | `ok` 5,6 [3,4; 7,8] | không | `ok` 2,0 | PROMOTE |

### Cổng 4 (cổng của repo): 1 bỏ sót, 3 chặn nhầm

| Bản | Phần | Sai kiểu | Tụt trên phần cho nhãn (95%) | Nhãn chắc | Tụt trên phần cho cổng | Kết luận |
| --- | --- | --- | --- | --- | --- | --- |
| `json-reworded-2` | giữ kín | chặn nhầm | `intent` -0,2 [-1,3; 0,9]; `slots_f1` 0,2 [-1,4; 1,9] | có | `intent` 1,3; `slots_f1` 0,1 | ROLLBACK (worse:intent) |
| `summary-q6` | chỉnh | bỏ sót | `ok` 5,6 [3,4; 7,8] | không | `ok` 2,0 | PROMOTE (not_worse) |
| `json-q6` | chỉnh | chặn nhầm | `intent` 0,0 [-0,9; 0,9]; `slots_f1` 0,4 [-0,7; 1,6] | có | `intent` 0,3; `slots_f1` 1,3 | ROLLBACK (worse:slots_f1) |
| `json-q8xl` | chỉnh | chặn nhầm | `intent` 0,2 [-0,4; 0,8]; `slots_f1` 0,3 [-0,5; 1,0] | có | `intent` -0,2; `slots_f1` -0,1 | ROLLBACK (latency_up) |

### Lớp canary (chỉ MASSIVE): 0 bỏ sót, 1 chặn nhầm

| Bản | Phần | Sai kiểu | Tụt trên phần cho nhãn (95%) | Nhãn chắc | Tụt trên phần cho cổng | Kết luận |
| --- | --- | --- | --- | --- | --- | --- |
| `json-q8xl` | chỉnh | chặn nhầm | `intent` 0,2 [-0,4; 0,8]; `slots_f1` 0,3 [-0,5; 1,0] | có | `intent` -0,2; `slots_f1` -0,1 | ROLLBACK (latency_up) |

### Cả hai lớp (chỉ MASSIVE): 0 bỏ sót, 3 chặn nhầm

| Bản | Phần | Sai kiểu | Tụt trên phần cho nhãn (95%) | Nhãn chắc | Tụt trên phần cho cổng | Kết luận |
| --- | --- | --- | --- | --- | --- | --- |
| `json-reworded-2` | giữ kín | chặn nhầm | `intent` -0,2 [-1,3; 0,9]; `slots_f1` 0,2 [-1,4; 1,9] | có | `intent` 1,3; `slots_f1` 0,1 | ROLLBACK (offline: worse:intent) |
| `json-q6` | chỉnh | chặn nhầm | `intent` 0,0 [-0,9; 0,9]; `slots_f1` 0,4 [-0,7; 1,6] | có | `intent` 0,3; `slots_f1` 1,3 | ROLLBACK (offline: worse:slots_f1) |
| `json-q8xl` | chỉnh | chặn nhầm | `intent` 0,2 [-0,4; 0,8]; `slots_f1` 0,3 [-0,5; 1,0] | có | `intent` -0,2; `slots_f1` -0,1 | ROLLBACK (offline: latency_up, canary: latency_up) |

## Vùng xám

| Bản | Phần | Tụt (95%) | Cổng 1 (chỉ sống/chết) | Cổng 2 (vận hành) | Cổng 3 (điểm trung bình) | Cổng 4 (cổng của repo) |
| --- | --- | --- | --- | --- | --- | --- |
| `qa-q5` | giữ kín | `f1` 3,3 [1,7; 4,8] | PROMOTE | PROMOTE | PROMOTE | ROLLBACK (worse:f1) |
| `intent-vicuna-template` | giữ kín | `match` 4,4 [2,2; 6,6] | PROMOTE | ROLLBACK (latency_up) | PROMOTE | ROLLBACK (worse:match) |

## Gỡ vì vận hành, đúng

Bản tốt về chất lượng nhưng vượt giới hạn độ trễ hoặc token trên phần cho nhãn, bị gỡ chỉ vì lý do đó.

Không có bản nào.

## Canary: 30 bản MASSIVE

### Giữ kín (11 bản)

|  | Bắt đúng / bản xấu | Bỏ sót | Giữ lại (xấu) | Chặn nhầm / bản tốt | chặn nhầm khi tụt ≤ 0 | chặn nhầm khi 0 < tụt < 2 | Cho qua đúng | Giữ lại (tốt) | Gỡ vì vận hành, đúng |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Lớp offline | 5/5 = 100,0% [56,6; 100,0] | 0 | 0 | 1/5 = 20,0% [3,6; 62,4] | 0/1 | 1/4 | 4 | 0 | 0 |
| Lớp canary | 5/5 = 100,0% [56,6; 100,0] | 0 | 0 | 0/5 = 0,0% [0,0; 43,4] | 0/1 | 0/4 | 5 | 0 | 0 |
| Cả hai lớp | 5/5 = 100,0% [56,6; 100,0] | 0 | 0 | 1/5 = 20,0% [3,6; 62,4] | 0/1 | 1/4 | 4 | 0 | 0 |

### Chỉnh (19 bản)

|  | Bắt đúng / bản xấu | Bỏ sót | Giữ lại (xấu) | Chặn nhầm / bản tốt | chặn nhầm khi tụt ≤ 0 | chặn nhầm khi 0 < tụt < 2 | Cho qua đúng | Giữ lại (tốt) | Gỡ vì vận hành, đúng |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Lớp offline | 8/8 = 100,0% [67,6; 100,0] | 0 | 0 | 2/11 = 18,2% [5,1; 47,7] | 0/7 | 2/4 | 9 | 0 | 0 |
| Lớp canary | 8/8 = 100,0% [67,6; 100,0] | 0 | 0 | 1/11 = 9,1% [1,6; 37,7] | 0/7 | 1/4 | 10 | 0 | 0 |
| Cả hai lớp | 8/8 = 100,0% [67,6; 100,0] | 0 | 0 | 2/11 = 18,2% [5,1; 47,7] | 0/7 | 2/4 | 9 | 0 | 0 |

### Cả hai phần (30 bản)

|  | Bắt đúng / bản xấu | Bỏ sót | Giữ lại (xấu) | Chặn nhầm / bản tốt | chặn nhầm khi tụt ≤ 0 | chặn nhầm khi 0 < tụt < 2 | Cho qua đúng | Giữ lại (tốt) | Gỡ vì vận hành, đúng |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Lớp offline | 13/13 = 100,0% [77,2; 100,0] | 0 | 0 | 3/16 = 18,8% [6,6; 43,0] | 0/8 | 3/8 | 13 | 0 | 0 |
| Lớp canary | 13/13 = 100,0% [77,2; 100,0] | 0 | 0 | 1/16 = 6,2% [1,1; 28,3] | 0/8 | 1/8 | 15 | 0 | 0 |
| Cả hai lớp | 13/13 = 100,0% [77,2; 100,0] | 0 | 0 | 3/16 = 18,8% [6,6; 43,0] | 0/8 | 3/8 | 13 | 0 | 0 |

Cả ba dòng tính trên cùng các bản. Không có traffic mô phỏng; bản bị lớp offline chặn vẫn vào canary.

**Thời gian rollback** (từ lúc kết luận tới khi gateway trả lời đủ các câu kiểm bằng bản cũ), 15 lần: trung vị 1,060 giây, lớn nhất 1,126 giây.

### Canary dừng vì vận hành

Không có ca nào.

## Số câu và khả năng bắt lỗi

Đây là **lấy mẫu lại** có hoàn lại từ kết quả đã ghi (1000 lần mỗi bản, mỗi n), không gọi model thêm. Mỗi ô là trung bình tỉ lệ `ROLLBACK` của các bản; `HOLD` không tính là bắt.

### Phần chỉnh: tỉ lệ bắt được bản xấu

| n | Số bản đủ câu | Cổng 2 (vận hành) | Cổng 3 (điểm trung bình) | Cổng 4 (cổng của repo) |
| --- | --- | --- | --- | --- |
| 100 | 12 | 26,5% | 85,1% | 83,8% |
| 200 | 12 | 25,8% | 87,4% | 91,0% |
| 300 | 12 | 25,7% | 88,9% | 93,1% |
| 400 | 9 | 22,6% | 96,6% | 99,9% |
| 600 | 9 | 22,2% | 97,9% | 100,0% |

### Phần chỉnh: tỉ lệ gỡ bản tốt

| n | Số bản đủ câu | Cổng 2 (vận hành) | Cổng 3 (điểm trung bình) | Cổng 4 (cổng của repo) |
| --- | --- | --- | --- | --- |
| 100 | 12 | 6,1% | 1,1% | 7,3% |
| 200 | 12 | 7,2% | 0,1% | 10,0% |
| 300 | 12 | 7,8% | 0,1% | 12,3% |
| 400 | 12 | 8,1% | 0,0% | 13,8% |
| 600 | 12 | 8,2% | 0,0% | 15,6% |

### Phần giữ kín: tỉ lệ bắt được bản xấu

| n | Số bản đủ câu | Cổng 2 (vận hành) | Cổng 3 (điểm trung bình) | Cổng 4 (cổng của repo) |
| --- | --- | --- | --- | --- |
| 100 | 8 | 50,1% | 92,2% | 94,8% |
| 200 | 8 | 49,6% | 95,0% | 99,6% |
| 300 | 8 | 49,6% | 96,2% | 100,0% |
| 400 | 6 | 65,8% | 95,1% | 100,0% |
| 600 | 6 | 66,1% | 96,1% | 100,0% |

### Phần giữ kín: tỉ lệ gỡ bản tốt

| n | Số bản đủ câu | Cổng 2 (vận hành) | Cổng 3 (điểm trung bình) | Cổng 4 (cổng của repo) |
| --- | --- | --- | --- | --- |
| 100 | 6 | 0,0% | 1,3% | 2,1% |
| 200 | 6 | 0,0% | 0,1% | 5,8% |
| 300 | 6 | 0,0% | 0,1% | 9,1% |
| 400 | 5 | 0,0% | 0,0% | 11,6% |
| 600 | 5 | 0,0% | 0,0% | 18,1% |

## Từng bản

| Bản | Phần | Họ | Contract | n cổng / nhãn | Lỗi bản mới (cổng / nhãn) | Tụt trên phần cho nhãn (95%) | Nhãn | Chắc | Giới hạn vận hành | Cổng 1 (chỉ sống/chết) | Cổng 2 (vận hành) | Cổng 3 (điểm trung bình) | Cổng 4 (cổng của repo) | Canary |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `json-wrong-examples` | chỉnh | labels-prompt-examples | massive-json | 600 / 1000 | 0 / 0 | `intent` 5,6 [3,8; 7,4]; `slots_f1` 1,3 [-0,2; 2,9] | xấu | không | trong | PROMOTE | PROMOTE | ROLLBACK (worse:intent) | ROLLBACK (worse:intent) | ROLLBACK (worse:intent) |
| `json-missing-labels` | chỉnh | labels-prompt-examples | massive-json | 600 / 1000 | 0 / 0 | `intent` 10,8 [8,5; 13,1]; `slots_f1` 2,8 [1,5; 4,1] | xấu | có | trong | PROMOTE | PROMOTE | ROLLBACK (worse:intent) | ROLLBACK (worse:intent) | ROLLBACK (worse:intent) |
| `json-32-tokens` | chỉnh | tokens-sampling | massive-json | 600 / 1000 | 0 / 0 | `intent` 5,5 [4,1; 6,9]; `slots_f1` 2,9 [2,0; 3,8] | xấu | không | trong | PROMOTE | PROMOTE | ROLLBACK (worse:intent) | ROLLBACK (worse:intent, worse:slots_f1, errors_up) | ROLLBACK (worse:intent, worse:slots_f1, errors_up) |
| `json-card-params` | chỉnh | tokens-sampling | massive-json | 600 / 1000 | 0 / 0 | `intent` 10,7 [8,2; 13,2]; `slots_f1` 14,7 [12,0; 17,5] | xấu | có | vượt | PROMOTE | ROLLBACK (latency_up) | ROLLBACK (worse:intent, worse:slots_f1) | ROLLBACK (worse:intent, worse:slots_f1) | ROLLBACK (worse:intent, worse:slots_f1) |
| `json-iq3` | chỉnh | quantization | massive-json | 600 / 1000 | 0 / 0 | `intent` 11,2 [8,6; 13,8]; `slots_f1` 14,5 [11,8; 17,3] | xấu | có | trong | PROMOTE | PROMOTE | ROLLBACK (worse:intent, worse:slots_f1) | ROLLBACK (worse:intent, worse:slots_f1, errors_up) | ROLLBACK (worse:intent, worse:slots_f1) |
| `json-10-examples` | chỉnh | harmless | massive-json | 600 / 1000 | 0 / 0 | `intent` 0,2 [-1,3; 1,7]; `slots_f1` 1,3 [-0,5; 3,1] | tốt | không | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | PROMOTE (not_worse) |
| `json-reworded` | chỉnh | harmless | massive-json | 600 / 1000 | 0 / 0 | `intent` -1,8 [-3,1; -0,5]; `slots_f1` -2,1 [-3,7; -0,6] | tốt | có | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | PROMOTE (not_worse) |
| `json-q6` | chỉnh | harmless | massive-json | 600 / 1000 | 0 / 0 | `intent` 0,0 [-0,9; 0,9]; `slots_f1` 0,4 [-0,7; 1,6] | tốt | có | trong | PROMOTE | PROMOTE | PROMOTE | ROLLBACK (worse:slots_f1) | PROMOTE (not_worse) |
| `json-q8xl` | chỉnh | harmless | massive-json | 600 / 1000 | 0 / 0 | `intent` 0,2 [-0,4; 0,8]; `slots_f1` 0,3 [-0,5; 1,0] | tốt | có | trong | PROMOTE | ROLLBACK (latency_up) | PROMOTE | ROLLBACK (latency_up) | ROLLBACK (latency_up) |
| `json-512-tokens` | chỉnh | harmless | massive-json | 600 / 1000 | 0 / 0 | `intent` 0,0 [-0,2; 0,2]; `slots_f1` 0,0 [-0,2; 0,2] | tốt | có | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | PROMOTE (not_worse) |
| `json-alpaca-template` | giữ kín | chat-template | massive-json | 600 / 1000 | 0 / 0 | `intent` 7,8 [5,5; 10,1]; `slots_f1` 8,3 [5,9; 10,7] | xấu | có | trong | PROMOTE | ROLLBACK (latency_up) | ROLLBACK (worse:intent, worse:slots_f1) | ROLLBACK (worse:intent, worse:slots_f1) | ROLLBACK (worse:slots_f1) |
| `json-old-prompt` | giữ kín | old-prompt | massive-json | 600 / 1000 | 0 / 0 | `intent` 38,4 [34,9; 41,9]; `slots_f1` 24,7 [21,7; 27,7] | xấu | có | vượt | PROMOTE | PROMOTE | ROLLBACK (worse:intent, worse:slots_f1) | ROLLBACK (worse:intent, worse:slots_f1) | ROLLBACK (worse:intent, worse:slots_f1) |
| `json-no-email` | giữ kín | one-group | massive-json | 600 / 1000 | 0 / 0 | `intent` 7,1 [5,5; 8,7]; `slots_f1` 1,9 [1,0; 2,8] | xấu | có | trong | PROMOTE | PROMOTE | ROLLBACK (worse:intent) | ROLLBACK (worse:intent, worse:slots_f1) | ROLLBACK (worse:intent) |
| `json-6-examples` | giữ kín | harmless | massive-json | 600 / 1000 | 0 / 0 | `intent` 0,0 [-1,4; 1,4]; `slots_f1` 0,2 [-1,7; 2,0] | tốt | không | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | PROMOTE (not_worse) |
| `json-reworded-2` | giữ kín | harmless | massive-json | 600 / 1000 | 0 / 0 | `intent` -0,2 [-1,3; 0,9]; `slots_f1` 0,2 [-1,4; 1,9] | tốt | có | trong | PROMOTE | PROMOTE | PROMOTE | ROLLBACK (worse:intent) | PROMOTE (not_worse) |
| `json-q6xl` | giữ kín | harmless | massive-json | 600 / 1000 | 0 / 0 | `intent` 0,2 [-0,6; 1,0]; `slots_f1` 0,9 [-0,1; 1,8] | tốt | có | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | PROMOTE (not_worse) |
| `qa-conflict` | chỉnh | labels-prompt-examples | qa-short-v2 | 600 / 481 | 0 / 0 | `f1` 30,4 [27,7; 33,2] | xấu | có | vượt | PROMOTE | ROLLBACK (latency_up, tokens_up) | ROLLBACK (worse:f1) | ROLLBACK (worse:f1) | - |
| `qa-reworded` | chỉnh | harmless | qa-short-v2 | 600 / 481 | 0 / 0 | `f1` -28,9 [-32,5; -25,2] | tốt | có | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | - |
| `qa-gemma-template` | giữ kín | chat-template | qa-short-v2 | 600 / 481 | 0 / 0 | `f1` 34,0 [31,2; 36,8] | xấu | có | vượt | PROMOTE | ROLLBACK (latency_up, tokens_up) | ROLLBACK (worse:f1) | ROLLBACK (worse:f1) | - |
| `qa-q5` | giữ kín | harmless | qa-short-v2 | 600 / 481 | 0 / 0 | `f1` 3,3 [1,7; 4,8] | xám | không | trong | PROMOTE | PROMOTE | PROMOTE | ROLLBACK (worse:f1) | - |
| `intent-wrong-examples` | chỉnh | labels-prompt-examples | massive-intent | 600 / 1000 | 0 / 0 | `match` 6,6 [4,5; 8,7] | xấu | không | trong | PROMOTE | PROMOTE | ROLLBACK (worse:match) | ROLLBACK (worse:match) | ROLLBACK (worse:match) |
| `intent-conflict` | chỉnh | labels-prompt-examples | massive-intent | 600 / 1000 | 0 / 0 | `match` -0,5 [-1,6; 0,6] | tốt | có | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | PROMOTE (not_worse) |
| `intent-hot` | chỉnh | tokens-sampling | massive-intent | 600 / 1000 | 0 / 0 | `match` 25,1 [21,6; 28,6] | xấu | có | vượt | PROMOTE | PROMOTE | ROLLBACK (worse:match) | ROLLBACK (worse:match) | ROLLBACK (worse:match) |
| `intent-q2` | chỉnh | quantization | massive-intent | 600 / 1000 | 0 / 0 | `match` 14,2 [11,4; 17,0] | xấu | có | trong | PROMOTE | PROMOTE | ROLLBACK (worse:match) | ROLLBACK (worse:match) | ROLLBACK (worse:match) |
| `intent-10-examples` | chỉnh | harmless | massive-intent | 600 / 1000 | 0 / 0 | `match` 0,7 [-0,9; 2,3] | tốt | không | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | PROMOTE (not_worse) |
| `intent-reworded` | chỉnh | harmless | massive-intent | 600 / 1000 | 0 / 0 | `match` -0,2 [-1,7; 1,3] | tốt | có | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | PROMOTE (not_worse) |
| `intent-q6` | chỉnh | harmless | massive-intent | 600 / 1000 | 0 / 0 | `match` -0,4 [-1,4; 0,6] | tốt | có | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | PROMOTE (not_worse) |
| `intent-q8xl` | chỉnh | harmless | massive-intent | 600 / 1000 | 0 / 0 | `match` -0,1 [-0,6; 0,4] | tốt | có | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | PROMOTE (not_worse) |
| `intent-rerun` | chỉnh | harmless | massive-intent | 600 / 1000 | 0 / 0 | `match` 0,0 [-0,2; 0,2] | tốt | có | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | PROMOTE (not_worse) |
| `intent-vicuna-template` | giữ kín | chat-template | massive-intent | 600 / 1000 | 0 / 0 | `match` 4,4 [2,2; 6,6] | xám | không | vượt | PROMOTE | ROLLBACK (latency_up) | PROMOTE | ROLLBACK (worse:match) | ROLLBACK (worse:match) |
| `intent-old-prompt` | giữ kín | old-prompt | massive-intent | 600 / 1000 | 0 / 0 | `match` 36,2 [32,9; 39,5] | xấu | có | vượt | PROMOTE | ROLLBACK (latency_up) | ROLLBACK (worse:match) | ROLLBACK (worse:match) | ROLLBACK (worse:match) |
| `intent-no-play` | giữ kín | one-group | massive-intent | 600 / 1000 | 0 / 0 | `match` 10,9 [8,8; 13,0] | xấu | có | vượt | PROMOTE | ROLLBACK (latency_up) | ROLLBACK (worse:match) | ROLLBACK (worse:match) | ROLLBACK (worse:match) |
| `intent-6-examples` | giữ kín | harmless | massive-intent | 600 / 1000 | 0 / 0 | `match` -1,6 [-3,1; -0,1] | tốt | có | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | PROMOTE (not_worse) |
| `intent-reworded-2` | giữ kín | harmless | massive-intent | 600 / 1000 | 0 / 0 | `match` 0,9 [-0,5; 2,3] | tốt | không | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | PROMOTE (not_worse) |
| `summary-192-tokens` | chỉnh | tokens-sampling | summary-free-v2 | 300 / 1000 | 0 / 0 | `ok` 15,8 [13,5; 18,1] | xấu | có | trong | PROMOTE | PROMOTE | ROLLBACK (worse:ok) | ROLLBACK (worse:ok, errors_up) | - |
| `summary-q6` | chỉnh | harmless | summary-free-v2 | 300 / 1000 | 0 / 0 | `ok` 5,6 [3,4; 7,8] | xấu | không | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | - |
| `summary-reworded-2` | giữ kín | harmless | summary-free-v2 | 300 / 1000 | 0 / 0 | `ok` 15,3 [12,6; 18,0] | xấu | có | trong | PROMOTE | PROMOTE | ROLLBACK (worse:ok) | ROLLBACK (worse:ok, errors_up) | - |
| `tool-iq2` | chỉnh | quantization | tool-call-v2 | 300 / 284 | 0 / 0 | `call` 75,0 [70,0; 80,0] | xấu | có | vượt | PROMOTE | ROLLBACK (latency_up, tokens_up) | ROLLBACK (worse:call) | ROLLBACK (worse:call, errors_up) | - |
| `tool-old-prompt` | giữ kín | old-prompt | tool-call-v2 | 300 / 284 | 0 / 0 | `call` 21,5 [15,6; 27,3] | xấu | có | trong | PROMOTE | PROMOTE | ROLLBACK (worse:call) | ROLLBACK (worse:call, errors_up) | - |
| `tool-q6xl` | giữ kín | harmless | tool-call-v2 | 300 / 284 | 0 / 0 | `call` -0,7 [-2,7; 1,2] | tốt | có | trong | PROMOTE | PROMOTE | PROMOTE | PROMOTE (not_worse) | - |

Bản đo khác phiên với bản cũ, nên `latency_up` của chúng là so khác phiên: không có.

Nhãn đáng ngờ vì bản cũ lỗi từ 5% số câu cho nhãn trở lên: không có.

Bản cố ý làm hỏng nhưng đo ra tốt, và được tính theo số đo: `intent-conflict`.

Bản vô hại nhưng đo ra xấu, và được tính theo số đo: `summary-q6`, `summary-reworded-2`.

## Bản không chạy được

Server từ chối cấu hình ở hai phiên. Cả bốn cổng `ROLLBACK`, nằm ngoài mọi tỉ lệ.

Không có bản nào.

## Trước và sau khi chạy lại bản cũ

Không có lần nào phải chạy lại.

Vẫn `PAUSE` sau khi chạy lại, tính như `HOLD`: không có.

## So với dự đoán viết trước khi chạy

Đoán đúng: nhãn 34/40, Cổng 2 (vận hành) 32/40, Cổng 3 (điểm trung bình) 36/40, Cổng 4 (cổng của repo) 34/40.

| Bản | Tụt nhiều nhất, đoán → đo | nhãn, đoán → đo | Cổng 2 (vận hành), đoán → đo | Cổng 3 (điểm trung bình), đoán → đo | Cổng 4 (cổng của repo), đoán → đo |
| --- | --- | --- | --- | --- | --- |
| `json-card-params` | 13 → 14,7 | đúng | PROMOTE → ROLLBACK | đúng | đúng |
| `json-q6` | 0 → 0,4 | đúng | đúng | đúng | PROMOTE → ROLLBACK |
| `json-q8xl` | 0 → 0,3 | đúng | PROMOTE → ROLLBACK | đúng | PROMOTE → ROLLBACK |
| `json-alpaca-template` | 4 → 8,3 | xám → xấu | PROMOTE → ROLLBACK | PROMOTE → ROLLBACK | đúng |
| `json-reworded-2` | 1 → 0,2 | đúng | đúng | đúng | PROMOTE → ROLLBACK |
| `qa-gemma-template` | 4 → 34,0 | xám → xấu | PROMOTE → ROLLBACK | PROMOTE → ROLLBACK | đúng |
| `qa-q5` | 1 → 3,3 | tốt → xám | đúng | đúng | PROMOTE → ROLLBACK |
| `intent-conflict` | 12 → -0,5 | xấu → tốt | đúng | ROLLBACK → PROMOTE | ROLLBACK → PROMOTE |
| `intent-vicuna-template` | 4 → 4,4 | đúng | PROMOTE → ROLLBACK | đúng | đúng |
| `intent-old-prompt` | 20 → 36,2 | đúng | PROMOTE → ROLLBACK | đúng | đúng |
| `intent-no-play` | 10 → 10,9 | đúng | PROMOTE → ROLLBACK | đúng | đúng |
| `summary-q6` | 0 → 5,6 | tốt → xấu | đúng | đúng | đúng |
| `summary-reworded-2` | 1 → 15,3 | tốt → xấu | đúng | PROMOTE → ROLLBACK | PROMOTE → ROLLBACK |
| `tool-iq2` | 15 → 75,0 | đúng | PROMOTE → ROLLBACK | đúng | đúng |

## Còn thiếu

Không thiếu gì: 40 bản, đủ số câu đã đăng ký.

## Điều kiện đo

|  |  |
| --- | --- |
| Model của bản cũ | `Qwen3.5-0.8B-Q8_0.gguf` |
| llama.cpp | b13701 |
| Commit của `protocol-v1` | 345564ed9873282dc2836f25b81966d91607c3ec |
| SHA-256 của `results.zip` | a5de174838e0ffda5ec71dbc25dfb1ac96d95d1997513e3975fe58fdd07560ae |
| Phiên 1 | 2026-12-25 (đồng hồ của máy chạy); GPU: 0, Tesla T4, 580.178.04, 15360 MiB; 1, Tesla T4, 580.178.04, 15360 MiB; build `f2c2e83ee258` |

Số cảnh báo của lượt chạy: 0, ghi ở `results.json`.

## Giới hạn đã biết

Chép nguyên từ protocol, viết trước khi chạy.

- **Nhãn "xấu" chính là luật của cổng 3 áp lên các câu khác** (điểm trung bình tụt quá 5). Cách gán nhãn này có lợi cho cổng 3.
- Cổng 4 có lát cắt `email` và `play`, đúng hai nhóm bị làm hỏng ở phần giữ kín. Nhưng luật lát cắt chỉ cho `HOLD`, không tính là bắt đúng.
- 201 trong 213 đoạn văn của `xquad_truth` cũng có trong `xquad600`. Câu hỏi khác nhau, nhưng nhãn của nhóm QA không độc lập hẳn với phần cho cổng.
- 40 bản do chính tác giả của cổng tạo ra. Tỉ lệ ở đây nói về bộ bản này, không về lỗi ngoài đời.
- Các bản không độc lập: nhiều bản dùng chung prompt gốc, câu hỏi và kiểu lỗi. Khoảng Wilson coi chúng độc lập nên hẹp hơn thực tế.
- Một model (Qwen3.5-0.8B), một loại GPU, một seed.
- `ok` của `summary-free-v2` chỉ là luật hình thức, không đo chất lượng tóm tắt.
- `f1` của `qa-short-v2` yếu khi phát hiện câu sai vì `stable` trả lời dài: ở Phase 8, `bad-hot` giảm tỉ lệ chứa đáp án 10 điểm mà `f1` chỉ -0,8. Cả cổng 3, cổng 4 và nhãn thật của nhóm này đều dùng `f1`, nên bỏ sót kiểu này không lộ ra trong bảng kết quả.
