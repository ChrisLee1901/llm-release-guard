# llm-release-guard

Đổi prompt, bản nén hay chat template có thể làm tính năng LLM tệ đi trong khi mọi request vẫn trả `200 OK` và JSON
đúng cú pháp. `llm-release-guard` so bản mới với bản đang dùng trên cùng bộ câu và chặn khi bản mới tệ hơn. Chi phí 0
đồng, không dùng LLM để chấm LLM.

**[Demo](https://chrislee1901.github.io/llm-release-guard/)** (phát lại 8 bản phát hành, hoặc thả hai file kết quả của
bạn, chạy ngay trong trình duyệt) · [Bản đầy đủ tiếng Anh](README.md)

## Kết quả

**Trên phần giữ kín, cách kiểm đơn giản bằng điểm trung bình tốt hơn cổng của repo này.** Cả hai bắt được 8/8 bản gây
hại. Cách đơn giản (gỡ nếu một điểm chính tụt quá 5) không chặn nhầm bản tốt nào trong 6; cổng của repo chặn nhầm 1/6.

| Cổng (bản giữ kín) | Bắt được bản xấu | Chặn nhầm bản tốt |
|---|---|---|
| Chỉ kiểm server còn trả lời | 0/8 | 0/6 |
| Lỗi, độ trễ, số token | 4/8 | 0/6 |
| Điểm trung bình tụt quá 5 điểm | 8/8 | 0/6 |
| Cổng so theo cặp của repo | 8/8 | 1/6 |

Chênh nhau đúng một bản, nên đây là số đếm, không phải kết luận thống kê (khoảng Wilson 95% của tỉ lệ chặn nhầm:
0-39% và 3-56%). "Gây hại" nghĩa là tụt quá 5 điểm trên phần câu riêng, định nghĩa này có lợi cho cách đơn giản. Hai bản
giữ kín khác, tụt 3,3 và 4,4 điểm, không vào số đếm nào: cổng của repo gỡ cả hai, cách đơn giản cho qua cả hai.

Điều kiện: 16 bản giữ kín trong 40 bản, đều do tác giả tạo; `Qwen3.5-0.8B` (bản cũ `Q8_0`), llama.cpp `b13701`,
2x Tesla T4 trên Kaggle, 2026-12-25 (UTC). Luật được khoá ở tag công khai [`protocol-v1`](experiments/gate/protocol.md)
trước khi chạy. Trong 15 lần canary gỡ bản mới (không có traffic thật), gateway được xác nhận đã về bản cũ sau trung vị
1,06 giây (lớn nhất 1,13 giây). [Toàn bộ số](docs/results.md), [những điều cần biết khi đọc](docs/results-notes.md).

![Một lượt canary đã ghi, traffic mô phỏng: bản mới nhận 10%, cổng trả ROLLBACK lúc 2:46 và gateway quay về bản cũ](docs/images/rollback.gif)

Phát lại từng bước một lượt đã ghi (không chạy trực tiếp), traffic mô phỏng, một ca lỗi dễ thấy. Đây là lượt khác với 15 lần gỡ ở trên; ở lượt này xác nhận mất 1,74 giây.

## Chạy thử

Cần [git](https://git-scm.com/) và [uv](https://docs.astral.sh/uv/), không cần GPU hay model.

```bash
git clone https://github.com/ChrisLee1901/llm-release-guard
cd llm-release-guard
uv run lrg gate --contract examples/contract.toml --stable examples/stable.jsonl --candidate examples/bad.jsonl
```

Kết quả `ROLLBACK`, mã thoát 1. Đổi `bad.jsonl` thành `good.jsonl` thì ra `PROMOTE`, mã thoát 0. File ví dụ là số
liệu tự đặt, không phải output của model.

Dùng cho dữ liệu của bạn: [`docs/contracts.md`](docs/contracts.md) (tiếng Anh).

## Cài bản 1.0.0

```bash
uv tool install https://github.com/ChrisLee1901/llm-release-guard/releases/download/v1.0.0/llm_release_guard-1.0.0-py3-none-any.whl
```

`SHA256SUMS` cạnh file wheel ở [trang release](https://github.com/ChrisLee1901/llm-release-guard/releases/tag/v1.0.0)
để kiểm file tải về. Cùng code đó cũng có dạng ảnh, gắn thư mục của bạn vào:

```bash
docker run --rm -v "$PWD:/work" -w /work ghcr.io/chrislee1901/llm-release-guard:1.0.0 \
  lrg gate --contract my.toml --stable old.jsonl --candidate new.jsonl
```

## Chạy cả bộ bằng Docker Compose

Gateway, bộ điều khiển canary, hai model server và traffic mô phỏng trên máy bạn. Bộ này tự build ảnh từ bản clone, không dùng ảnh đã phát hành.

Cần git và Docker có Compose 2.20 trở lên. Hai model server chạy bằng CPU.

```bash
git clone https://github.com/ChrisLee1901/llm-release-guard
cd llm-release-guard
docker compose --profile real up --build
```

- **Tải về:** khoảng 1,2 GB: model (`Qwen3.5-0.8B-Q8_0.gguf`, 812 MB, kiểm SHA-256), ảnh llama.cpp server (316 MB nén,
  amd64), ảnh Python (43 MB), ảnh công cụ build (25 MB) và vài gói Python.
- **RAM:** các container đang chạy bị giới hạn tổng cộng khoảng 5,6 GiB (mỗi model server 2 GiB, còn lại cho gateway,
  controller và traffic). Mức dùng với model thật chưa đo.
- **Diễn biến:** gateway trả lời ở `http://127.0.0.1:8080/v1/chat/completions`, traffic **mô phỏng** (0,1 request/s)
  gửi vào đó, controller đưa canary qua 10%, 50%, 100%. Canary mặc định là bản lỗi mất nửa số nhãn, nên mong đợi là
  `ROLLBACK`. Muốn thử bản khác thì đặt `CANARY_RELEASE` (xem [`.env.example`](.env.example)). Một lượt hỏi tới 900 câu
  mỗi bản, chạy trên CPU sẽ lâu; chưa đo mất bao lâu.
- **Hai model server dùng chung CPU**, nên độ trễ dao động và bản tốt vẫn có thể bị gỡ vì chậm.
- **Không kết quả model nào trong README được đo dưới Docker.** CI chỉ kiểm bộ này với server giả. Ảnh Docker là llama.cpp `b13681`, còn số đo dùng `b13701` (không có ảnh server).

Khi đang chạy, mở terminal khác:

```bash
docker compose exec gateway lrg canary status --db /state/lrg.db
docker compose exec gateway lrg canary abort --db /state/lrg.db --gateway-url http://127.0.0.1:8080
```

Bấm Ctrl+C hoặc kill controller thì **trọng số canary giữ nguyên**: lần `up` sau đưa về 0 rồi chạy tiếp, hoặc dùng
`abort`. Lượt đã xong không chạy lại. Muốn chạy từ đầu, hoặc sau khi đổi release, chạy
`docker compose --profile real down` rồi `docker volume rm llm-release-guard_state`.

**Dashboard:** đặt `GRAFANA_PASSWORD=...` trong `.env`, thêm `--profile obs` vào lệnh `up`, rồi mở
`http://127.0.0.1:3000` (user `admin`). RAM của cả bộ trong CI với model server giả: 869 MiB (PR #14, 2026-12-25),
không phải RAM của một lượt chạy thật. [Ảnh dashboard](docs/images/dashboard-fake-model.png): model giả, traffic mô
phỏng.

**Có GPU riêng** (chưa kiểm thử trên máy có GPU): chạy hai `llama-server` mà container gọi tới được, đặt `STABLE_URL` và
`CANARY_URL` trong `.env`, rồi `docker compose --profile gpu up --build`. Mỗi server phải chạy đúng model, context và
chat template của release tương ứng.

![Kiến trúc: bước kiểm offline và bộ điều khiển canary dùng chung code cổng](docs/images/architecture.svg)

## Bốn kết luận

- `PROMOTE`: đủ bằng chứng bản mới không tệ hơn quá `margin`.
- `ROLLBACK`: tệ hơn rõ rệt, hoặc chậm hơn, tốn token hơn giới hạn.
- `HOLD`: chưa đủ bằng chứng.
- `PAUSE`: từ 5% request của bản đang dùng bị lỗi (có trường `error`, ví dụ timeout), không so được.

## Trong CI

Pull request đụng tới prompt, release, contract, dữ liệu hoặc code cổng sẽ chạy một bản,
[`releases/ci/stable.toml`](releases/ci/stable.toml), từ nhánh gốc và từ PR trên cùng CPU của GitHub runner
(`Qwen3.5-0.8B-Q4_K_M`, 100 câu, khoảng 6-10 phút) rồi so với nhau. Thay đổi ở bản khác không được chạy trong CI. Hai PR
đã đóng, chạy ngày 2026-12-25 (UTC):

- [#5, viết lại prompt](https://github.com/ChrisLee1901/llm-release-guard/pull/5): model check đậu.
- [#6, mất nửa số nhãn](https://github.com/ChrisLee1901/llm-release-guard/pull/6): unit test vẫn xanh, model check trượt
  với `ROLLBACK`, `intent` từ 0,750 còn 0,140.

## Giới hạn chính

- Bản tụt ít hơn `margin` vẫn có thể bị gỡ. Contract 100 câu chỉ bắt được lỗi lớn (khoảng 15 điểm trở lên).
- `qa-short` có F1 nền chỉ 0,37. `ok` của tóm tắt chỉ là luật hình thức, không đo chất lượng.
- Tỉ lệ chặn nhầm mới đo trên ít bản (mục Kết quả): 1/6 bản tốt giữ kín, không có bản nào trả lời ngắn hay văn bản tự do. Một model nhỏ (`Qwen3.5-0.8B`), một loại phần cứng (Kaggle T4).
- Canary mới chạy với traffic mô phỏng, chưa có người dùng thật ([lượt đo](docs/adr/0004-canary.md)).

Số liệu và lý do: [`docs/adr/0003-contracts.md`](docs/adr/0003-contracts.md). Giấy phép dữ liệu:
[`data/ATTRIBUTION.md`](data/ATTRIBUTION.md). Mã nguồn: MIT.
