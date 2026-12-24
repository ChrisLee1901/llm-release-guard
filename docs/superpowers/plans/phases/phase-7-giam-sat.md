# Phase 7: Giám sát và diễn tập sự cố

**Mục tiêu:** Nhìn dashboard là biết vì sao một bản bị gỡ; mỗi sự cố chính đã được thử thật.
**Phụ thuộc:** 7.1 cần 6.2; 7.2 cần Phase 6. **Song song:** 7.1 ∥ 6.3.
**Xong khi:** 6 bài diễn tập qua trên GitHub Actions với model giả, và đã chạy với model thật trên Kaggle; có ảnh chụp dashboard.

## Cách chạy phase này bằng Sonnet

**Trước khi chạy:** Phase 6 đã merge vào `main`.

1. Mở terminal ở `D:\fpt\intern\llm-release-guard`, chạy `claude`, gõ `/model sonnet`.
2. Dán prompt:

```
Dùng skill superpowers:subagent-driven-development để thực thi
docs/superpowers/plans/phases/phase-7-giam-sat.md.
Chỉ đọc: CLAUDE.md, docs/superpowers/plans/phases/00-shared.md và file phase này.
Chỉ mở spec/research khi một task ghi rõ cần, hoặc khi plan chưa rõ.
Làm trên nhánh `phase-7` tách từ main (hoặc nhánh `task-<id>` nếu chạy song song bằng worktree).
Tự làm hết, kể cả push, merge vào main, tạo repo, gắn tag và chạy Kaggle, theo mục
"Tự làm và khi nào hỏi" trong 00-shared.md. Chỉ hỏi tôi ở step có nhãn 👤.
Đánh dấu [x] từng step khi xong. Commit theo từng task.
Xong phase thì tự merge vào main.
```

3. Phase chưa xong mà mở session mới: dán lại đúng prompt trên, thêm dòng "Làm tiếp từ step chưa đánh dấu".
4. Xong phase: gõ `/clear`. Chạy `/graphify . --update` nếu repo đã có `graphify-out/`. Sang phase kế theo bản đồ trong mục lục plan.

---

### Task 7.1: Prometheus và Grafana 🤖

**Files:** Create `ops/prometheus.yml`, `ops/alerts.yml`, `ops/grafana/**`; Modify `compose.yml`; Test `tests/serve/test_metrics.py`

- [ ] Chỉ số: `lrg_requests_total{role,status}`, `lrg_request_seconds{role}`, `lrg_tokens_total{role}`, `lrg_violations_total{role,code}`, `lrg_canary_weight`, `lrg_probe_score{role,metric}`, `lrg_decisions_total{decision}`. Nhãn `role` chỉ là `stable` hoặc `canary`; không đưa `release_id`, user hay câu hỏi vào nhãn.
- [ ] Lấy thêm số liệu gốc của llama-server qua `--metrics`.
- [ ] Một dashboard: hàng 1 kết luận và weight; hàng 2 điểm thăm dò hai bản kèm mức cho phép; hàng 3 lỗi, độ trễ, token. Nạp tự động từ file.
- [ ] Cảnh báo: canary bị gỡ, `PAUSE` quá 5 phút, bản cũ lỗi trên 5%.
- [ ] Prometheus giữ 3 ngày; hai dịch vụ thuộc profile `obs`, giới hạn 512 MB RAM mỗi dịch vụ; cổng chỉ mở ở `127.0.0.1`; mật khẩu Grafana lấy từ `.env`.

### Task 7.2: Diễn tập 🤖

**Files:** Create `scripts/drill.py`, `docs/runbook.md`

- [ ] Trong CI, bài diễn tập tác động lên container; trên Kaggle thì lên tiến trình. Kịch bản và cách kiểm giống nhau.
- [ ] Sáu bài, mỗi bài tự kiểm kết quả và lưu nhật ký sự kiện:

| Bài | Kỳ vọng |
|---|---|
| Bản lỗi "nửa nhãn" (Task 3.3), server vẫn 200 | `ROLLBACK` `worse:intent` |
| Tắt canary | `ROLLBACK` `canary_down`, người dùng không nhận lỗi |
| Canary chậm gấp 3 | `ROLLBACK` `latency_up` |
| Tắt cả hai model | `PAUSE`, không `ROLLBACK` |
| Khởi động lại controller giữa mốc 2 | Tiếp tục đúng mốc |
| Hỏng riêng nhóm `calendar` (`bad-calendar`, Task 3.3) | `HOLD` hoặc `ROLLBACK`; ghi kết quả thật |

- [ ] `docs/runbook.md`: mỗi kết luận có 3 bước xử lý, kèm cách rollback tay.
- [ ] Ảnh dashboard chụp bằng Playwright trong job CI chạy profile `obs`, ghi chú "dữ liệu từ model giả". Trong job đó đo RAM của cả hệ thống và ghi vào README.
