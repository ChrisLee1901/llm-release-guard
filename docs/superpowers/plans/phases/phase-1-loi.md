# Phase 1: Lõi và 4 nhóm output

**Mục tiêu:** Chấm được mọi output thuộc 4 nhóm bằng code tất định, không cần model.
**Phụ thuộc:** Phase 0 GO. **Song song:** 1.1 trước; rồi 1.2 ∥ 1.3 ∥ 1.4 ∥ Task 2.1-2.3; 1.5 cuối.
**Xong khi:** test qua trên Python 3.12 và 3.14, CI xanh.

## Cách chạy phase này bằng Sonnet

**Trước khi chạy:** ADR `docs/adr/0001-kha-thi.md` ghi GO hoặc ADJUST.

1. Mở terminal ở `D:\fpt\intern\llm-release-guard`, chạy `claude`, gõ `/model sonnet`.
2. Dán prompt:

```
Dùng skill superpowers:subagent-driven-development để thực thi
docs/superpowers/plans/phases/phase-1-loi.md.
Chỉ đọc: CLAUDE.md, docs/superpowers/plans/phases/00-shared.md và file phase này.
Chỉ mở spec/research khi một task ghi rõ cần, hoặc khi plan chưa rõ.
Làm trên nhánh `phase-1` tách từ main (hoặc nhánh `task-<id>` nếu chạy song song bằng worktree).
Tự làm hết, kể cả push, merge vào main, tạo repo, gắn tag và chạy Kaggle, theo mục
"Tự làm và khi nào hỏi" trong 00-shared.md. Chỉ hỏi tôi ở step có nhãn 👤.
Đánh dấu [x] từng step khi xong. Commit theo từng task.
Xong phase thì tự merge vào main.
```

3. Phase chưa xong mà mở session mới: dán lại đúng prompt trên, thêm dòng "Làm tiếp từ step chưa đánh dấu".
4. Xong phase: gõ `/clear`. Chạy `/graphify . --update` nếu repo đã có `graphify-out/`. Sang phase kế theo bản đồ trong mục lục plan.

---

### Task 1.1: Khung repo, kiểu dữ liệu, CI cơ bản 🤖

**Files:** Create `pyproject.toml`, `src/lrg/core/types.py`, `src/lrg/cli.py`, `.github/workflows/ci.yml`, `.gitignore`, `.gitattributes`, `LICENSE`; Test `tests/core/test_stdlib_only.py`
**Produces:** mọi kiểu trong `00-shared.md`; lệnh `lrg`.

- [x] `pyproject.toml`: không có dependency bắt buộc; extra `run` (`httpx`, `scikit-learn`), extra `serve` (`fastapi`, `uvicorn`, `httpx`, `prometheus-client`); nhóm dev `ruff`, `pyright`, `pytest`.
- [x] Test `test_core_imports_only_stdlib`: đọc AST mọi file trong `src/lrg/core`, assert module gốc thuộc `sys.stdlib_module_names` hoặc là `lrg`.
- [x] Viết `types.py` đúng như `00-shared.md`.
- [x] `ci.yml`: chạy khi `pull_request` và push `main`; `permissions: contents: read`; ma trận Python 3.12 và 3.14; bước `ruff check`, `ruff format --check`, `pyright`, `pytest`; job gộp `ci-ok`. Mọi action ghim theo SHA kèm comment version.
- [ ] Quét secret trong toàn bộ lịch sử git, rồi `gh repo create llm-release-guard --public` và push. Tên đã có trên tài khoản thì hỏi, không ghi đè.

### Task 1.2: Đọc contract và release 🤖

**Files:** Create `src/lrg/core/config.py`; Test `tests/core/test_config.py`
**Produces:** `parse_contract(text: str) -> Contract` (trình duyệt dùng), `load_contract(path: Path) -> Contract` gọi hàm trên, `load_release(path: Path) -> Release`, `release_id(r: Release, root: Path) -> str`, `class ConfigError(ValueError)`.

- [x] Test, mỗi ca một assert:
  - `family = "abc"` → `ConfigError` chứa `family`.
  - 7 slice → `ConfigError` chứa `tối đa 6`.
  - `margin = 0` hoặc `1.2` → `ConfigError`.
  - khoá lạ `marign` → `ConfigError` nêu đúng tên khoá.
  - đổi thứ tự khoá TOML → `release_id` không đổi; sửa một ký tự trong file prompt → đổi.
  - đường dẫn `../../etc/x` ra ngoài repo → `ConfigError`.
- [x] Viết code cho qua test.

### Task 1.3: Bốn evaluator và hàm tự viết 🤖

**Files:** Create `src/lrg/core/evaluators.py`, `src/lrg/core/text.py`; Test `tests/core/test_evaluators.py`
**Produces:** `evaluate(row: Row, contract: Contract) -> Score`; `text.normalize(s) -> str`, `text.token_f1(a, b) -> float`, `text.chrf(hyp, ref) -> float`.

- [x] Chung: `row.error` khác rỗng → mọi giá trị 0, `hard_fail=True`, lý do `error`.
- [x] **exact**, chỉ số `match`: `"Alarm_Set "` khớp `"alarm_set"`; `"1.234,5"` khớp `1234.5` khi `number_format="vi"`; `tolerance=0.01` thì `3.14` khớp `3.145`; `"Đáp án: B"` khớp `"B"` khi có `pattern="([A-D])\\b"`.
- [x] **structured**, chỉ số `valid`, mỗi trường vô hướng một chỉ số, mỗi trường dạng map một chỉ số `<tên>_f1`:
  - JSON có chữ thừa bên ngoài → `valid=0`, `hard_fail=True`, `reasons=("not_json",)`.
  - thiếu `slots` → `valid=0`, lý do `missing:slots`.
  - `slots` dự đoán đúng 1 trong 2, không thừa → `slots_f1 == 2/3`; cả hai rỗng → `1.0`.
  - khoá JSON lặp → `hard_fail`.
  - gọi công cụ: đúng tên và tham số → `call=1`; đúng tên sai tham số → `call=0`, `call_name=1`; thứ tự tham số không ảnh hưởng. `expected`: mỗi tham số là danh sách giá trị được chấp nhận, có `""` nghĩa là được phép bỏ qua (`{"unit": ["units", ""]}`). Tham số lạ → `call=0`.
- [x] **short_text**, chỉ số `f1`: `expected` là danh sách thì lấy điểm cao nhất; giữ dấu tiếng Việt (`"ma"` khác `"má"`); `"năm 1945"` so `"1945"` → `2/3`.
- [x] **free_text**, chỉ số `ok` (1 nếu không vi phạm), thêm `chrf` khi có đáp án mẫu. Vi phạm: `empty`; `truncated` (`finish_reason="length"`); `repetition` (một 4-gram từ lặp từ 5 lần); `wrong_language` (contract `language="vi"`, văn bản từ 40 ký tự và dưới 2% ký tự có dấu tiếng Việt); `new_number` (số trong output không có trong input, chỉ khi `check_numbers=true`). Mẫu câu từ chối chỉ thêm lý do `warn:refusal`, không đổi điểm.
- [x] **custom**: `options.function = "checks/my.py:score"`, hàm nhận `Row`, trả `dict[str, float]`. Giá trị ngoài [0,1] hoặc NaN → `ConfigError`. Chỉ nạp được qua CLI; trong trình duyệt trả lỗi rõ ràng.
- [x] Ghi `# shortcut:` cho kiểm tra ngôn ngữ và số: là phép xấp xỉ, nâng cấp khi thêm ngôn ngữ khác.

### Task 1.4: Đọc và ghép hai file 🤖

**Files:** Create `src/lrg/core/io.py`; Test `tests/core/test_io.py`
**Produces:** `read_rows(text: str) -> list[Row]`, `pair(stable, candidate) -> list[tuple[Row, Row]]`, `class InputError(ValueError)` có `line: int | None`.

- [ ] Test: dòng 3 hỏng JSON → `InputError` với `line == 3`; `id` trùng → nêu `id` và dòng; dòng trống bỏ qua; BOM và CRLF đọc được; thiếu `output` → nêu dòng; file rỗng → `InputError`.
- [ ] Test ghép: candidate thiếu `id` → tạo `Row` với `error="missing"`; candidate có `id` lạ → `InputError`; `input` cùng `id` mà khác nhau → `InputError`.

### Task 1.5: Chốt phase 🤖

- [ ] Chạy đủ lệnh kiểm tra trong `00-shared.md`; mở PR; `ci-ok` xanh.
- [ ] Giữ `kaggle/build_notebooks.py` và ADR. Xoá `kaggle/src/phase0.py` khi Phase 3 đã có notebook thay thế.
