# Ràng buộc và kiểu dữ liệu chung

Đọc file này trước mỗi phase. Phase 0 cần các mục "Ràng buộc", "Kaggle" (gồm "Dừng và chạy tiếp") và "Chia dữ liệu".

## Ràng buộc

- **0 USD:** không API trả phí, không dịch vụ cần thẻ, không runner lớn. Repo GitHub để public. Cache Actions dưới 10 GB, artifact giữ 3 ngày.
- **Không** Kubernetes, Terraform, MLflow, LLM chấm LLM, chạy code do model sinh.
- Python 3.12, và lõi phải chạy cả trên 3.14 (bản Python của Pyodide 314). Node 22. Quản lý gói bằng `uv` và `pnpm`.
- `src/lrg/core/` **chỉ** import thư viện chuẩn. Thứ cần gói ngoài nằm ở `src/lrg/run/` hoặc `src/lrg/serve/`.
- **Mọi lượt chạy model để lấy số liệu đều trên Kaggle T4 x2** (mục dưới). Máy cá nhân chỉ viết code, chạy test với server giả và làm web; không tải model, không chạy Docker. Kết quả tải về đặt ở `runs/`, bị git bỏ qua. Mọi file tải về phải khớp SHA-256.
- **Docker chỉ để người khác tải về chạy:** viết Compose, kiểm trên GitHub Actions, đăng ảnh lên GHCR. README ghi rõ số liệu đo trên Kaggle, không phải qua Docker.
- Sampling khi chấm: `temperature=0`, `presence_penalty=0`, `seed=0`, thinking tắt.
- `llama-server` luôn có: `--fit off -ngl 99 --parallel 1 --cache-ram 256 --host 127.0.0.1` và `-c` tường minh. Riêng trong container dùng `--host 0.0.0.0`, không publish cổng ra ngoài.
- Danh sách nhãn đặt ở system message; câu của người dùng và ví dụ truy hồi đặt ở user message, để dùng lại cache.
- Git và phát hành: Claude tự làm, theo mục "Tự làm và khi nào hỏi".

## Tự làm và khi nào hỏi

Người dùng đã cho phép (2026-12-25): commit, push, mở PR, merge vào `main`, tạo repo GitHub public `llm-release-guard`, bật Pages và bảo vệ nhánh, gắn tag, phát hành. Chỉ áp dụng cho repo này. Không hỏi lại.

**Điều kiện, Claude tự kiểm:**
- Merge: test và check bắt buộc xanh, một subagent đã review diff. Không ép merge khi đỏ.
- Trước lần push đầu và mỗi tag: quét secret, xem danh sách file sẽ công khai. Commit bằng email noreply của GitHub (đặt trong git config của repo), không để lộ email thật.
- Tag `v*`: CI trên `main` xanh, đã thử README từ thư mục sạch, số liệu trong README khớp file kết quả.
- Không force-push `main`, không xoá hay ghi đè tag đã công khai, không xoá repo.

**Chỉ dừng để hỏi khi:**
1. Cần đăng nhập hoặc thao tác mà chỉ chủ tài khoản làm được.
2. Phase 0 ra NO-GO.
3. Có khả năng phát sinh chi phí, hoặc phải phá một luật cứng trong `CLAUDE.md`.
4. ~~Hướng thiết kế web (Task 5.1).~~ Người dùng đã uỷ quyền ngày 2026-12-25: subagent `opus` tự chọn.

Khi buộc phải hỏi: gộp mọi thứ vào một lần, ghi đúng lệnh hoặc nút cần bấm, và làm tiếp các việc không phụ thuộc. Lựa chọn khác thì tự quyết, ghi vào ADR.

## Kaggle

- Phần cứng: T4 x2. `CUDA_VISIBLE_DEVICES=0` cho bản cũ (cổng 8081), `=1` cho bản mới (cổng 8082). Khi không cần chạy cùng lúc thì mỗi GPU nhận một nửa hàng đợi.
- llama.cpp: gói dựng sẵn `llama-b13701-bin-ubuntu-cuda-12.8-x64.tar.gz` và `cudart-...-ubuntu-cuda-12.8-x64.tar.gz`. Không chạy được thì gắn dataset `llamacpp-sm75-bin` từ dự án trước, sau khi kiểm nó nạp được Qwen3.5.
- `kaggle/*.ipynb` sinh từ `kaggle/src/*.py` bằng `kaggle/build_notebooks.py`; test kiểm hai bên khớp nhau. Không sửa notebook bằng tay. Khi repo đã public, notebook cài code theo đúng commit SHA; Phase 0 thì nhúng code vào notebook.
- Dừng ở 11 giờ 30 phút và chạy tiếp phiên sau: xem mục "Dừng và chạy tiếp" ngay dưới.
- Kết quả: một file `results.zip` gồm JSONL, `env.json` (GPU, driver, bản llama.cpp, commit, hash model) và log.
- **Claude tự chạy** bằng `scripts/kaggle_run.py` (tạo ở Task 0.1), gọi `uvx kaggle` (đã xem trợ giúp của bản 2.2.6, chưa chạy thật): `kernels push --accelerator NvidiaTeslaT4` → chờ `kernels status` → `kernels output` về `runs/`. Notebook để private, bật Internet. Người dùng chỉ đăng nhập một lần: `uvx kaggle auth login`.
- Chạy script ở nền. Máy tắt hay session đóng thì Kaggle vẫn chạy; gọi lại script thì nó theo dõi tiếp lần đang chạy, không đẩy bản mới.
- Trước mỗi phiên xem `uvx kaggle quota`. Không đủ hạn mức thì ghi lại ngày có thể chạy và làm việc khác, không tìm cách lách.
- Không mở tunnel, không giữ phiên sống, không dùng nhiều tài khoản để lách hạn mức. Không đưa token vào notebook.
- Hai bản đem so phải chạy cùng loại GPU và cùng cấu hình. Không trộn kết quả Kaggle với máy khác.

### Dừng và chạy tiếp (bắt buộc với mọi notebook)

Kaggle cắt phiên ở 12 giờ. Mọi notebook dùng chung `kaggle/src/session.py`:

```python
class Session:
    def __init__(self, work: Path, previous: Path | None, *, clock=time.monotonic, elapsed0: float): ...
    def remaining(self) -> float                 # số giây tới mốc 11:30
    def can_start(self, estimate_s: float) -> bool   # False nếu việc không kịp xong trước 11:20
    def is_done(self, job_id: str) -> bool
    def finish(self, job_id: str) -> None         # ghi file .done sau khi kiểm đủ số dòng
    def close(self) -> None                       # tắt server, ghi progress.json, đóng gói results.zip
```

1. **Tính giờ từ lúc phiên bắt đầu**, không phải từ lúc script chạy: `elapsed0` lấy từ tuổi của tiến trình số 1 (`ps -o etimes= -p 1`), không đọc được thì cộng dư 5 phút.
2. **Hai mốc:** 11:20 ngừng gửi câu mới và chờ câu đang chạy; 11:30 mọi thứ đã lưu và notebook kết thúc bình thường. Có luồng canh giờ riêng để vẫn dừng được khi một lượt gọi bị treo.
3. **Mã việc** `job_id` = `release_id` + phần dữ liệu + hash model + bản llama.cpp + 8 ký tự băm của mọi request (ADR 0003). Kết quả ở `out/<job_id>.jsonl`, xong thì có `out/<job_id>.done` chứa số dòng và SHA-256.
4. **Phiên sau:** `kaggle_run.py` gắn output phiên trước qua `kernel_sources`. Tài liệu Kaggle không nói notebook gắn được chính nó, nên dùng luân phiên hai notebook `<tên>-a` và `<tên>-b`, mỗi cái gắn cái kia. Notebook chép toàn bộ sang `/kaggle/working`, nên mỗi output luôn chứa kết quả cộng dồn và chỉ cần gắn phiên gần nhất.
   - Có `.done` và khớp hash → **bỏ qua cả file**.
   - Có file dở → **bỏ qua các `id` đã có**, làm tiếp phần còn lại. Dòng cuối ghi dở thì xoá dòng đó.
   - `.done` không khớp → làm lại việc đó và ghi cảnh báo.
   - Câu có `error` thì chạy lại một lần ở phiên sau.
5. **Mỗi câu ghi xong là đẩy ngay ra đĩa.** Lỗi giữa chừng phải được bắt, vẫn gọi `close()` và kết thúc không báo lỗi, để Kaggle giữ output.
6. Ô cuối in rõ: `XONG TẤT CẢ`, hoặc `CÒN n VIỆC`. `progress.json` ghi cùng thông tin; `kaggle_run.py` đọc nó và tự chạy phiên kế. Dừng và báo lỗi nếu một phiên không làm thêm được việc nào, hoặc đã chạy 4 phiên liên tiếp.

## Chia dữ liệu MASSIVE vi-VN (khoá một lần, seed 20261225)

Bỏ các câu trùng sau chuẩn hoá NFC + chữ thường: câu dev trùng train bị bỏ khỏi dev; câu test trùng train hoặc dev bị bỏ khỏi test.

| Tên | Nguồn | Số câu | Được dùng cho |
|---|---|---|---|
| `examples` | train | còn lại | ví dụ trong prompt |
| `smoke` | dev | 100 | Phase 0, CI |
| `offline` | dev | 600 | cổng offline |
| `probe1..3` | dev | 300 mỗi phần | 3 mốc canary |
| `truth` | test | 1.000 | chỉ để xác định bản xấu/tốt, **không bao giờ** dùng để chỉnh |

Các phần dev không giao nhau. Sau khi bỏ trùng mà dev không đủ 1.600 câu thì giảm `offline`, giữ nguyên các phần khác, và ghi số thật vào `data/splits/README.md`.

## Kiểu dữ liệu (`src/lrg/core/types.py`)

```python
Decision = Literal["PROMOTE", "HOLD", "ROLLBACK", "PAUSE"]

@dataclass(frozen=True)
class Row:                      # một dòng JSONL, cũng là định dạng file người dùng tải lên
    id: str
    input: str
    output: str
    expected: Any = None
    tool_calls: tuple[dict, ...] = ()
    finish_reason: str = "stop"
    latency_ms: float | None = None
    completion_tokens: int | None = None
    error: str | None = None
    slices: tuple[str, ...] = ()

@dataclass(frozen=True)
class Score:
    id: str
    values: dict[str, float]    # mỗi giá trị trong [0, 1], cao là tốt
    hard_fail: bool = False     # hỏng định dạng hoặc vi phạm bất biến
    reasons: tuple[str, ...] = ()

@dataclass(frozen=True)
class MetricResult:
    name: str; n: int; stable: float; candidate: float
    delta: float; low: float; high: float      # khoảng của (candidate - stable)

@dataclass(frozen=True)
class Verdict:
    decision: Decision
    reasons: tuple[str, ...]    # mã ở bảng dưới, kèm ":<tên>" khi cần
    metrics: tuple[MetricResult, ...]
    slices: tuple[MetricResult, ...]
    n: int
    contract: str; stable_id: str; candidate_id: str
```

```python
@dataclass(frozen=True)
class ScoredPair:               # thứ duy nhất phần thống kê nhìn thấy
    id: str; stable: Score; candidate: Score
    stable_error: bool; candidate_error: bool          # Row.error khác rỗng
    stable_latency_ms: float | None; candidate_latency_ms: float | None
    stable_tokens: int | None; candidate_tokens: int | None
    slices: tuple[str, ...]

@dataclass(frozen=True)
class Failure:                  # một câu bản mới sai mà bản cũ đúng, để hiển thị
    id: str; input: str; expected: Any; stable: str; candidate: str; reasons: tuple[str, ...]

@dataclass(frozen=True)
class Contract:
    name: str; family: str; margin: float; alpha: float; min_samples: int
    primary: tuple[str, ...]; slices: tuple[str, ...]
    latency_p95_ratio: float | None; tokens_ratio: float | None
    options: dict[str, Any]; known_bad: str | None

@dataclass(frozen=True)
class Release:                  # giữ đúng các bảng của file TOML bên dưới
    name: str; contract: str
    model: dict[str, Any]; prompt: dict[str, Any]; sampling: dict[str, Any]; server: dict[str, Any]
```

`latency_ms` = `timings.prompt_ms + timings.predicted_ms` do llama-server trả về, **không** gồm thời gian xếp hàng. Thiếu `timings` thì để `None`.

Mã lý do: `worse:<metric>`, `not_worse`, `inconclusive:<metric>`, `too_few_samples`, `slice_drop:<slice>`, `errors_up`, `latency_up`, `tokens_up`, `infra_unhealthy`, `canary_down`, `anchor_drop:<metric>`, `manual_abort`, `evaluator_error`, `no_latency_data`, `no_tokens_data`.

## Contract và release (TOML, đọc bằng `tomllib`)

```toml
# contracts/massive-json.toml
name = "massive-json"
family = "structured"            # exact | structured | short_text | free_text | custom
margin = 0.05
alpha = 0.05
min_samples = 300
primary = ["intent", "slots_f1"] # Phase 0 có thể bỏ slots_f1
slices = ["calendar", "play", "qa", "email", "iot"]   # tối đa 6

[limits]
latency_p95_ratio = 1.5
tokens_ratio = 1.5

[options]                        # tuỳ nhóm
required = ["intent", "slots"]

[selftest]
known_bad = "releases/massive/bad-half-labels.toml"
```

```toml
# releases/massive/stable.toml
name = "stable"
contract = "massive-json"
[model]
repo = "unsloth/Qwen3.5-0.8B-GGUF"
file = "Qwen3.5-0.8B-Q8_0.gguf"
sha256 = "<do scripts/fetch_model.py ghi>"
[prompt]
system = "prompts/massive/v1.md"
examples = 8                     # 0 = không ví dụ; >0 = truy hồi từ `examples`
schema = "contracts/schemas/massive.json"
[sampling]
temperature = 0.0
max_tokens = 256
[server]
ctx = 4096
```

`release_id` = 12 ký tự đầu SHA-256 của JSON chuẩn hoá (khoá sắp xếp), trong đó đường dẫn file được thay bằng hash nội dung file.

## Lệnh CLI

| Lệnh | Làm gì |
|---|---|
| `lrg run --release R --split S --out F` | Gọi model, ghi JSONL, chạy tiếp được khi bị ngắt |
| `lrg gate --contract C --stable A --candidate B [--anchor N] --json V` | So hai file, thoát 0 `PROMOTE`, 1 `ROLLBACK`, 2 `HOLD`/`PAUSE`, 3 đầu vào sai |
| `lrg selftest --contract C --stable A --rerun A2 --bad B` | Kiểm contract có phân biệt được không |
| `lrg canary start\|status\|abort` | v1.0 |

## Quy ước mỗi task

Viết test trước, chạy thấy FAIL, viết code, chạy thấy PASS, chạy `uv run ruff check . && uv run pyright && uv run pytest -q`, rồi commit theo mẫu `feat(core): ...`.

🤖 Claude làm. 👤 cần người dùng, chỉ dùng cho bốn trường hợp ở mục "Tự làm và khi nào hỏi".
