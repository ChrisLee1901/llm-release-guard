# llm-release-guard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trạm kiểm định cho bản phát hành LLM: bản mới phải chứng minh không tệ hơn bản cũ, tệ hơn thì tự bị gỡ, chi phí 0 USD.

**Architecture:** Lõi Python chỉ dùng thư viện chuẩn: evaluator chấm từng câu, cổng so điểm theo cặp. v0.1 dùng lõi này trong CLI, CI và trình duyệt. v1.0 thêm gateway chia traffic và controller canary trên Docker Compose.

**Tech Stack:** Python 3.12 + uv, llama.cpp, Qwen3.5, FastAPI, SQLite, Kaggle T4 x2 (số liệu), Docker Compose (để tải về), Prometheus, Grafana, React + Vite + TypeScript, Pyodide, GitHub Actions, GitHub Pages, GHCR.

**Spec:** `../specs/2026-12-25-llm-release-guard-design.md`

**Global Constraints và kiểu dữ liệu chung:** `phases/00-shared.md` (mọi task đều áp dụng).

## Bản đồ phase

**Cách ít thao tác nhất:** mở terminal ở `D:\fpt\intern\llm-release-guard`, chạy `claude`, gõ `/model sonnet`, dán prompt này. Bị ngắt giữa chừng thì mở lại và dán đúng prompt đó.

```
Thực thi plan docs/superpowers/plans/2026-12-25-llm-release-guard.md, bắt đầu từ step chưa
đánh dấu đầu tiên, làm lần lượt từng phase tới khi phát hành v0.1.0.
Mỗi phase: làm đúng prompt trong mục "Cách chạy phase này bằng Sonnet" của file phase đó,
xong thì tự merge vào main và sang phase kế. Chỉ hỏi tôi ở step có nhãn 👤.
```

Làm tiếp tới v1.0: đổi `v0.1.0` thành `v1.0.0`. Muốn chạy riêng một phase thì dùng prompt trong file phase đó.

| Phase | Kết quả | Phụ thuộc | Song song |
|---|---|---|---|
| [0 Thử khả thi](phases/phase-0-kha-thi.md) | Số đo thật và quyết định làm tiếp hay không | — | Không. **Chốt chặn** |
| [1 Lõi và 4 nhóm output](phases/phase-1-loi.md) | Contract, release, evaluator, CI cơ bản | 0 | — |
| [2 Bộ quyết định](phases/phase-2-quyet-dinh.md) | Cổng thống kê và lệnh `lrg gate` | 1.1; riêng 2.4 cần 1.2-1.4 | 2.1-2.3 ∥ 1.2-1.4 |
| [3 Chạy model thật](phases/phase-3-chay-that.md) | 4 contract có dữ liệu và bản lỗi mẫu | 1, 2 | ∥ 5.1 |
| [4 CI/CD](phases/phase-4-cicd.md) | PR làm model tệ đi thì bị chặn | 3 | ∥ 5 |
| [5 Web demo, ra v0.1](phases/phase-5-web-v01.md) | Trang Pages công khai | 2 (thiết kế), 3 (dữ liệu, contract) | ∥ 4 |
| **Mốc v0.1** | **Đưa được vào CV** | 4, 5 | |
| [6 Canary và rollback](phases/phase-6-canary.md) | Gateway, controller, canary thật trên Kaggle, Compose để tải về | v0.1 | ∥ 8 |
| [7 Giám sát và diễn tập sự cố](phases/phase-7-giam-sat.md) | Dashboard, 6 bài diễn tập | 6.2 cho 7.1; 6 cho 7.2 | 7.1 ∥ 6.3 |
| [8 Làm sâu 4 nhóm output](phases/phase-8-lam-sau.md) | Dữ liệu lớn hơn, lát cắt, bản neo | v0.1 | ∥ 6, 7 |
| [9 Thí nghiệm, ra v1.0](phases/phase-9-thi-nghiem.md) | Tỉ lệ bắt đúng, chặn nhầm | 6, 7, 8 | — |
| [10 LoRA (tuỳ chọn)](phases/phase-10-lora.md) | Kiểm định model tự huấn luyện | 9 | — |

```
0 ─► 1.1 ─┬─► 1.2-1.4 ─┬─► 2.4 ─► 3  ─┬─► 4 ─┬─► v0.1 ─┬─► 6 ─► 7 ─┬─► 9 ─► v1.0 ─► (10)
          └─► 2.1-2.3 ─┘              └─► 5 ─┘         └─► 8 ──────┘
```

Làm song song thì mỗi nhánh một git worktree. Hai task cùng sửa một file thì làm tuần tự.

## Review Focus

Năm tình huống dễ gây hại nhất mà spec chỉ ngụ ý, và nơi có test:

1. File người dùng có dòng hỏng, trùng `id`, hoặc hai file không khớp `id`: báo đúng số dòng, không kết luận bừa (Task 1.4, 5.3).
2. Bản mới thiếu câu trả lời: tính là sai, không âm thầm bỏ qua (Task 2.2).
3. Cả hai bản cùng sập vì máy quá tải: `PAUSE`, không `ROLLBACK` (Task 2.2, 6.3, 7.2).
4. Máy tắt giữa canary: bật lại thì tiếp tục đúng mốc, không tự `PROMOTE` (Task 6.3).
5. Output của model chứa HTML hoặc Markdown độc: web hiện dạng chữ thuần (Task 5.2).
