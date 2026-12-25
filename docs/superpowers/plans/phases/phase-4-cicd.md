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

**Files:** Create `.github/workflows/model-gate.yml`, `releases/ci/*.toml`, `contracts/ci-massive.toml` (`min_samples = 100`, `margin = 0.10`, `primary = ["intent"]`, không `slices`, không `latency_p95_ratio`); Test `tests/test_ci_gate.py`

**Đã có từ Phase 3:** `lrg run` (chạy tiếp được, cần chạy ở gốc repo), biến môi trường `LLAMA_SERVER` và `LRG_MODELS`, `scripts/fetch_model.py` (kiểm hash). `releases/massive-json/*.toml` là bản ghi của thí nghiệm, có test khoá request theo Phase 0: **không sửa**. Bản được kiểm trên PR là `releases/ci/stable.toml`: như `massive-json/stable` nhưng `contract = "ci-massive"` và file model Q4_K_M.

- [x] Workflow chạy trên mọi PR, không lọc `paths` ở `on:`, vì check bắt buộc mà bị bỏ qua sẽ treo PR. Job đầu xác định PR có đổi `prompts/**`, `releases/**`, `contracts/**`, `src/lrg/**` không. Job cuối `model-ok` luôn chạy (`if: always()`): xanh khi không cần kiểm hoặc cổng không trả `ROLLBACK`, đỏ khi job kiểm lỗi. Dùng `pull_request`, không dùng `pull_request_target`; quyền chỉ đọc.
- [x] Runner `ubuntu-latest`, llama.cpp bản CPU đã ghim: `llama-b13701-bin-ubuntu-x64.tar.gz`, SHA-256 `f7d24325a81b07f5fcf4d60c25ec57322904082b19fd614bb567e5849acdb119`. Model `Qwen3.5-0.8B-Q4_K_M.gguf` (533 MB, cùng `revision` với `massive-json/stable`), SHA-256 `bd258782e35f7f458f8aced1adc053e6e92e89bc735ba3be89d38a06121dc517`, để trong `actions/cache` theo SHA-256.
- [x] Chạy bản ở nhánh gốc và bản trong PR trên `smoke` **trong cùng một job**, không cache kết quả: CPU của các runner khác nhau có thể cho kết quả khác nhau. Contract **và lệnh `lrg gate`** lấy từ nhánh gốc để PR không tự nới ngưỡng hay sửa cổng; mỗi bên dùng `lrg run` của chính mình, chạy trong worktree riêng. Nhánh gốc chưa có `releases/ci/stable.toml` (chỉ xảy ra ở PR tạo ra nó) thì so bản trong PR với chính nó và ghi rõ trong báo cáo.
- [x] Bắt mã thoát của `lrg gate`: 1 và 3 thì đỏ. Mã 2 gộp hai kết luận, nên đọc `decision` trong JSON: `HOLD` thì xanh kèm cảnh báo, vì 100 câu không đủ kết luận lỗi nhỏ; `PAUSE` thì **đỏ**, vì hạ tầng lỗi nghĩa là chưa kiểm được gì. Thiếu file hoặc giá trị lạ cũng đỏ. Test bảng quyết định này. Báo cáo ghi thẳng: cổng CI chỉ đáng tin với lỗi từ khoảng 15 điểm trở lên (sửa sau review: lỗi 10 điểm chỉ bị chặn 46-65% khi 20-30% câu đổi kết quả); lỗi nhỏ hơn do cổng 600 câu trên Kaggle lo.
- [x] Ghi báo cáo Markdown vào `$GITHUB_STEP_SUMMARY`, nên không cần quyền ghi và chạy được với PR từ fork. Hai bên có cùng `release_id` thì ghi thẳng "bản phát hành CI không đổi, chỉ kiểm code chạy"; PR đổi file trong `releases/` ngoài `releases/ci/` thì ghi rõ thay đổi đó không được CI chạy model.
- [x] Mỗi lượt gọi có hạn 30 giây (`client.TIMEOUT`), đặt cho T4. Đo độ trễ trên runner CPU trước: có câu bị `timeout` thì thêm `--timeout` cho `lrg run`, vì từ 5% câu lỗi là cổng ra `PAUSE`.
- [x] `timeout-minutes: 60`. Đo thời gian thật; quá lâu thì giảm `examples` ở cả hai bản, không giảm số câu. Đo ngày 2026-12-25: mỗi bên 100 câu khoảng 4,7 phút, cả job 9 đến 10 phút, 0 lỗi, không timeout.

**Khác plan, chọn khi làm (2026-12-25), đều theo hướng chặt hơn (luật cứng 8):**

- `HOLD` chỉ xanh khi mọi lý do là `inconclusive:*` **và** điểm nhánh gốc trên `margin`. `too_few_samples`, `no_tokens_data`, hay hai bên cùng hỏng thì chưa kiểm được gì nên đỏ như `PAUSE`.
- Danh sách đường dẫn cần kiểm có thêm `data/splits`, `src` (cả thư mục), `scripts/{ci_gate,fetch_model}.py`, `model-gate.yml`, `pyproject.toml`, `uv.lock`, `.python-version`, `.gitattributes`: đổi các file này cũng đổi được câu trả lời. Bản CI đọc file ngoài vùng này thì đỏ.
- Có thêm sự kiện `edited`: PR mở vào nhánh khác rồi chuyển sang `main` phải chạy lại, nếu không nó giữ kết quả so với nhánh cũ.
- Nhánh gốc là `HEAD^1` của commit merge, không phải `base.sha` trong sự kiện, vì `base.sha` có thể cũ hơn.
- Notebook Kaggle không nhúng `releases/ci/` và `contracts/ci-*`, nếu không mọi PR đổi bản CI sẽ làm đỏ `ci-ok`.

**Giới hạn đã biết:** với `pull_request`, file workflow lấy từ chính PR, nên người cố tình vẫn sửa được `model-gate.yml` (hoặc cho code của PR ghi sẵn đáp án) để `model-ok` xanh. Cổng này chặn lỗi vô ý; PR từ người lạ vẫn phải có người đọc diff. PR chỉ được so với nhánh gốc ngay trước nó, nên nhiều PR liên tiếp cùng `HOLD` có thể tụt dần. Đổi bản llama.cpp trong workflow thì đổi ở cả hai bên, nên cổng không thấy.

### Task 4.2: Kiểm tra bảo mật và phụ thuộc 🤖

- [x] Bật CodeQL (Python; thêm JavaScript khi `web/package.json` đã có, nếu không job sẽ đỏ), Dependabot hằng tuần (`uv`, `github-actions`; thêm `npm` cùng lúc với web, `docker` ở Phase 6), quét secret bằng `gitleaks` trong CI. Chưa có `web/package.json` nên chưa có JavaScript và `npm`; `tests/test_workflows.py` đỏ nếu web vào mà thiếu hai phần này.
- [x] Test `tests/test_workflows.py`: mọi `uses:` ghim SHA 40 ký tự; không có `pull_request_target`; `runs-on` chỉ thuộc nhãn chuẩn miễn phí; `upload-artifact` có `retention-days: 3`.

### Task 4.3: Phát hành 🤖

**Files:** Create `.github/workflows/{pages,release}.yml`

- [x] `pages.yml` (làm sau khi Task 5.2 đã vào `main`): push `main` → build wheel, build web, kiểm tra, deploy. Chỉ job deploy có `pages: write` và `id-token: write`.
- [x] `release.yml`: tag `v*` → chạy lại CI, build wheel, tạo GitHub Release kèm `SHA256SUMS`. Ở v1.0 thêm ảnh Docker lên GHCR, đặt public.
- [x] Dùng `gh api` bật Pages với nguồn GitHub Actions, và bảo vệ nhánh `main` yêu cầu `ci-ok` **và** `model-ok`. Không yêu cầu số người duyệt PR, vì Claude tự merge khi check xanh. Chỉ bật bảo vệ sau khi cả hai check đã chạy xong ít nhất một lần; từ đó mọi thay đổi vào `main` đi qua PR.

### Task 4.4: Bằng chứng cổng hoạt động 🤖

- [x] PR A: `releases/ci/stable.toml` trỏ sang `prompts/massive-json/v2.md` (prompt của `good-reworded`). Kỳ vọng: không đỏ.
- [x] PR B: `releases/ci/stable.toml` lấy phần `[prompt]` của `releases/massive-json/bad-half-labels.toml`. Kỳ vọng: `model-ok` đỏ với `worse:intent`, còn `ci-ok` vẫn xanh, để thấy test thường không bắt được lỗi này. Để PR ở trạng thái đóng, gắn nhãn `demo`, dẫn link từ README.
- [x] Kết quả khác kỳ vọng thì ghi lại và tìm nguyên nhân bằng `superpowers:systematic-debugging`, không hạ ngưỡng cho xanh.
