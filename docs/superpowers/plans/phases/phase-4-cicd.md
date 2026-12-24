# Phase 4: CI/CD

**Mục tiêu:** PR làm model tệ đi thì bị chặn; `main` xanh thì web tự lên; gắn tag thì tự phát hành.
**Phụ thuộc:** Phase 3. **Song song:** cả phase ∥ Phase 5; 4.1 ∥ 4.2 ∥ 4.3.
**Xong khi:** có một PR xanh và một PR cố ý hỏng bị chặn, cả hai để công khai làm bằng chứng.

Action ghim theo SHA. Bản mới nhất tra ngày 2026-12-25: `actions/checkout` v7.0.1 `3d3c42e5aac5ba805825da76410c181273ba90b1`; `astral-sh/setup-uv` v10.4.2 `36300bab3f61b84e19f32b6bd26b7897f3c7e951`; `actions/setup-node` v7.2.0 `8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce`; `actions/cache` v6.1.0 `55cc8345863c7cc4c66a329aec7e433d2d1c52a9`; `actions/upload-pages-artifact` v5.0.1 `184611a949513b20f61dfa428290541c8711cfdf`; `actions/deploy-pages` v5.0.1 `368f82528645a54fb793d4d04e342629a3f51346`. Tra lại trước khi dùng.

## Cách chạy phase này bằng Sonnet

**Trước khi chạy:** Phase 3 đã merge vào `main`. Chạy song song với Phase 5 được, mỗi phase một worktree.

1. Mở terminal ở `D:\fpt\intern\llm-release-guard`, chạy `claude`, gõ `/model sonnet`.
2. Dán prompt:

```
Dùng skill superpowers:subagent-driven-development để thực thi
docs/superpowers/plans/phases/phase-4-cicd.md.
Chỉ đọc: CLAUDE.md, docs/superpowers/plans/phases/00-shared.md và file phase này.
Chỉ mở spec/research khi một task ghi rõ cần, hoặc khi plan chưa rõ.
Làm trên nhánh `phase-4` tách từ main (hoặc nhánh `task-<id>` nếu chạy song song bằng worktree).
Tự làm hết, kể cả push, merge vào main, tạo repo, gắn tag và chạy Kaggle, theo mục
"Tự làm và khi nào hỏi" trong 00-shared.md. Chỉ hỏi tôi ở step có nhãn 👤.
Đánh dấu [x] từng step khi xong. Commit theo từng task.
Xong phase thì tự merge vào main.
```

3. Phase chưa xong mà mở session mới: dán lại đúng prompt trên, thêm dòng "Làm tiếp từ step chưa đánh dấu".
4. Xong phase: gõ `/clear`. Chạy `/graphify . --update` nếu repo đã có `graphify-out/`. Sang phase kế theo bản đồ trong mục lục plan.

---

### Task 4.1: Cổng model trên PR 🤖

**Files:** Create `.github/workflows/model-gate.yml`, `releases/ci/*.toml`, `contracts/ci-massive.toml` (`min_samples = 100`, `margin = 0.10`, `primary = ["intent"]`, không `slices`, không `latency_p95_ratio`)

- [ ] Workflow chạy trên mọi PR, không lọc `paths` ở `on:`, vì check bắt buộc mà bị bỏ qua sẽ treo PR. Job đầu xác định PR có đổi `prompts/**`, `releases/**`, `contracts/**`, `src/lrg/**` không. Job cuối `model-ok` luôn chạy (`if: always()`): xanh khi không cần kiểm hoặc cổng không trả `ROLLBACK`, đỏ khi job kiểm lỗi. Dùng `pull_request`, không dùng `pull_request_target`; quyền chỉ đọc.
- [ ] Runner `ubuntu-latest`, llama.cpp bản CPU Linux đã ghim, `Qwen3.5-0.8B-Q4_K_M` (533 MB) trong `actions/cache` theo SHA-256.
- [ ] Chạy bản ở nhánh gốc và bản trong PR trên `smoke` **trong cùng một job**, không cache kết quả: CPU của các runner khác nhau có thể cho kết quả khác nhau. Contract đọc từ nhánh gốc để PR không tự nới ngưỡng.
- [ ] Bắt mã thoát của `lrg gate`: 1 và 3 thì đỏ, 2 thì xanh kèm cảnh báo, vì 100 câu không đủ kết luận lỗi nhỏ. Báo cáo ghi thẳng: cổng CI chỉ đáng tin với lỗi từ khoảng 10 điểm trở lên; lỗi nhỏ hơn do cổng 600 câu trên Kaggle lo.
- [ ] Ghi báo cáo Markdown vào `$GITHUB_STEP_SUMMARY`, nên không cần quyền ghi và chạy được với PR từ fork.
- [ ] `timeout-minutes: 60`. Đo thời gian thật; quá lâu thì giảm `examples` ở cả hai bản, không giảm số câu.

### Task 4.2: Kiểm tra bảo mật và phụ thuộc 🤖

- [ ] Bật CodeQL (Python, JavaScript), Dependabot hằng tuần (`uv`, `npm`, `github-actions`, `docker`), quét secret bằng `gitleaks` trong CI.
- [ ] Test `tests/test_workflows.py`: mọi `uses:` ghim SHA 40 ký tự; không có `pull_request_target`; `runs-on` chỉ thuộc nhãn chuẩn miễn phí; `upload-artifact` có `retention-days: 3`.

### Task 4.3: Phát hành 🤖

**Files:** Create `.github/workflows/{pages,release}.yml`

- [ ] `pages.yml`: push `main` → build wheel, build web, kiểm tra, deploy. Chỉ job deploy có `pages: write` và `id-token: write`.
- [ ] `release.yml`: tag `v*` → chạy lại CI, build wheel, tạo GitHub Release kèm `SHA256SUMS`. Ở v1.0 thêm ảnh Docker lên GHCR, đặt public.
- [ ] Dùng `gh api` bật Pages với nguồn GitHub Actions, và bảo vệ nhánh `main` yêu cầu `ci-ok` **và** `model-ok`. Không yêu cầu số người duyệt PR, vì Claude tự merge khi check xanh.

### Task 4.4: Bằng chứng cổng hoạt động 🤖

- [ ] PR A: viết lại prompt cùng nghĩa. Kỳ vọng: không đỏ.
- [ ] PR B: dùng bản lỗi "nửa nhãn" ở Task 3.3. Kỳ vọng: đỏ với `worse:intent`. Để PR ở trạng thái đóng, gắn nhãn `demo`, dẫn link từ README.
- [ ] Kết quả khác kỳ vọng thì ghi lại và tìm nguyên nhân bằng `superpowers:systematic-debugging`, không hạ ngưỡng cho xanh.
