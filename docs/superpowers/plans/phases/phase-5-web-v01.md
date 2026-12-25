# Phase 5: Web demo và ra mắt v0.1

**Mục tiêu:** Người lạ mở link là hiểu trạm kiểm định và thử được với file của họ, không cần cài gì.
**Phụ thuộc:** 5.1 cần Phase 2; 5.2 cần 3.4; 5.3 cần Phase 2 và 3.3. **Song song:** 5.1 ∥ Phase 3; 5.2 ∥ 5.3; Phase 5 ∥ Phase 4.
**Xong khi:** trang Pages chạy, kiểm tra tiếp cận qua, tag `v0.1.0` đã phát hành.

## Cách chạy phase này bằng Sonnet

**Trước khi chạy:** Phase 2 và 3 đã merge vào `main`. Không cần chọn thiết kế: người dùng đã uỷ quyền Task 5.1 cho subagent `opus` (2026-12-25).

1. Mở terminal ở `D:\fpt\intern\llm-release-guard`, chạy `claude`, gõ `/model sonnet`.
2. Dán prompt:

```
Dùng skill superpowers:subagent-driven-development để thực thi
docs/superpowers/plans/phases/phase-5-web-v01.md.
Chỉ đọc: CLAUDE.md, docs/superpowers/plans/phases/00-shared.md và file phase này.
Chỉ mở spec/research khi một task ghi rõ cần, hoặc khi plan chưa rõ.
Làm trên nhánh `phase-5` tách từ main (hoặc nhánh `task-<id>` nếu chạy song song bằng worktree).
Tự làm hết, kể cả push, merge vào main, tạo repo, gắn tag và chạy Kaggle, theo mục
"Tự làm và khi nào hỏi" trong 00-shared.md. Chỉ hỏi tôi ở step có nhãn 👤.
Task 5.1: giao một subagent opus dùng skill hallmark tự chọn hướng thiết kế, không hỏi tôi.
Đánh dấu [x] từng step khi xong. Commit theo từng task.
Xong phase thì tự merge vào main.
```

3. Phase chưa xong mà mở session mới: dán lại đúng prompt trên, thêm dòng "Làm tiếp từ step chưa đánh dấu".
4. Xong phase: gõ `/clear`. Chạy `/graphify . --update` nếu repo đã có `graphify-out/`. Sang phase kế theo bản đồ trong mục lục plan.

---

### Task 5.1: Thiết kế 🤖 (người dùng uỷ quyền)

Ngày 2026-12-25 người dùng giao mọi quyết định cho `opus`, nên bước này không còn là 👤. Người dùng vẫn đổi được hướng sau khi xem.

- [x] Subagent `opus` dùng skill `hallmark` với đề bài:

```
Trang demo "llm-release-guard": trạm kiểm định cho bản phát hành LLM.
Người xem: nhà tuyển dụng và kỹ sư AI, có 60 giây. Song ngữ VI/EN, sáng/tối, dùng được trên điện thoại.
Màn 1: một ca thật, bản mới vẫn trả 200 OK nhưng sai, và trạm kiểm định gỡ nó.
Màn 2: phát lại 8 bản phát hành, mỗi ca có thay đổi, kết luận, chỉ số kèm khoảng tin cậy, câu sai cạnh nhau.
Màn 3: tự thử, thả 2 file JSONL, chọn dạng output, nhận kết luận; nói rõ file không rời trình duyệt.
Bốn trạng thái phải phân biệt cả bằng chữ và hình, không chỉ màu: PROMOTE, HOLD, ROLLBACK, PAUSE.
Cảm giác: phòng kiểm định kỹ thuật, rõ và chính xác. Tránh gradient tím, kính mờ, lời quảng cáo AI.
Đưa ra 3 hướng khác hẳn nhau.
```

- [x] Chính subagent đó chọn một hướng, ghi lý do và hai hướng bị loại vào `docs/design-system.md`, nêu rõ là `opus` chọn theo uỷ quyền.
- [x] 🤖 Ghi màu, chữ, khoảng cách, thành phần vào `docs/design-system.md`. Biểu đồ khoảng tin cậy theo skill `dataviz`.

### Task 5.2: Khung web và phần phát lại 🤖

**Files:** Create `web/` (Vite, React, TypeScript strict), `web/src/{Replay,VerdictBadge,IntervalChart}.tsx`, `web/src/i18n/{vi,en}.json`; Test `web/src/**/*.test.tsx`, `web/e2e/replay.spec.ts`

- [x] `base: "/llm-release-guard/"`; điều hướng bằng hash để tải lại trang không 404.
- [x] Test: output `<img src=x onerror=alert(1)>` hiện nguyên văn dạng chữ; không dùng `dangerouslySetInnerHTML`; hai file ngôn ngữ đủ khoá như nhau; dữ liệu lỗi thì hiện thông báo và nút thử lại.
- [x] Mỗi ca ghi rõ "đã ghi ngày ..., trên phần cứng ...", tên file model hai bên (`model`) và số câu; không để người xem tưởng đang chạy trực tiếp.
- [x] `web/public/data/` đã có sẵn từ Task 3.4: tạo khung Vite mà không xoá nó. Bản ghi do `scripts/export_replay.py` sinh, không sửa tay.
- [x] Câu sai: ghi "hiện 20 trên `failures_total`". Ca `PROMOTE` cũng có câu sai, phải giải thích là bản tốt vẫn sai vài câu. `summary-free` có danh sách rỗng nhưng `failures_total` > 0: ghi "không hiện vì giấy phép", không ghi "không có câu sai". `expected` có thể là chuỗi, danh sách hoặc object.
- [x] Biểu đồ vẽ cả mốc 0 và `-margin` (lấy từ contract). Ca sai template ghi rõ 100 câu là `HOLD`, cùng bản đó trên 600 câu là `ROLLBACK`. Ca `qa-short` ghi F1 nền chỉ 0,37.
- [x] Mọi mã trong `verdict.reasons` có câu giải thích ở cả hai ngôn ngữ; test quét tám bản ghi và bảng mã ở `00-shared.md`.
- [x] Hiện nguồn và giấy phép cạnh mỗi ca theo `data/ATTRIBUTION.md` (MASSIVE CC BY 4.0, XQuAD CC BY-SA 4.0, BFCL Apache 2.0).
- [ ] Thêm job `web` vào `ci.yml` (`pnpm install --frozen-lockfile`, kiểm kiểu, unit test, build, Playwright) và cho `ci-ok` phụ thuộc nó; bật CodeQL JavaScript và Dependabot `npm`. *(Đã viết job `web` và `pages.yml`, chưa chạy trên GitHub. Còn: thêm `javascript-typescript` vào `codeql.yml` và `npm` ở `/web` vào `dependabot.yml` sau khi gộp nhánh `phase-4`, nơi hai file đó được tạo.)*

### Task 5.3: Tự thử trong trình duyệt 🤖

**Files:** Create `web/src/try/{TryPage.tsx,gate.worker.ts}`, `web/public/samples/`; Test `web/e2e/try.spec.ts`, `tests/test_browser_api.py`
**Consumes:** `parse_contract`, `read_rows`, `pair`, `decide`, `find_failures`, `verdict_json`, `verdict_markdown`.
**Produces:** `src/lrg/core/browser.py`: `run(contract_toml: str, stable: str, candidate: str) -> str`, trả JSON `{ok: true, verdict, failures, markdown: {vi, en}}` hoặc `{ok: false, error, line}`.

- [x] Pyodide 314.0.8 tự host cùng trang, chạy trong Web Worker, chỉ tải khi mở màn này. Nạp wheel của repo bằng `unpackArchive`.
- [x] Có 5 mẫu contract chọn sẵn và nút "dùng file mẫu". File mẫu là bản sao nhỏ của kết quả thật cho MASSIVE, ghi nguồn, hoặc `examples/` (dữ liệu tự viết, phải ghi rõ là không phải output của model). Không dùng dữ liệu WikiLingua (CC BY-NC-SA). `runs/` không có trên CI, nên file mẫu phải được commit. Giới hạn 10 MB và 20.000 dòng mỗi file, báo trước khi xử lý.
- [x] Test: ba cặp file mẫu cho kết luận trùng khớp `lrg gate`; dòng hỏng thì hiện số dòng; `family="custom"` bị từ chối; khi xử lý không có request mạng nào.
- [x] Kết luận tải về được dạng JSON và Markdown.

### Task 5.4: Kiểm tra chất lượng 🤖

- [x] Playwright trên khổ 390 px và 1440 px: không tràn ngang, dùng được hoàn toàn bằng bàn phím, `prefers-reduced-motion` tắt chuyển động.
- [x] axe không có lỗi mức nghiêm trọng. Lighthouse trang đầu: Performance ≥ 90, Accessibility ≥ 95.
- [x] Chạy skill `design:accessibility-review` và sửa lỗi tìm được.

### Task 5.5: Ra mắt v0.1 🤖

- [ ] README tiếng Anh: vấn đề trong 2 câu, link demo, kết quả thật, chạy thử trong 3 lệnh, cách cắm dữ liệu riêng, sơ đồ, **giới hạn**, repo liên quan. Ba lệnh dùng `examples/`, không cần GPU hay model. Mục giới hạn lấy từ "Đọc kết quả cho đúng" ở ADR 0003: bản tụt nhẹ dưới `margin` vẫn bị gỡ, `qa-short` F1 nền 0,37, contract 100 câu chỉ bắt lỗi lớn, `ok` không đo chất lượng, chưa đo tỉ lệ chặn nhầm. Thêm `README.vi.md` tóm tắt.
- [ ] Thử theo README trong thư mục sạch, từ clone tới kết luận.
- [ ] Chạy `/code-review` và `superpowers:verification-before-completion`.
- [ ] Đổi `version` trong `pyproject.toml` từ `0.1.0.dev0` thành `0.1.0` (kèm `uv.lock`) trước khi gắn tag.
- [ ] Đủ điều kiện ở `00-shared.md` thì gắn tag `v0.1.0`, rồi mở link demo thật kiểm lại. Dòng CV mẫu: *"Built a zero-cost release gate for LLMs that blocks prompt and quantization regressions across 4 output types; runs in GitHub Actions and in the browser."*
