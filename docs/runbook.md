# Runbook: xử lý khi canary ra kết luận

## Xem chuyện gì đã xảy ra

```bash
lrg canary status --db lrg.db                                   # kết luận, mốc, trọng số, sự kiện cuối
docker compose exec gateway lrg canary status --db /state/lrg.db   # khi chạy bằng Compose
```

Toàn bộ nhật ký sự kiện (bảng `event`, chỉ ghi thêm):

```bash
python -c "import sqlite3; [print(*r) for r in sqlite3.connect('lrg.db').execute('select at, rollout_id, kind, data from event order by id')]"
```

Trong lệnh dưới đây, `OLD.toml` là bản đang phục vụ trước khi phát hành, `NEW.toml` là bản đem canary, `URL_OLD` và
`URL_NEW` là `llama-server` của hai bản. `lrg canary status` và `abort` thoát 3 nếu không có file `--db`.

| Kết luận | `canary start` thoát | Trạng thái sau đó |
|---|---|---|
| `PROMOTE` | 0 | Toàn bộ traffic sang bản mới, lượt đã đóng |
| `ROLLBACK` | 1 | Toàn bộ traffic về bản cũ, lượt đã đóng |
| `HOLD` | 2 | Toàn bộ traffic về bản cũ, lượt đã đóng: thiếu bằng chứng để phát hành |
| `PAUSE` | 2 | Bản mới còn 0% traffic, **lượt vẫn mở**: hạ tầng hỏng, chưa kết luận gì về bản mới |

Thoát 3 là đầu vào sai hoặc chương trình lỗi, không phải kết luận. Controller bị tắt giữa chừng thì chạy lại đúng lệnh
`lrg canary start` cũ: nó đưa trọng số về 0, rồi làm tiếp mốc đang dở.

## `PROMOTE`

1. Đọc `status`: `rollout.status` là `PROMOTE`, `stable_id` đã bằng `canary_id`.
2. Theo dõi dashboard (`--profile obs`): lỗi, độ trễ, `violations` của bản mới sau khi nhận 100% traffic.
3. Sửa cấu hình triển khai để `NEW.toml` là `--stable` từ lần khởi động gateway sau. Giữ `OLD.toml` lại để quay về.

## `ROLLBACK`

1. Đọc mã lý do trên sự kiện `finish` của nhật ký sự kiện (lệnh ở đầu trang). Không tìm ở `status.last_event`: sau một
   `ROLLBACK`, sự kiện cuối là `rollback_check`. Sự kiện này (xem bằng `status`) phải có `"verified": true`, nghĩa là
   5 câu kiểm tra qua gateway đều do bản cũ trả lời. Nếu `false`, kiểm tra gateway và bản cũ trước.
2. Tìm nguyên nhân theo mã:
   - `worse:<metric>`, `errors_up`: so hai bản trên tập offline (lệnh ở mục `HOLD`), rồi xem prompt, schema, template,
     file model đã đổi gì.
   - `canary_down`: server bản mới chết hoặc không trả lời. Xem log `llama-server` của nó.
   - `latency_up`, `tokens_up`: so `max_tokens`, kích thước model, `-ngl`, GPU đang bị tiến trình khác dùng.
   - `manual_abort`: có người đã chạy `lrg canary abort`.
3. Sửa thành một release mới (prompt mới là file version mới, không sửa đè), chạy cổng offline, rồi canary lại. Chạy lại
   đúng cặp cũ cần thêm `--new`.

## `HOLD`

1. Đọc mã lý do trên sự kiện `finish`: `inconclusive:<metric>` (khoảng tin cậy quá rộng), `too_few_samples`, `slice_drop:<nhóm>` (một nhóm
   câu tụt), `no_latency_data` / `no_tokens_data` (server không trả `timings` hoặc số token), `evaluator_error` (xem
   sự kiện `error`).
2. Kiểm trên tập offline, nhiều câu hơn hoặc đúng nhóm bị tụt:

   ```bash
   lrg run --release OLD.toml --split offline --out old.jsonl
   lrg run --release NEW.toml --split offline --out new.jsonl
   lrg gate --contract contracts/massive-json.toml --stable old.jsonl --candidate new.jsonl --json verdict.json
   ```

3. Không hạ ngưỡng để cho qua. Sửa bản mới rồi canary lại; muốn đổi contract thì viết ADR và đo lại từ đầu.

## `PAUSE`

1. Kiểm hai server: `curl URL_OLD/health` và `curl URL_NEW/health`, xem log, GPU, RAM. Lúc này người dùng có thể đang
   nhận HTTP 503 vì bản cũ cũng hỏng.
2. Khởi động lại server hỏng, chờ `/health` trả 200.
3. Controller tự thử lại mỗi 60 giây, sau 5 lần thì thoát và để lượt mở. Chạy lại đúng lệnh cũ để làm tiếp
   (không cần `--new`):

   ```bash
   lrg canary start --db lrg.db --gateway-url http://127.0.0.1:8080 --stable OLD.toml --stable-url URL_OLD \
     --canary NEW.toml --canary-url URL_NEW
   ```

   Bỏ luôn lượt này thì dùng `abort` ở mục dưới.

## Rollback tay

**Lượt còn đang chạy hoặc đang `PAUSE`** (có hiệu lực từ request kế tiếp):

```bash
lrg canary abort --db lrg.db --gateway-url http://127.0.0.1:8080
docker compose exec gateway lrg canary abort --db /state/lrg.db --gateway-url http://127.0.0.1:8080   # Compose
```

Thoát 0 là đã xác nhận bản cũ đang trả lời; thoát 3 là lượt đã đóng nhưng chưa xác nhận được.

**Đã `PROMOTE` rồi mới phát hiện lỗi:** `abort` không còn tác dụng, và chưa có lệnh đổi ngược bản đang phục vụ. Một
canary theo chiều ngược lại vẫn phải qua cổng, nên đừng dùng nó khi cần quay về ngay. Cách làm: dừng gateway và
controller, khởi động gateway với **file database mới** và bản cũ làm `--stable` (giữ file cũ làm bằng chứng):

```bash
lrg gateway --db lrg-rollback.db --stable OLD.toml --stable-url URL_OLD --canary NEW.toml --canary-url URL_NEW
```

Database mới chưa có lượt nào nên mọi request đi vào bản cũ. Không chạy `canary start` cho tới khi đã sửa xong. Với
Compose, chép database ra trước (`docker compose cp gateway:/state .`), rồi `docker compose --profile real down`,
`docker volume rm llm-release-guard_state`, và khởi động lại với `STABLE_RELEASE` là bản cũ.

## Đã diễn tập

`scripts/drill.py` chạy sáu sự cố và tự kiểm kết quả:

```bash
uv run python scripts/drill.py local     # tiến trình thường, server giả
uv run python scripts/drill.py compose   # container, server giả (CI chạy lệnh này)
python scripts/kaggle_run.py drill       # model thật trên Kaggle
```
