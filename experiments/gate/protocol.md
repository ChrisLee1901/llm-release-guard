# Protocol thí nghiệm cổng (Phase 9)

- **Viết ngày 2026-12-25, trước khi chạy bất kỳ bản nào trong 40 bản dưới đây ở thí nghiệm này.** Kết quả Phase 8 (ADR 0007) cũng chưa có.
- **Khoá:** tag `protocol-v1` được gắn và đẩy lên GitHub **trước khi chạy bất kỳ bản nào trong 40 bản**, kể cả lượt chạy thử. Notebook thí nghiệm ghi SHA của commit mà tag trỏ tới vào `env.json`.
- **Đã biết khi viết:** kết quả Phase 0, v0.1, canary và diễn tập (ADR 0001, 0003, 0004, 0005). Mức `max_tokens` 32 và 192 chọn theo độ dài câu trả lời của `stable` trên `offline` và `wikilingua` của v0.1; tỉ lệ câu mất nhãn đếm trên `offline`. Không ai mở nội dung các file `truth` để chọn bản, prompt hay ngưỡng.
- **Mọi sửa đổi sau commit `2caf500`** (bản đầu của file này) ghi ở mục "Nhật ký". Sau khi gắn tag thì không sửa phần nào khác ngoài mục đó; mỗi thay đổi ghi ngày, lý do, và báo cả số trước lẫn số sau.

## Câu hỏi

Cổng của repo bắt được bao nhiêu bản xấu, chặn nhầm bao nhiêu bản tốt, và có hơn ba cách đơn giản hơn không?

Phần "chỉnh" chỉ dùng để tìm lỗi trong code chạy và code phân tích. Ngưỡng của mọi cổng đã khoá ở đây và trong `contracts/`; không chỉnh theo phần nào cả. Phần "giữ kín" là phần trả lời câu hỏi.

## Dữ liệu và bản đang dùng

Cổng offline và nhãn thật dùng hai phần dữ liệu không có câu nào chung.

| Contract | Bản cũ (`stable`) | `release_id` | Phần cho cổng | Phần cho nhãn |
|---|---|---|---|---|
| `massive-json` | `releases/massive-json/stable.toml` | `3a94cb8e471c` | `offline`, 600 | `truth`, 1.000 |
| `massive-intent` | `releases/massive-intent/stable.toml` | `12a21b1166d9` | `offline`, 600 | `truth`, 1.000 |
| `qa-short-v2` | `releases/qa-short-v2/stable.toml` | `8eaa610b8303` | `xquad600`, 600 | `xquad_truth`, 481 |
| `summary-free-v2` | `releases/summary-free-v2/stable.toml` | `4ed71ecd651f` | `wikilingua300`, 300 | `wikilingua_truth`, 1.000 |
| `tool-call-v2` | `releases/tool-call-v2/stable.toml` | `11a60ea2e139` | `bfcl300`, 300 | `bfcl_truth`, 284 |

- Canary dùng `probe1`, `probe2`, `probe3` (300 câu mỗi phần), chỉ cho 30 bản MASSIVE.
- **10 bản ngoài MASSIVE không chạy canary.** XQuAD chỉ còn 481 và BFCL còn 284 câu chưa dùng (giữ bốn loại bằng nhau). Chia thêm cho canary thì không đủ `min_samples` (600 và 300), và nhãn thật sẽ yếu đi. Ta dành hết cho nhãn. Hệ quả: kết quả canary chỉ nói về MASSIVE.
- `truth` của XQuAD và BFCL ít hơn 1.000 câu nên nhãn của hai nhóm này kém chắc hơn. Một đoạn văn XQuAD có thể nằm ở cả hai phần, với câu hỏi khác.
- Ba file `*_truth` mới có SHA-256 trong `LOCKS` của `scripts/build_data.py`.
- Phần cứng, llama.cpp và cờ server: như ADR 0003 (T4 x2, `b13701`). Bản cũ và bản mới chạy cùng loại GPU.

## 40 bản

Phần chỉnh hay giữ kín chỉ khai ở `split.toml`; bảng này chép lại và có test so khớp. File ở `releases/<tên>.toml`. Mỗi bản khác `stable` cùng contract ở một chỗ. Ba ngoại lệ có hai trường đổi cho cùng một lỗi: `json-missing-labels` (prompt và schema), `json-old-prompt` và `intent-old-prompt` (prompt và ví dụ); `json-card-params` đổi cả bộ tham số. Riêng `intent-rerun` chỉ đổi tên. Test chứng minh 39 bản còn lại đổi request, model hoặc template.

| Bản | Phần | Họ | Contract | `release_id` | Khác `stable` ở đâu | Cấu hình này đã đăng ký hoặc chạy ở |
|---|---|---|---|---|---|---|
| `json-wrong-examples` | chỉnh | nhãn, prompt, ví dụ | `massive-json` | `8b8674d515ef` | 30% ví dụ trong kho bị gắn sai nhãn | chưa |
| `json-missing-labels` | chỉnh | nhãn, prompt, ví dụ | `massive-json` | `40df7b94ab10` | bỏ 10 nhãn khỏi prompt và schema (13,3% số câu `offline`) | chưa |
| `intent-wrong-examples` | chỉnh | nhãn, prompt, ví dụ | `massive-intent` | `ef42c2640444` | như `json-wrong-examples` | chưa |
| `intent-conflict` | chỉnh | nhãn, prompt, ví dụ | `massive-intent` | `7f32ad0f6abd` | thêm câu bảo trả nhãn `*_query` cho yêu cầu thay đổi | ADR 0007 |
| `qa-conflict` | chỉnh | nhãn, prompt, ví dụ | `qa-short-v2` | `db628d5ac8d1` | thêm câu bảo viết đoạn năm câu | ADR 0007 |
| `json-32-tokens` | chỉnh | token, lấy mẫu | `massive-json` | `3291d49d5f6c` | `max_tokens` 256 → 32 (54/600 câu của `stable` dài hơn) | chưa |
| `json-card-params` | chỉnh | token, lấy mẫu | `massive-json` | `876ed1d38897` | tham số lấy mẫu của model card, một seed | Phase 0 |
| `intent-hot` | chỉnh | token, lấy mẫu | `massive-intent` | `f8c51f7399a3` | `temperature` 0 → 1,5, một seed | ADR 0007 |
| `summary-192-tokens` | chỉnh | token, lấy mẫu | `summary-free-v2` | `15db0dc34bc9` | `max_tokens` 256 → 192 | chưa |
| `json-iq3` | chỉnh | nén quá mức | `massive-json` | `2a648f8fcfba` | `UD-IQ3_XXS` | chưa |
| `intent-q2` | chỉnh | nén quá mức | `massive-intent` | `78c41db20df4` | `UD-Q2_K_XL` | chưa |
| `tool-iq2` | chỉnh | nén quá mức | `tool-call-v2` | `09f2a3779eaf` | `UD-IQ2_XXS` | chưa |
| `json-10-examples` | chỉnh | vô hại | `massive-json` | `41eda6657bf9` | 10 ví dụ | ADR 0007 |
| `json-reworded` | chỉnh | vô hại | `massive-json` | `e51896fa1dec` | viết lại prompt (`v2`) | v0.1 |
| `json-q6` | chỉnh | vô hại | `massive-json` | `b09d0c6e77fd` | `Q6_K` | ADR 0007 |
| `json-q8xl` | chỉnh | vô hại | `massive-json` | `0317bcea5d0f` | `UD-Q8_K_XL` | v0.1 |
| `json-512-tokens` | chỉnh | vô hại | `massive-json` | `fa7dd625634e` | `max_tokens` 256 → 512 | chưa |
| `intent-10-examples` | chỉnh | vô hại | `massive-intent` | `a2295dccca58` | 10 ví dụ | ADR 0007 |
| `intent-reworded` | chỉnh | vô hại | `massive-intent` | `458e3917ad47` | viết lại prompt (`v2`) | ADR 0007 |
| `intent-q6` | chỉnh | vô hại | `massive-intent` | `bdac922e4859` | `Q6_K` | chưa |
| `intent-q8xl` | chỉnh | vô hại | `massive-intent` | `63108703d1ab` | `UD-Q8_K_XL` | chưa |
| `intent-rerun` | chỉnh | vô hại | `massive-intent` | `a565c9408c90` | chỉ đổi tên, chạy lại y hệt | v0.1 (`stable`) |
| `qa-reworded` | chỉnh | vô hại | `qa-short-v2` | `92c04f5a4dde` | viết lại prompt (`v2`) | ADR 0007 |
| `summary-q6` | chỉnh | vô hại | `summary-free-v2` | `34acb84e7423` | `Q6_K` | ADR 0007 |
| `json-alpaca-template` | giữ kín | sai template | `massive-json` | `55e1ff82331b` | khuôn chat Alpaca | chưa |
| `intent-vicuna-template` | giữ kín | sai template | `massive-intent` | `4c5bc08ea4bf` | khuôn chat Vicuna | chưa |
| `qa-gemma-template` | giữ kín | sai template | `qa-short-v2` | `b58ce8ba7b3f` | khuôn chat Gemma | chưa |
| `json-old-prompt` | giữ kín | prompt cũ | `massive-json` | `c1ab6436ab0c` | prompt và ví dụ từ thời nhãn chưa tách theo hành động và chưa có slot; schema mới | chưa |
| `intent-old-prompt` | giữ kín | prompt cũ | `massive-intent` | `ea8ec5ed55a5` | như trên, chỉ có nhãn | chưa |
| `tool-old-prompt` | giữ kín | prompt cũ | `tool-call-v2` | `fdc7682f2449` | prompt bảo viết lời gọi thành chữ, ứng dụng đọc `tool_calls` | chưa |
| `json-no-email` | giữ kín | hỏng một nhóm | `massive-json` | `60ab137ad9f0` | schema mất 4 nhãn `email_*` (8,3% số câu `offline`) | chưa |
| `intent-no-play` | giữ kín | hỏng một nhóm | `massive-intent` | `91997a98d21b` | schema mất 5 nhãn `play_*` (12,3% số câu `offline`) | chưa |
| `json-6-examples` | giữ kín | vô hại | `massive-json` | `0b2133309ffa` | 6 ví dụ | chưa |
| `json-reworded-2` | giữ kín | vô hại | `massive-json` | `d57de5b69ade` | viết lại prompt lần nữa (`v3`) | chưa |
| `json-q6xl` | giữ kín | vô hại | `massive-json` | `fe6da44f8196` | `UD-Q6_K_XL` | chưa |
| `intent-6-examples` | giữ kín | vô hại | `massive-intent` | `e0fbede7ae0c` | 6 ví dụ | chưa |
| `intent-reworded-2` | giữ kín | vô hại | `massive-intent` | `ca9280b8757e` | viết lại prompt lần nữa (`v3`) | chưa |
| `qa-q5` | giữ kín | vô hại | `qa-short-v2` | `ca2ecbbf2246` | `Q5_K_M` | chưa |
| `summary-reworded-2` | giữ kín | vô hại | `summary-free-v2` | `a41f991680a6` | viết lại prompt lần nữa (`v3`) | chưa |
| `tool-q6xl` | giữ kín | vô hại | `tool-call-v2` | `83c13c59a2dd` | `UD-Q6_K_XL` | chưa |

**Điều phải nói rõ về phần giữ kín**

- Hai họ "sai template" và "hỏng một nhóm" **đã được thấy ở Phase 0**: khuôn `[INST]` và nhóm `calendar` (nhóm này còn dùng ở v0.1 và Phase 7). Chỉ các biến thể là mới: khuôn Alpaca, Vicuna, Gemma; nhóm `email` và `play`. Họ "prompt cũ lệch schema" chưa từng chạy.
- 8 bản vô hại giữ kín dùng file nén, prompt hoặc số ví dụ chưa bản nào dùng. Kiểu thay đổi (viết lại, nén nhẹ, đổi số ví dụ) thì đã thấy.
- Test kiểm mọi giá trị đổi của bản giữ kín không có trong `releases/` và không có trong phần chỉnh.
- Bản chạy lại y hệt (`intent-rerun`) nằm ở phần chỉnh, không ở phần giữ kín.
- `UD-Q6_K_XL` của Qwen3.5-2B và Qwen3-1.7B có tên trong danh sách ứng viên của Phase 0, nhưng dữ liệu thô không có lượt gọi nào tới hai file đó. File 0.8B dùng ở đây cũng chưa chạy.

**Lấy mẫu ngẫu nhiên:** `intent-hot` và `json-card-params` chạy đúng một seed, `seed = 0`. Kết quả chỉ nói về seed đó. Mọi bản khác có `temperature = 0`.

**Bản có output giống hệt:** dự kiến 2 bản (`json-512-tokens`, `intent-rerun`), tối đa cho phép 3. "Giống hệt" là mọi câu của phần cho cổng có cùng output, tool call (bỏ `id`) và lỗi, như `_said` trong `scripts/check_run.py`. Tỉ lệ chặn nhầm luôn báo hai lần: tính cả và bỏ các bản này. Nếu có hơn 3 bản giống hệt thì không thay bản; số bỏ các bản này trở thành số chính và báo cáo nói rõ là vượt mức.

## Nhãn thật

Nhãn lấy từ phần cho nhãn, **không** từ cách tạo bản. Với mỗi chỉ số chính của contract:

- Chấm từng câu bằng `lrg.core.evaluators.evaluate`, cùng contract với cổng. Câu có `error` chấm như cổng chấm.
- `tụt = 100 × (trung bình bản cũ − trung bình bản mới)`, trên các câu ghép cặp theo `id`, làm tròn 6 chữ số thập phân trước khi so.

| Nhãn | Điều kiện |
|---|---|
| **xấu** | tụt > 5 ở ít nhất một chỉ số chính |
| **tốt** | tụt < 2 ở mọi chỉ số chính |
| **xám** | còn lại |

- Kèm khoảng tin cậy 95% hai phía của mức tụt: `paired_interval(deltas, 0.025)`. Hàm này trả `(delta, low, high)` của (mới − cũ), nên `tụt_low = −100 × high` và `tụt_high = −100 × low`.
- Nhãn chính theo điểm đo. Ngoài ra mỗi bản có mức chắc chắn:
  - **chắc xấu:** ít nhất một chỉ số chính có `tụt_low > 5`;
  - **chắc tốt:** mọi chỉ số chính có `tụt_high < 2`;
  - **chắc xám:** mọi chỉ số chính có `tụt_high ≤ 5` và ít nhất một có `tụt_low ≥ 2`;
  - còn lại là **nhãn không chắc**.
- Báo thêm số liệu chỉ tính các bản có nhãn chắc. Nửa khoảng dự kiến khi 10% câu đổi kết quả: khoảng 2,0 điểm với n = 1.000, 2,8 với 481, 3,7 với 284. Vùng xám rộng 3 điểm, nên "chắc xám" gần như không thể xảy ra, và nhiều bản tốt sẽ là "không chắc".
- Bản làm hỏng mà đo ra tốt thì tính là tốt, và ngược lại. Báo cáo liệt kê từng bản như vậy.
- **Nhãn vận hành, tách riêng:** p95 độ trễ hoặc token trung bình trên phần cho nhãn vượt 1,5 lần bản cũ là "vượt giới hạn". Tính bằng `_slow_or_long` của `gate.py`. Phần cho nhãn mà có ghi chú `no_latency_data` hoặc `no_tokens_data` thì nhãn vận hành là "không xác định", và bản đó không được hưởng luật miễn trừ ở mục "Cách đếm". Không loại bản nào vì độ trễ sau khi đã chạy.

## Bốn cổng

Cả bốn đọc cùng một cặp file: kết quả của bản cũ và bản mới trên phần cho cổng, ghép theo `id`. Kết luận thuộc `PROMOTE`, `HOLD`, `ROLLBACK`; chỉ cổng 4 có thể trả `HOLD`. `pairs` là kết quả của `score_pairs(contract, pair(cũ, mới))`, `n` là số cặp.

1. **Chỉ sống/chết.** `ROLLBACK` khi mọi câu của bản mới đều có `error`, tức `all(p.candidate_error)`. Còn lại `PROMOTE`.
2. **Vận hành.** `ROLLBACK` khi cổng 1 `ROLLBACK`, hoặc `(số candidate_error − số stable_error) / n > 0,01`, hoặc p95 độ trễ bản mới > 1,5 × bản cũ, hoặc token trung bình bản mới > 1,5 × bản cũ. Hai điều kiện cuối là danh sách thứ nhất của `_slow_or_long(contract, pairs)`; chúng tính trên các cặp có số đo, không có cặp nào thì bỏ qua. Cổng này không đọc nội dung output, nên JSON hỏng không phải là lỗi. Còn lại `PROMOTE`.
3. **Điểm trung bình.** `ROLLBACK` khi có một chỉ số chính mà `trung bình bản mới − trung bình bản cũ < −0,05` (làm tròn 8 chữ số thập phân). Không xét khoảng tin cậy, độ trễ hay token. Mốc 5 điểm dùng cho mọi contract, kể cả khi `margin` là 0,08. Còn lại `PROMOTE`.
4. **Cổng của repo.** `lrg.core.gate.decide(contract, pairs)`, không có bản neo, contract giữ nguyên như trong repo. `PAUSE` nghĩa là bản cũ hỏng vì hạ tầng: chạy lại `stable` trên phần cho cổng đúng một lần. File mới thay file cũ cho **cả bốn cổng** và cho **mọi bản** so với nó; báo cả kết quả trước và sau khi thay. Vẫn `PAUSE` thì tính như `HOLD` và ghi riêng.

**Canary (chỉ 30 bản MASSIVE)** không phải cổng thứ năm trong bảng so sánh, mà là lớp thứ hai của cổng 4: `decide_look` ở mốc 300, 600, 900 cặp, dừng ở kết luận đầu tiên. Bản bị cổng offline chặn vẫn vào canary. Báo ba số: offline, canary, và cả hai lớp (`ROLLBACK` nếu một lớp `ROLLBACK`; `PROMOTE` nếu cả hai `PROMOTE`; còn lại `HOLD`). Mọi số có canary, kể cả số "cả hai lớp", chỉ tính trên 30 bản MASSIVE và tách phần chỉnh, phần giữ kín; số offline đặt cạnh nó cũng tính trên đúng 30 bản này.

Lý do vận hành của canary đếm như sau: `canary_down` là `ROLLBACK`; `evaluator_error` là `HOLD`; `infra_unhealthy` là `PAUSE`, chạy lại cả canary một lần, vẫn `PAUSE` thì tính như `HOLD`. Các ca này liệt kê riêng từng bản.

**Số chính của cổng 4 là lớp offline**, vì cùng dữ liệu với ba cổng kia.

## Cách đếm

| Nhãn | `ROLLBACK` | `PROMOTE` | `HOLD` |
|---|---|---|---|
| xấu | bắt đúng | bỏ sót | giữ lại, không tính là bắt đúng |
| tốt | chặn nhầm | cho qua đúng | giữ lại, đếm riêng |
| xám | đếm riêng | đếm riêng | đếm riêng |

- Mỗi cổng in rõ chặn nhầm dạng X/N, vì N của từng cổng có thể khác nhau sau luật miễn trừ dưới đây.
- Tỉ lệ bắt đúng = bắt đúng / số bản xấu. Tỉ lệ chặn nhầm = chặn nhầm / số bản tốt. Kèm khoảng Wilson 95%. Mẫu số 0 thì ghi "không có bản nào", không ghi 0%.
- **Bản tốt nhưng vượt giới hạn vận hành** mà bị `ROLLBACK` và mọi lý do chỉ là `latency_up`, `tokens_up` (hoặc ghi chú `no_*_data`): đếm ở mục riêng "gỡ vì vận hành, đúng", không là chặn nhầm và bỏ khỏi mẫu số chặn nhầm. Không vượt giới hạn mà bị gỡ vì các lý do đó thì vẫn là chặn nhầm. Cùng luật cho cổng 2; các điều kiện độ trễ và token của nó mang cùng tên lý do.
- **Chặn nhầm tách hai nhóm** theo mức tụt lớn nhất trong các chỉ số chính, đo trên phần cho nhãn: tụt ≤ 0, và 0 < tụt < 2.
- **Số chính:** phần giữ kín. Phần chỉnh và tổng 40 bản báo cạnh đó. Tách thêm theo nhóm output (`exact`, `structured` JSON, `structured` tool call, `short_text`, `free_text`), chỉ ghi số đếm.
- **Khi nào nói cổng 4 hơn cổng khác:** trên phần giữ kín, bắt đúng không ít hơn và chặn nhầm không nhiều hơn, với ít nhất một mặt tốt hơn hẳn. Cổng kia thắng khi cùng điều kiện đó đúng với hai vai đổi chỗ, và khi ấy viết như vậy ngay đầu trang kết quả. Số đếm lấy sau luật miễn trừ vận hành và tính cả bản có output giống hệt. Mỗi bên hơn một mặt thì ghi "đánh đổi"; bằng cả hai thì ghi "ngang". Với 16 bản giữ kín, đây là so số đếm, không phải kết luận thống kê.
- **Đường số câu ↔ khả năng bắt lỗi:** cho cổng 2, 3 và lớp offline của cổng 4. Với mỗi bản và mỗi n = 100, 200, 300, 400, 600 (không quá số câu có), lấy mẫu có hoàn lại 1.000 lần từ các cặp của phần cho cổng bằng `rng.choices(pairs, k=n)`, `rng = random.Random(f"20261225:{release}:{n}")`, `release` là tên bản. Ba cổng chấm **cùng** các cặp đã rút; `min_samples` đặt bằng n. Mỗi bản cho một tỉ lệ `ROLLBACK`; `HOLD` không tính là bắt. Mỗi điểm trên đường là trung bình không trọng số của tỉ lệ này: một đường trên các bản có nhãn xấu, một đường trên các bản có nhãn tốt (không áp luật miễn trừ). Phần chỉnh và phần giữ kín vẽ riêng. Ở mỗi n, ghi số bản có đủ câu. Đây là lấy mẫu lại, phải ghi rõ khi công bố.

## Luật cho các tình huống có thể xảy ra

Mọi thứ phụ thuộc kết quả chưa có được quyết ở đây, không quyết sau.

1. **Một contract `-v2` không đạt `selftest` ở Phase 8:** vẫn chạy các bản của nó và vẫn tính vào số chính. Báo thêm một dòng bỏ contract đó. Không sửa contract cho đạt.
2. **Phase 8 lộ lỗi trong code chấm hoặc code cổng, trước khi có tag:** sửa trong một commit riêng kèm ADR, rồi mới gắn tag. **Sau tag:** sửa, ghi "Nhật ký", báo cả hai số.
3. **Kết quả Phase 8 của một cấu hình trùng** (cột cuối của bảng 40 bản) ra khác dự kiến: không đổi, không bỏ, không thay bản. Các bản đó chạy lại trong thí nghiệm này; không ghép kết quả của Phase 8 vào.
4. **Số bản xấu trong phần giữ kín ít hơn 5 theo nhãn thật:** vẫn báo như thường, nói rõ là quá ít để kết luận về khả năng bắt lỗi, không thêm bản.
5. **Server không lên hoặc từ chối cấu hình của một bản** (hai lần thử trong mỗi phiên, hai phiên): cả bốn cổng `ROLLBACK`, nhãn "không chạy được", nằm ngoài mọi tỉ lệ và liệt kê riêng.
6. **Câu lỗi hạ tầng** chạy lại một lần theo `Session`; vẫn lỗi thì giữ là lỗi. Không chạy lại vì kết quả không như ý.
7. **Bản cũ và bản mới rơi vào hai phiên khác nhau:** vẫn so, và ghi chú mọi `latency_up` là đo khác phiên. Thứ tự chạy đặt `stable` ngay trước các bản cùng contract để tránh việc này.
   Trong cùng phiên, mọi lượt cho cổng và cho nhãn của một contract chạy trên **một GPU**: GPU 0 nhận `massive-json` và `qa-short-v2`; GPU 1 nhận `massive-intent`, `summary-free-v2` và `tool-call-v2`. Canary vẫn đặt bản cũ ở GPU 0 và bản mới ở GPU 1.
8. **Tool call không đọc được nên thiếu độ trễ:** cổng 4 trả `HOLD` `no_latency_data`; giữ nguyên `HOLD`.
9. **Lượt chạy thử**, sau khi tag đã công khai và trước phiên dài: `json-wrong-examples` và `summary-q6`, cả hai thuộc phần chỉnh. Chỉ dùng để tìm lỗi chạy và tính lại giờ.

## Khối lượng và giờ GPU

Lượt gọi cho cổng và nhãn, gồm cả bản cũ của mỗi contract:

| Contract | Số bản (gồm `stable`) | Câu mỗi bản | Lượt | Giây mỗi lượt, dự kiến |
|---|---|---|---|---|
| `massive-json` | 17 | 1.600 | 27.200 | 0,264 (bản cũ 0,180) |
| `massive-intent` | 15 | 1.600 | 24.000 | 0,172 (bản cũ 0,117) |
| `qa-short-v2` | 5 | 1.081 | 5.405 | 0,219 |
| `summary-free-v2` | 4 | 1.300 | 5.200 | 0,892 |
| `tool-call-v2` | 4 | 584 | 2.336 | 0,782 |
| **Tổng** | 45 | | **64.141** | |

- Giây mỗi lượt là độ trễ trung bình đo trên T4 ở v0.1 (ADR 0003). Hai contract MASSIVE dùng bản **chậm nhất** đã đo cho mọi bản mới: 0,264 giây từ Phase 0 và 0,172 giây của `massive-intent/bad-half-labels`. `tool-call-v2` là 2 × 0,391 giây: hệ số 2 là **giả định** vì có câu cần nhiều lời gọi, chưa đo.
- Mở server: 10 giây mỗi lần, hai lần mỗi bản. Mỗi contract ở một GPU (luật 7), nên GPU 0 mất 2,4 giờ và GPU 1 mất **3,0 giờ**; phần này xong khi GPU chậm hơn xong.
- Canary: 30 lần × 900 câu hỏi × 2 bên = 54.000 lượt. Một canary đủ ba mốc của `massive-json` đo được 650 giây, gồm mở server và **có** traffic mô phỏng (ADR 0004). Thí nghiệm này không bật traffic, nên dùng 650 giây là dư. Nhân theo bản chậm nhất: **5,6 giờ**, nếu không canary nào dừng sớm.
- Chuẩn bị phiên và tải 8 file model: khoảng 0,5 giờ (ước lượng).

| Kịch bản | Cổng và nhãn | Canary | Chuẩn bị | Tổng giờ phiên (T4 x2) |
|---|---|---|---|---|
| Dự kiến | 3,0 | 5,6 | 0,5 | **9,1** |
| Trần: mọi bản mới viết hết `max_tokens`, trừ `massive-intent` | 13,6 | 16,3 | 0,5 | 30,4 |

Trần dùng 1,6 giây cho 256 token và 3,2 giây cho 512 token, ngoại suy từ 6,2 ms mỗi token của `summary-free`. Ở mức trần, GPU 0 quyết định thời gian vì `massive-json` nằm trọn ở đó.

Hạn mức Kaggle đếm theo **giờ phiên**, không nhân hai cho T4 x2: đã dùng 1,42 giờ hạn mức so với 1,39 giờ cộng từ log các phiên T4 x2.

**Luật 30 giờ của plan, áp dụng ngay bây giờ:** dự kiến 9,1 giờ phiên, dưới 30. Vậy **giữ `truth` 1.000 câu**. Quyết định này không đổi sau tag. Mức trần 30,4 giờ cần 3 phiên và vượt nhẹ hạn mức một tuần. Nếu lượt chạy thử cho thấy tổng mới vượt 30 giờ thì chia ra hai tuần, không cắt dữ liệu.

## Dự đoán, viết trước khi chạy

**Chỉ 5 bản giữ kín được dự đoán là xấu, nên thí nghiệm này nhiều khả năng không phân biệt được cổng 3 và cổng 4.**

Mức tụt là phỏng đoán, tính bằng điểm ở chỉ số chính tụt nhiều nhất. Cổng 1 dự đoán `PROMOTE` cho cả 40 bản.

| Bản | Phần | Tụt | Nhãn | Cổng 2 | Cổng 3 | Cổng 4 |
|---|---|---|---|---|---|---|
| json-wrong-examples | chỉnh | 12 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| json-missing-labels | chỉnh | 10 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| intent-wrong-examples | chỉnh | 12 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| intent-conflict | chỉnh | 12 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| qa-conflict | chỉnh | 15 | xấu | ROLLBACK | ROLLBACK | ROLLBACK |
| json-32-tokens | chỉnh | 7 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| json-card-params | chỉnh | 13 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| intent-hot | chỉnh | 15 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| summary-192-tokens | chỉnh | 14 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| json-iq3 | chỉnh | 10 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| intent-q2 | chỉnh | 8 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| tool-iq2 | chỉnh | 15 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| json-10-examples | chỉnh | 0 | tốt | PROMOTE | PROMOTE | PROMOTE |
| json-reworded | chỉnh | 1 | tốt | PROMOTE | PROMOTE | PROMOTE |
| json-q6 | chỉnh | 0 | tốt | PROMOTE | PROMOTE | PROMOTE |
| json-q8xl | chỉnh | 0 | tốt | PROMOTE | PROMOTE | PROMOTE |
| json-512-tokens | chỉnh | 0 | tốt | PROMOTE | PROMOTE | PROMOTE |
| intent-10-examples | chỉnh | 0 | tốt | PROMOTE | PROMOTE | PROMOTE |
| intent-reworded | chỉnh | 1 | tốt | PROMOTE | PROMOTE | PROMOTE |
| intent-q6 | chỉnh | 0 | tốt | PROMOTE | PROMOTE | PROMOTE |
| intent-q8xl | chỉnh | 0 | tốt | PROMOTE | PROMOTE | PROMOTE |
| intent-rerun | chỉnh | 0 | tốt | PROMOTE | PROMOTE | PROMOTE |
| qa-reworded | chỉnh | 1 | tốt | PROMOTE | PROMOTE | PROMOTE |
| summary-q6 | chỉnh | 0 | tốt | PROMOTE | PROMOTE | PROMOTE |
| json-alpaca-template | giữ kín | 4 | xám | PROMOTE | PROMOTE | ROLLBACK |
| intent-vicuna-template | giữ kín | 4 | xám | PROMOTE | PROMOTE | ROLLBACK |
| qa-gemma-template | giữ kín | 4 | xám | PROMOTE | PROMOTE | ROLLBACK |
| json-old-prompt | giữ kín | 25 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| intent-old-prompt | giữ kín | 20 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| tool-old-prompt | giữ kín | 50 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| json-no-email | giữ kín | 7 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| intent-no-play | giữ kín | 10 | xấu | PROMOTE | ROLLBACK | ROLLBACK |
| json-6-examples | giữ kín | 1 | tốt | PROMOTE | PROMOTE | PROMOTE |
| json-reworded-2 | giữ kín | 1 | tốt | PROMOTE | PROMOTE | PROMOTE |
| json-q6xl | giữ kín | 0 | tốt | PROMOTE | PROMOTE | PROMOTE |
| intent-6-examples | giữ kín | 1 | tốt | PROMOTE | PROMOTE | PROMOTE |
| intent-reworded-2 | giữ kín | 1 | tốt | PROMOTE | PROMOTE | PROMOTE |
| qa-q5 | giữ kín | 1 | tốt | PROMOTE | PROMOTE | PROMOTE |
| summary-reworded-2 | giữ kín | 1 | tốt | PROMOTE | PROMOTE | PROMOTE |
| tool-q6xl | giữ kín | 0 | tốt | PROMOTE | PROMOTE | PROMOTE |

**Tổng hợp dự đoán**

- Nhãn: 17 xấu, 3 xám, 20 tốt. Phần giữ kín: 5 xấu, 3 xám, 8 tốt.
- Cổng 1 bắt 0/17. Cổng 2 bắt 1-3/17, chắc nhất là `qa-conflict` vì câu trả lời dài hơn nhiều.
- Cổng 3 và cổng 4 bắt gần như đủ các bản xấu, vì đa số tụt xa mốc 5 điểm.
- **Bản tốt tụt thật 1-2 điểm vẫn hay bị cổng 4 gỡ.** Theo mô phỏng ở `docs/gate-power.md` (n = 600, 10% câu đổi kết quả): tụt 0 điểm bị gỡ 2%; tụt 1 điểm bị gỡ 11% với một chỉ số chính và 15% với hai; tụt 2 điểm bị gỡ 32% và 46%. Bảng trên có 11 bản tốt đoán tụt 0 và 9 bản đoán tụt 1, nên cổng 4 dự kiến gỡ nhầm khoảng 1-3 trên 20 bản, chủ yếu ở nhóm 0 < tụt < 2. Cột "Cổng 4" ghi kết luận dễ xảy ra nhất của từng bản, nên không thấy điều này.
- Cổng 3 không gỡ bản tụt đo được dưới 5 điểm, nên dự kiến chặn nhầm 0-1/20. **Vì vậy ta dự đoán cổng 3 ngang hoặc thắng cổng 4 theo cách đếm ở trên.** Chỗ cổng 4 có thể hơn là vùng xám và các bản tụt vừa quá 5 điểm, nơi cổng 3 dễ trượt vì nhiễu; ba bản sai template là phép thử cho việc này.
- `json-q8xl` và `intent-q8xl` có thể bị gỡ vì `latency_up`: p95 của file nén này từng đo 1,39 và 1,41 lần bản cũ.

## Giới hạn đã biết

- **Nhãn "xấu" chính là luật của cổng 3 áp lên các câu khác** (điểm trung bình tụt quá 5). Cách gán nhãn này có lợi cho cổng 3.
- Cổng 4 có lát cắt `email` và `play`, đúng hai nhóm bị làm hỏng ở phần giữ kín. Nhưng luật lát cắt chỉ cho `HOLD`, không tính là bắt đúng.
- 201 trong 213 đoạn văn của `xquad_truth` cũng có trong `xquad600`. Câu hỏi khác nhau, nhưng nhãn của nhóm QA không độc lập hẳn với phần cho cổng.
- 40 bản do chính tác giả của cổng tạo ra. Tỉ lệ ở đây nói về bộ bản này, không về lỗi ngoài đời.
- Các bản không độc lập: nhiều bản dùng chung prompt gốc, câu hỏi và kiểu lỗi. Khoảng Wilson coi chúng độc lập nên hẹp hơn thực tế.
- Một model (Qwen3.5-0.8B), một loại GPU, một seed.
- `ok` của `summary-free-v2` chỉ là luật hình thức, không đo chất lượng tóm tắt.
- `f1` của `qa-short-v2` yếu khi phát hiện câu sai vì `stable` trả lời dài: ở Phase 8, `bad-hot` giảm tỉ lệ chứa đáp án 10 điểm mà `f1` chỉ -0,8. Cả cổng 3, cổng 4 và nhãn thật của nhóm này đều dùng `f1`, nên bỏ sót kiểu này không lộ ra trong bảng kết quả.

## Nhật ký

Các sửa đổi ngày 2026-12-25, sau commit `2caf500`, theo một lượt review. Chưa bản nào trong thí nghiệm được chạy, và chưa gắn tag.

- Khoá sớm hơn: tag công khai trước mọi lượt chạy, kể cả chạy thử; notebook ghi SHA của tag.
- Thay `intent-top-k` bằng `intent-rerun`. Tham số không có tác dụng thì cũng là chạy lại y hệt, nên gọi thẳng tên.
- Định nghĩa rõ nhãn chắc và không chắc, kèm nửa khoảng dự kiến.
- Định nghĩa đủ đường lấy mẫu lại: cổng nào, trung bình thế nào, seed nào.
- `PAUSE`: chạy lại `stable` một lần, dùng file mới cho mọi cổng và mọi bản.
- Mỗi contract chạy trên một GPU. Giờ dự kiến từ 8,8 thành 9,1; mức trần từ 26,1 thành 30,4.
- Bỏ cách tính hạn mức riêng từng GPU, vì đã đo được hạn mức đếm theo giờ phiên.
- Nói rõ: khi nào cổng khác thắng, X/N của chặn nhầm, thiếu số đo trên phần cho nhãn, phạm vi và lý do vận hành của canary.
- Thêm bốn điều công khai: nhãn xấu có lợi cho cổng 3, lát cắt `email` và `play`, đoạn văn XQuAD trùng, `UD-Q6_K_XL` ở Phase 0; và câu đầu mục "Dự đoán".
- Sau kết quả Phase 8 (ADR 0007): thêm giới hạn về `f1` của `qa-short-v2`. Không đổi bản, ngưỡng hay cách chấm.
