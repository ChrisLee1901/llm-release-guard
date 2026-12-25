# llm-release-guard

Đổi prompt, bản nén hay chat template có thể làm tính năng LLM tệ đi trong khi mọi request vẫn trả `200 OK` và JSON
đúng cú pháp. `llm-release-guard` so bản mới với bản đang dùng trên cùng bộ câu và chặn khi bản mới tệ hơn. Chi phí 0
đồng, không dùng LLM để chấm LLM.

**[Demo](https://chrislee1901.github.io/llm-release-guard/)** (phát lại 8 bản phát hành, hoặc thả hai file kết quả của
bạn, chạy ngay trong trình duyệt) · [Bản đầy đủ tiếng Anh](README.md)

## Chạy thử

Cần [git](https://git-scm.com/) và [uv](https://docs.astral.sh/uv/), không cần GPU hay model.

```bash
git clone https://github.com/ChrisLee1901/llm-release-guard
cd llm-release-guard
uv run lrg gate --contract examples/contract.toml --stable examples/stable.jsonl --candidate examples/bad.jsonl
```

Kết quả `ROLLBACK`, mã thoát 1. Đổi `bad.jsonl` thành `good.jsonl` thì ra `PROMOTE`, mã thoát 0. File ví dụ là số
liệu tự đặt, không phải output của model.

## Bốn kết luận

- `PROMOTE`: đủ bằng chứng bản mới không tệ hơn quá `margin`.
- `ROLLBACK`: tệ hơn rõ rệt, hoặc chậm hơn, tốn token hơn giới hạn.
- `HOLD`: chưa đủ bằng chứng.
- `PAUSE`: từ 5% request của bản đang dùng bị lỗi (có trường `error`, ví dụ timeout), không so được.

## Giới hạn chính

- Bản tụt ít hơn `margin` vẫn có thể bị gỡ. Contract 100 câu chỉ bắt được lỗi lớn (khoảng 15 điểm trở lên).
- `qa-short` có F1 nền chỉ 0,37. `ok` của tóm tắt chỉ là luật hình thức, không đo chất lượng.
- Chưa đo tỉ lệ chặn nhầm trên output thật. Một model nhỏ (`Qwen3.5-0.8B`), một loại phần cứng (Kaggle T4).
- Bản này chỉ là cổng offline, chưa chia traffic thật hay triển khai gì.

Số liệu và lý do: [`docs/adr/0003-contracts.md`](docs/adr/0003-contracts.md). Giấy phép dữ liệu:
[`data/ATTRIBUTION.md`](data/ATTRIBUTION.md). Mã nguồn: MIT.
