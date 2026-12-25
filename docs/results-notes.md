# Đọc kết quả thí nghiệm cần biết thêm

Trang số là [results.md](results.md) (sinh tự động). Trang này viết tay sau khi có kết quả, không đổi luật đếm nào. Số ở đây được một lượt kiểm độc lập tính lại từ dữ liệu gốc ngày 2026-12-25 (UTC).

## Cách đọc số chính

- **Phần chỉnh không mù.** Chín cấu hình ở phần chỉnh đã chạy ở Phase 8, trước khi khoá protocol. Ca chặn nhầm `json-q6`, việc `intent-conflict` không làm tụt điểm và điểm `qa-reworded` tăng đã biết từ trước. Chỉ phần giữ kín dùng làm số chính; số gộp 40 bản và tỉ lệ đoán đúng 34/40 không phải kết quả mù.
- **"Xấu" là luật của cổng 3** (điểm trung bình tụt quá 5 điểm) áp lên các câu khác, nên cách gán nhãn có lợi cho cổng 3.
- Hai bản giữ kín nằm vùng xám (tụt 3,3 và 4,4 điểm) không vào tỉ lệ nào: cổng của repo gỡ cả hai, cổng 3 cho qua cả hai.
- 6 bản tốt giữ kín chỉ gồm MASSIVE và tool call. Chặn nhầm trên câu trả lời ngắn hoặc văn bản tự do chưa được đo ở phần giữ kín.
- Dòng đầu của protocol nói chưa có kết quả Phase 8. Câu đó đúng lúc viết, không còn đúng lúc gắn tag; mục Nhật ký của protocol có ghi.
- Cận 2,0034 của `json-6-examples` hiện thành "2,0" nhưng vẫn lớn hơn ngưỡng 2.

## Các ca dễ hiểu nhầm

| Bản | Điều cần biết |
|---|---|
| `qa-reworded` (chỉnh) | "-28,9" là F1 **tăng**. Phần lớn do câu trả lời ngắn lại (trung vị 16 từ còn 3). Tỉ lệ câu chứa đáp án giảm từ 77,3% còn 59,9% (đo thêm sau, không đăng ký trước, và có lợi cho câu dài). "Tốt" chỉ nghĩa là tốt theo F1. |
| `summary-reworded-2` (giữ kín), `summary-q6` (chỉnh) | Định làm bản vô hại nhưng đo ra xấu: `ok` là kiểm tra hình thức, điểm tụt chủ yếu vì tóm tắt bị cắt ở 256 token (bản cũ 92/1000 câu, hai bản này 255 và 151). Một trong 8 bản xấu giữ kín là loại "xấu ngoài ý muốn" này. |
| `intent-conflict` (chỉnh) | Định làm hỏng nhưng model gần như bỏ qua câu thêm vào (57/1000 câu đổi). Cho qua bản này không phải bỏ sót. |
| `json-q6` (chỉnh), `json-reworded-2` (giữ kín) | Cổng của repo chặn nhầm: tụt 1,35 và 1,33 điểm trên phần cho cổng, khoảng tin cậy nằm hẳn dưới 0, trong khi trên phần cho nhãn chỉ 0,44 và -0,2. Cổng gỡ mọi mức tụt rõ về thống kê dù nhỏ; `margin` không chặn việc này. Lớp canary cho qua cả hai. |
| `json-no-email` (giữ kín) | Ca mong manh của cổng 3: lấy mẫu lại 600 câu, cổng 3 chỉ bắt 77% số lần, cổng của repo 100%. |
