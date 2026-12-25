# CLAUDE.md: llm-release-guard

Trạm kiểm định cho bản phát hành LLM. Bản mới (prompt, bản nén, template, tham số, LoRA) phải chứng minh không tệ hơn bản cũ; tệ hơn thì tự bị gỡ. Dự án cá nhân cho CV.

**Trạng thái:** v0.1.0 đã phát hành; Phase 6, 7, 8 (canary, giám sát, diễn tập, làm sâu) xong. Việc kế tiếp: Phase 9-10 (tới v1.0.0). Cập nhật dòng này khi xong mỗi phase.

## Đọc gì

- **Plan:** mục lục `docs/superpowers/plans/2026-12-25-llm-release-guard.md`. Mỗi session chỉ đọc `phases/00-shared.md` và file phase đang làm. Xong bước nào đánh `- [x]` bước đó.
- **Spec:** `docs/superpowers/specs/2026-12-25-llm-release-guard-design.md`. **Nguồn, số liệu:** `docs/research/2026-12-25-research.md`. **Quyết định sau này:** `docs/adr/`.
- Spec và plan mâu thuẫn thì theo spec. Code và plan mâu thuẫn thì hỏi người dùng.

## Luật cứng

1. **0 USD.** Không API trả phí, dịch vụ cần thẻ, runner lớn hay bản dùng thử. Có khả năng phát sinh phí thì dừng và hỏi.
2. **Không** Kubernetes, Terraform, MLflow.
3. **Không** dùng LLM để chấm LLM. **Không** chạy code do model sinh ra.
4. `src/lrg/core/` chỉ dùng thư viện chuẩn Python, vì chính code đó chạy trong trình duyệt. Không viết lại cổng bằng TypeScript.
5. Phần dữ liệu `truth` chỉ để xác định bản xấu/tốt. Không xem, không chỉnh prompt hay ngưỡng theo nó.
6. Không sửa ngưỡng sau khi thấy kết quả. Muốn đổi thì viết ADR và chạy lại từ đầu.
7. **Số liệu phải thật.** Ghi rõ model, phần cứng, ngày, số câu. Kết quả từ server giả chỉ dùng trong test. Traffic mô phỏng phải ghi "mô phỏng". Không viết "đầu tiên" hay "duy nhất".
8. Thiếu bằng chứng, evaluator lỗi hoặc trạng thái lạ thì `HOLD`, không bao giờ `PROMOTE`.
9. **Tự làm tối đa, người dùng làm tối thiểu.** Commit, push, PR, merge vào `main`, tạo repo, gắn tag, chạy Kaggle: Claude tự làm, theo điều kiện ở `phases/00-shared.md`, mục "Tự làm và khi nào hỏi". Không commit model, dữ liệu gốc, `runs/`, `.env`.

## Quy ước

- Identifier trong code bằng tiếng Anh; plan, ADR bằng tiếng Việt; README tiếng Anh kèm `README.vi.md`; web song ngữ, hai file ngôn ngữ đủ khoá như nhau.
- Kiểu dữ liệu chuẩn ở `src/lrg/core/types.py`. Không định nghĩa lại ở chỗ khác.
- Cấu hình bằng TOML. Prompt có version (`v1.md`, `v2.md`): tạo bản mới, không sửa đè.
- Dạng output mới = evaluator hoặc contract mới. Nếu phải sửa `gate.py` để thêm dạng output thì thiết kế đang sai.
- Output của model và file người dùng là **không tin cậy**: hiện dạng chữ thuần, không nối vào lệnh shell, SQL hay HTML.
- Action ghim theo SHA. Dùng `pull_request`, không dùng `pull_request_target`.
- Code tối giản: không thêm option "để sau". Shortcut ghi `# shortcut: <giới hạn>, <khi nào nâng cấp>`.
- Unit test không gọi mạng hay model thật.

## Chạy ở đâu

- **Kaggle T4 x2:** mọi lượt chạy model để lấy số liệu, kể cả Phase 0 và canary. Quy tắc ở `phases/00-shared.md`, mục Kaggle. Claude chạy và tải kết quả bằng `scripts/kaggle_run.py`.
- **Máy cá nhân (Windows 11):** viết code, test với server giả, làm web. Không tải model, không chạy Docker.
- **GitHub Actions:** kiểm Docker Compose, cổng model trên PR, Pages. Docker chỉ là gói để người khác tải về.
- Kaggle cắt phiên ở 12 giờ. Mọi notebook dùng `kaggle/src/session.py`: tự dừng và lưu ở **11:30**, phiên sau chạy tiếp và bỏ qua file đã xong. Không viết vòng lặp gọi model nào nằm ngoài cơ chế này.
- Hạn mức GPU có hạn: thử notebook bằng server giả trên máy trước khi đẩy lên Kaggle.
- `llama-server` luôn có `--fit off -ngl 99 --parallel 1 --cache-ram 256` và `-c` tường minh.
- Đặt `temperature=0`, `presence_penalty=0`: giá trị khuyến nghị của Qwen3.5 làm kết quả dao động.
- Qwen3.5 từng lỗi khi ép JSON schema. Đường gọi dùng được ghi ở `docs/adr/0001-kha-thi.md`.
- Khi in tiếng Việt từ Python trên Windows, đặt `PYTHONUTF8=1`.

## Lệnh (có từ Phase 1 trở đi)

```bash
uv sync --all-extras
uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest -q
uv run lrg gate --contract contracts/massive-json.toml --stable a.jsonl --candidate b.jsonl --json verdict.json
pnpm -C web dev        # web demo
uv run python kaggle/build_notebooks.py   # sinh lại notebook từ kaggle/src
```

## Skill theo việc

- Code: `superpowers:test-driven-development`. Lỗi: `superpowers:systematic-debugging`. Trước khi báo xong: `superpowers:verification-before-completion`.
- UI: người dùng chạy `/design` (Task 5.1), dự phòng `hallmark`. Biểu đồ: `dataviz`. Sơ đồ: `diagram-design`.
- Quyết định khó, đổi plan, kiểm số liệu trước khi công bố: subagent `opus`.
