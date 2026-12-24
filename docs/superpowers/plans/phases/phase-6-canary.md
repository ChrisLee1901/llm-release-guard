# Phase 6: Canary và tự rollback

**Mục tiêu:** Bản mới nhận 10% → 50% → 100% traffic và tự bị gỡ khi có bằng chứng tệ hơn.
**Phụ thuộc:** v0.1. **Song song:** cả phase ∥ Phase 8; trong phase 6.1 → 6.2 → 6.3 → (6.4 ∥ 6.5).
**Xong khi:** trên Kaggle, một bản tốt được duyệt và một bản lỗi bị gỡ với model thật; trên GitHub Actions, Compose cho cùng kết quả với model giả.

## Cách chạy phase này bằng Sonnet

**Trước khi chạy:** v0.1 đã phát hành. Chạy song song với Phase 8 được, mỗi phase một worktree.

1. Mở terminal ở `D:\fpt\intern\llm-release-guard`, chạy `claude`, gõ `/model sonnet`.
2. Dán prompt:

```
Dùng skill superpowers:subagent-driven-development để thực thi
docs/superpowers/plans/phases/phase-6-canary.md.
Chỉ đọc: CLAUDE.md, docs/superpowers/plans/phases/00-shared.md và file phase này.
Chỉ mở spec/research khi một task ghi rõ cần, hoặc khi plan chưa rõ.
Làm trên nhánh `phase-6` tách từ main (hoặc nhánh `task-<id>` nếu chạy song song bằng worktree).
Tự làm hết, kể cả push, merge vào main, tạo repo, gắn tag và chạy Kaggle, theo mục
"Tự làm và khi nào hỏi" trong 00-shared.md. Chỉ hỏi tôi ở step có nhãn 👤.
Task 6.1: giao thêm một subagent opus kiểm lại công thức và số liệu trước khi đánh dấu xong.
Đánh dấu [x] từng step khi xong. Commit theo từng task.
Xong phase thì tự merge vào main.
```

3. Phase chưa xong mà mở session mới: dán lại đúng prompt trên, thêm dòng "Làm tiếp từ step chưa đánh dấu".
4. Xong phase: gõ `/clear`. Chạy `/graphify . --update` nếu repo đã có `graphify-out/`. Sang phase kế theo bản đồ trong mục lục plan.

---

### Task 6.1: Trạng thái và quy tắc 3 mốc 🤖

**Files:** Create `src/lrg/serve/store.py`, `src/lrg/core/canary.py`; Test `tests/serve/test_store.py`, `tests/core/test_canary.py`
**Produces:** `decide_look(contract, pairs: Sequence[ScoredPair], look: Literal[1,2,3], *, stable_id, candidate_id) -> Verdict | None` (`None` = sang mốc sau); `unpaired_worse(bad_c, n_c, bad_s, n_s, alpha) -> bool`; `Store` với `start`, `active`, `advance`, `finish`, `append_event`, `events`.

- [ ] Mốc 1, 2: chỉ kiểm "tệ hơn" ở mức `alpha/3/(m+1)` trên **toàn bộ** câu thăm dò đã có. Mốc 3: kiểm "tệ hơn" như trên, rồi áp luật 4-7 của `decide_scores` trên 900 câu.
- [ ] Mô phỏng 800 lần, 10% câu đổi kết quả, một chỉ số chính, không lát cắt, chỉ số lỗi không đổi: không đổi → `ROLLBACK` ≤ 7%, `PROMOTE` ≥ 90%; tụt 10 điểm → `ROLLBACK` ≥ 99%.
- [ ] SQLite WAL, bảng `rollout` (một dòng `active` duy nhất nhờ unique index một phần), `pointer` (`stable_id`, `canary_id`, `weight`), `event` (chỉ thêm, trigger chặn UPDATE và DELETE).
- [ ] Test: đổi con trỏ và ghi sự kiện trong cùng transaction, lỗi giữa chừng thì không thứ nào được ghi; bắt đầu lần phát hành thứ hai khi đang có một → lỗi rõ ràng.

### Task 6.2: Gateway 🤖

**Files:** Create `src/lrg/serve/gateway.py`; Test `tests/serve/test_gateway.py`

- [ ] `POST /v1/chat/completions` tương thích OpenAI, không streaming (`stream=true` → 400 giải thích). `GET /healthz`, `GET /metrics`.
- [ ] Chia theo hash của header `X-User-Id`, thiếu thì theo request id. Test 10.000 user ở 10%: tỉ lệ canary 9-11%; tăng 10% → 50% thì user đang ở canary vẫn ở canary.
- [ ] Prompt và tham số lấy từ release, không lấy từ client. Header `X-LRG-Release` trong response cho biết bản đã trả lời.
- [ ] Canary lỗi kết nối hoặc timeout → thử lại một lần ở bản cũ, người dùng nhận câu trả lời, lỗi vẫn tính cho canary. Bản cũ lỗi → 503, không bịa.
- [ ] Traffic thật: chỉ lưu bản, trạng thái, độ trễ, token, mã vi phạm. Không lưu nội dung. Câu thăm dò thì lưu đủ.
- [ ] Giới hạn body 64 KB; đọc con trỏ mỗi request để rollback có hiệu lực ngay ở request kế tiếp.

### Task 6.3: Controller 🤖

**Files:** Create `src/lrg/serve/controller.py`; Modify `src/lrg/cli.py`; Test `tests/serve/test_controller.py`

- [ ] Mỗi mốc: đặt weight 10, 50, 100; gửi `probe{look}` (300 câu) tới cả hai bản, xen kẽ; gọi `decide_look`. Ở mốc 100, bản cũ vẫn bật để so và để quay về.
- [ ] Cuối mỗi mốc, nếu mỗi bên có từ 50 request thật: `unpaired_worse` trên tỉ lệ lỗi và vi phạm, alpha 0,01/3 → `ROLLBACK` `errors_up`. Dùng số cộng dồn từ đầu canary; ở mốc 100 bản cũ không còn nhận traffic thật nên lấy số của mốc 10 và 50. Chưa đủ 50 thì bỏ qua và ghi chú.
- [ ] Ngắt mạch: 5 lỗi canary liên tiếp mà bản cũ khoẻ → `ROLLBACK` `canary_down` ngay. Bản cũ cũng lỗi → `PAUSE`, đưa weight về 0, thử lại sau 60 s, quá 5 lần thì giữ `PAUSE` và chờ người.
- [ ] `HOLD` ở mốc cuối → weight về 0, bản cũ phục vụ, ghi lý do.
- [ ] `ROLLBACK` xong thì gửi 5 câu kiểm tra, xác nhận đều do bản cũ trả lời, ghi thời gian từ lúc quyết định đến lúc xác nhận.
- [ ] Test: tắt controller giữa mốc 2 rồi bật lại → tiếp tục mốc 2, không hỏi lại câu đã có, không nhảy lên 100; `lrg canary abort` → weight 0 và `manual_abort`; evaluator ném lỗi → `HOLD`, không `PROMOTE`.

### Task 6.4: Canary thật trên Kaggle 🤖

**Files:** Create `src/lrg/serve/local.py`, `kaggle/src/canary.py`, `kaggle/canary.ipynb`; Test `tests/serve/test_local.py`

- [ ] `local.py` khởi động gateway, controller và hai `llama-server` dưới dạng tiến trình thường, không cần Docker. Dừng thì tắt sạch mọi tiến trình con.
- [ ] Bản cũ ở GPU 0, bản mới ở GPU 1, nên so được độ trễ. Mỗi lần canary xuất `store.sqlite` và nhật ký sự kiện.
- [ ] Test trên máy với server giả: một bản tốt → `PROMOTE`, một bản lỗi → `ROLLBACK`, không còn tiến trình nào sót lại.
- [ ] Traffic mô phỏng khi canary trên Kaggle là vòng kín: một người dùng ảo, nhận câu trả lời xong mới gửi câu kế, mỗi request một `X-User-Id` mới. Server chỉ xử lý một câu mỗi lúc, nên tốc độ cố định sẽ làm nghẽn bản viết dài và biến lỗi quá tải thành lỗi của bản mới.
- [ ] Dùng `Session`: `can_start` nhận thời gian ước tính của cả lần canary, không kịp thì để phiên sau. Theo Phase 0, 900 câu thăm dò mất khoảng 3-4 phút (0,185-0,264 giây mỗi câu), tới khoảng 21 phút nếu câu nào cũng viết đủ 256 token; có traffic thì tính gấp đôi. Canary đang dở lúc dừng thì ghi là chưa xong và phiên sau chạy lại từ đầu, để độ trễ và thời gian rollback không bị trộn giữa hai phiên.
- [ ] Chạy notebook bằng `scripts/kaggle_run.py` với bản chạy lại y hệt và bản lỗi "nửa nhãn". Ghi thời gian rollback đo được.

### Task 6.5: Docker Compose để tải về 🤖

**Files:** Create `compose.yml`, `Dockerfile`, `.dockerignore`, `scripts/{demo.py,traffic.py}`, `.env.example`; Modify `.github/workflows/ci.yml`

- [ ] Dịch vụ: `gateway`, `controller`, `llama-stable`, `llama-canary` (ảnh `ghcr.io/ggml-org/llama.cpp:server` bản CPU, ghim digest). Chỉ publish cổng gateway, vào `127.0.0.1`.
- [ ] Container chạy user thường, có healthcheck, giới hạn RAM, volume riêng cho SQLite.
- [ ] Người có GPU đặt `STABLE_URL` và `CANARY_URL` trỏ tới `llama-server` của họ. Ghi trong README là chưa kiểm thử trên máy có GPU.
- [ ] `traffic.py --rate` sinh traffic mô phỏng bằng thư viện chuẩn, mặc định 0,1 request/s với model thật (server chỉ xử lý một câu mỗi lúc) và 2 request/s với profile `fake`; mọi nơi hiển thị đều ghi "mô phỏng".
- [ ] CI: profile `fake` thay hai llama bằng server giả; chạy bản tốt → `PROMOTE`, bản lỗi → `ROLLBACK`, dưới 5 phút.
- [ ] Job `compose-real` chạy tay (`workflow_dispatch`) trên runner chuẩn: hai model 0.8B Q4 bằng CPU, 5 câu mỗi bản, chỉ để chứng minh Compose nạp được model thật. Không lấy số liệu từ đây.
- [ ] README có đúng 3 lệnh để tải và chạy, kèm dung lượng tải và RAM cần có.
