# Hệ thiết kế web demo: "Mực lấy dấu"

**Người chọn:** `opus`, theo uỷ quyền của người dùng (bản đầu 2026-12-25, thiết kế lại 2026-12-26 theo `docs/superpowers/plans/web-redesign.md`, nơi ghi cả nguồn nghiên cứu).
Code và file này mâu thuẫn thì sửa một trong hai, không để lệch.

## 1. Hướng đã chọn

Thợ cơ khí quét một lớp mực xanh đậm lên thép rồi vạch đường chuẩn và dung sai lên đó. Cổng này làm đúng việc ấy với một bản phát hành: có vạch 0, có mức cho phép, có số đo.

- **Một mảng màu mạnh, dùng một lần.** Màn 1 mở đầu bằng dải xanh mực tràn ngang, biểu đồ thật được vạch bằng nét sáng trên đó. Các trang còn lại nền thép trung tính; xanh mực chỉ ở liên kết, nút chính, mục đang chọn và dấu đo.
- **Archivo mở rộng** cho H1, H2 và từ kết luận; JetBrains Mono cho số và output.
- **Một chuyển động có nghĩa:** khoảng tin cậy được vạch ra từ chấm đo khi biểu đồ hiện. Ngoài ra chỉ có phản hồi thao tác.

Đã loại: nền tối kèm neon, nền kem với serif, giấy kẻ ô blueprint. Không gradient, kính mờ, bóng phát sáng, thẻ lồng thẻ, sọc màu cạnh trái, nhãn nhỏ trên tiêu đề, emoji, khung trình duyệt giả, số liệu không có trong bản ghi, lời quảng cáo.

## 2. Token

Nguồn là `web/src/tokens.css`; component chỉ dùng `var(--...)`. Ngoại lệ: `favicon.svg` và hai thẻ `theme-color` phải ghi màu trực tiếp.

```css
/* Hallmark · macrostructure: Workbench · theme: custom "mực lấy dấu" · accent: dye blue */
:root {
  color-scheme: light;
  --paper: #eff0f2;  --panel: #fcfcfd;  --well: #e3e5e9;
  --rule: #c9ccd3;   --rule-strong: #70757f;
  --ink: #16181d;    --muted: #50555f;
  --accent: #2c3da8; --tint: #dfe3f7;
  --promote: #006d5b; --hold: #806000; --rollback: #8f0f2f; --pause: #7a3b9a;
  --dye: #25338f;

  --font-ui: "Archivo Variable", system-ui, sans-serif;
  --font-data: "JetBrains Mono Variable", ui-monospace, monospace;

  --s1: 4px; --s2: 8px; --s3: 12px; --s4: 16px; --s6: 24px; --s8: 32px; --s12: 48px; --s16: 64px; --s24: 96px;
  --radius: 6px; --radius-lg: 10px;
  --ease-out: cubic-bezier(.16, 1, .3, 1);
  --t-fast: 120ms var(--ease-out);
  --t-base: 220ms var(--ease-out);
  --t-draw: 520ms var(--ease-out);
  --gutter: 16px;
}
@media (min-width: 1024px) {
  :root { --gutter: 32px; }
}
/* the two dark blocks must stay equal */
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    color-scheme: dark;
    --paper: #111317;  --panel: #1a1d22;  --well: #252930;
    --rule: #383d47;   --rule-strong: #7b828f;
    --ink: #e9ebef;    --muted: #a8aeb9;
    --accent: #aab6ff; --tint: #2a3052;
    --promote: #45cbb0; --hold: #f2cf63; --rollback: #ff7d7a; --pause: #d4a0f0;
    --dye: #232f80;
  }
}
:root[data-theme="dark"] {
  color-scheme: dark;
  --paper: #111317;  --panel: #1a1d22;  --well: #252930;
  --rule: #383d47;   --rule-strong: #7b828f;
  --ink: #e9ebef;    --muted: #a8aeb9;
  --accent: #aab6ff; --tint: #2a3052;
  --promote: #45cbb0; --hold: #f2cf63; --rollback: #ff7d7a; --pause: #d4a0f0;
  --dye: #232f80;
}
/* the opening band: it only overrides tokens, so no component needs to know what it sits on */
.dye {
  color-scheme: dark;
  --paper: var(--dye); --panel: var(--dye); --well: #1b2774; --tint: #3342a3;
  --rule: #4c5abb; --rule-strong: #8f9be8;
  --ink: #f4f5ff; --muted: #bcc5f2; --accent: #f4f5ff;
  --promote: #5fe0c4; --hold: #f2cf63; --rollback: #ff9d99; --pause: #dcb0f4;
  background: var(--dye); color: var(--ink);
}
```

- `paper` nền trang, `panel` vùng nội dung, `well` output và hover. `rule` chỉ ngăn cách; viền nút, ô nhập, vùng thả dùng `rule-strong`.
- `accent` cho liên kết, nút chính, dấu đo, focus. `tint` cho mục đang chọn, ghi chú, vùng trong mức cho phép.
- Bốn màu kết luận chỉ dùng cho kết luận. Màu dữ liệu (`accent`) tách khỏi màu trạng thái.
- `.dye` chỉ ghi đè token, nên component không cần biết mình nằm trên nền nào.

**Tương phản WCAG đã tính** (chữ cần 4,5; hình và viền cần 3). Giá trị thấp nhất trên `paper`, `panel`, `well`, `tint`:

| | ink | muted | rule-strong | accent | promote | hold | rollback | pause |
|---|---|---|---|---|---|---|---|---|
| Sáng | 13,93 | 5,87 | 3,63 | 7,04 | 4,93 | 4,59 | 7,23 | 5,64 |
| Tối | 10,71 | 5,73 | 3,31 | 6,60 | 6,34 | 8,45 | 5,15 | 6,14 |

- Trên `--dye` sáng / tối: ink 9,93 / 10,81; muted 6,37 / 6,93; rule-strong 4,12 / 4,48; promote 6,64 / 7,23; hold 7,12 / 7,76; rollback 5,41 / 5,89; pause 5,93 / 6,46.
- Mù màu (ΔE OKLab ×100, Machado): cặp yếu nhất là `PROMOTE` với `ROLLBACK` ở deutan, 7 (sáng) và 8 (tối). Vì vậy **không bao giờ** hiện màu kết luận mà thiếu hình và chữ.
- `rule` và ranh giới của `tint` thấp hơn 3:1, nên không được là dấu hiệu duy nhất.

## 3. Chữ

Hai font OFL tự host, đủ dấu tiếng Việt: `@fontsource-variable/archivo` (`wdth.css`: trục đậm và rộng) và `@fontsource-variable/jetbrains-mono` (`wght.css`). Màn 1 tải khoảng 274 KB font (đo 2026-12-26, bản build, Chromium); quá 300 KB thì quay lại `wght.css` và bỏ độ rộng. Không gọi CDN nào.

| Vai trò | Cỡ / dòng | Đậm, rộng |
|---|---|---|
| H1 màn 1 | `clamp(2.125rem, 1.3rem + 3.4vw, 4rem)` / 1.18 | 700, 112% |
| H1 trang khác | `clamp(1.875rem, 1.5rem + 1.6vw, 2.75rem)` / 1.2 | 700, 112% |
| H2 | 1.5rem / 1.3 | 700, 108% |
| H3 | 1.125rem / 1.4 | 650 |
| Từ kết luận lớn | 1.75rem / 1.2 | 750, 112% |
| Câu dẫn màn 1 | 1.125rem / 1.6, tối đa 62ch | 400 |
| Thân bài | 1rem / 1.6, tối đa 65ch | 400 |
| Chú thích | 0.875rem / 1.55 | 400 |
| Số, output, mã | data 0.875rem / 1.55, `tabular-nums` | 400 |
| Chữ trong biểu đồ | data 12px | 400 |

Không siết `letter-spacing` quá `-0.01em`. Tiêu đề không nghiêng, `text-wrap: balance`. Ô nhập chữ từ 16px. Không viết hoa toàn bộ trừ bốn từ kết luận.

**Số:** thang 0–1, 3 chữ số thập phân như `lrg gate`. Tiếng Việt dùng dấu phẩy, tiếng Anh dấu chấm (`Intl.NumberFormat`), dấu trừ là `−`. Chỉ câu dẫn màn 1 được đổi sang phần trăm.

## 4. Bố cục

`#root` không giới hạn bề rộng; `header`, `footer` canh bằng `padding-inline`. `main` là lưới có cột `page` (tối đa 1200px) và `full` cho `.dye`. `--gutter` 16px, từ 1024 là 32px. Không dùng `100vw`.

| | Dưới 720 | Từ 1024 |
|---|---|---|
| Đầu trang | hàng 1: dấu hiệu, tên, VI/EN, sáng/tối; hàng 2: năm tab | một hàng. Không dính khi cuộn |
| Màn 1 | một cột, hai nút xếp dọc | H1 cả hàng; giới thiệu 7/12, kết luận 5/12; biểu đồ cả hàng |
| Màn 2 | `<select>` chọn ca | danh sách 320px sticky; đầu ca hai cột |
| Canary | một cột | mỗi ca một vùng `panel`, đầu ca hai cột |
| Kết quả | hai ô `RateChart` xếp dọc | hai ô cạnh nhau (từ 720) |
| Tự thử | form rồi kết quả | hai cột; ô kết quả sticky khi đang trống |

Từ 720: câu sai và hai vùng thả chia hai cột, danh sách màn 1 hai cột, chân trang hai cột, cột tên của bảng kết quả cố định. Trang không tràn ngang từ 320px. Bo góc 6px (nút, ô), 10px (vùng). Độ nổi bằng độ sáng mặt và viền 1px; chỉ tooltip có bóng.

Tuyến: `#/`, `#/replay/<id>`, `#/canary`, `#/results`, `#/try`. `id` lạ thì hiện thông báo và liên kết về danh sách. Đổi tuyến thì đưa focus về H1.

## 5. Bốn kết luận (`VerdictBadge`)

Luôn gồm hình đặc 28px (20px trong danh sách), **từ tiếng Anh viết hoa giữ nguyên ở cả hai ngôn ngữ**, và câu giải thích ở bản lớn. Hình tô màu kết luận, nét bên trong màu `panel` dày 2.5; SVG có `aria-hidden="true"` vì chữ đã mang nghĩa. Mỗi trạng thái có đường viền ngoài khác nhau nên vẫn phân biệt được khi in đen trắng.

| | Hình | SVG, `viewBox="0 0 24 24"`: nền; nét |
|---|---|---|
| PROMOTE | tròn, dấu tích | `<circle cx="12" cy="12" r="10"/>`; `M7 12.5l3.4 3.4L17 9` |
| HOLD | vuông, gạch ngang | `<rect x="2.5" y="2.5" width="19" height="19"/>`; `M7 12h10` |
| ROLLBACK | bát giác, mũi tên lùi | `<path d="M8 2h8l6 6v8l-6 6H8l-6-6V8z"/>`; `M17 12H7.5M11.5 7.5L7 12l4.5 4.5` |
| PAUSE | thoi, hai vạch | `<path d="M12 1l11 11-11 11L1 12z"/>`; `M9.5 8.5v7M14.5 8.5v7` |

- Câu giải thích lấy nguyên văn `TEXT` trong `src/lrg/core/report.py`.
- Khi `forced-colors: active`: nền hình `CanvasText`, nét `Canvas`.
- Tám bản ghi không có ca `PAUSE`. Đặt chú giải đủ bốn trạng thái ở cuối màn 2, ghi "chưa có ca nào trong tám bản ghi này"; không dựng ca giả.
- Kết luận lạ: hiện nguyên chữ với hình của `HOLD`, không bao giờ dùng hình `PROMOTE`.

## 6. Biểu đồ khoảng tin cậy (`IntervalChart`)

SVG viết tay, không thư viện. Mỗi chỉ số một hàng: chấm là `delta`, thanh ngang là `low` đến `high`. Một loại dữ liệu nên không cần chú giải màu; khoảng và chấm màu `accent`, **không tô theo kết luận**.

| Phần | Quy cách |
|---|---|
| Khoảng | nét 4px `accent`, hai đầu có vạch đứng cao 12px |
| Chấm | bán kính 6, viền 2px màu `panel` |
| Vùng cho phép | nền `tint` từ `-margin` tới 0, chỉ qua các hàng chỉ số chính, vẽ trước lưới |
| Chuyển động | khoảng `scaleX(0 → 1)` từ chấm, 520ms, hàng sau trễ 60ms (tối đa 180ms) |
| Rê chuột, focus | nền hàng `ink` 6% |
| Vạch 0 | 1.5px liền, `ink`, suốt mọi hàng, nhãn "0 = bằng bản cũ" |
| Vạch `-margin` | 1.5px đứt `6 4`, `muted`, nhãn "mức cho phép −0,05"; **chỉ qua các hàng chỉ số chính** |
| Lưới | 1px liền `rule`, khoảng 4 vạch chia tròn số (bước 1, 2, 5 × 10ⁿ) |
| Hàng | từ 720px bề rộng biểu đồ: cao 48, tên trái 150px, số phải 280px. Hẹp hơn: cao 64, tên và số nằm trên thanh |
| Vạch khi hẹp | ngắt ở hai dòng chữ của mỗi hàng, chỉ hiện ở dải vẽ thanh, để không cắt qua số |
| Đầu biểu đồ | cao 44px; nhãn 0 và nhãn `-margin` ở hai dòng riêng. Vạch ở nửa phải thì chữ neo cuối, nửa trái thì neo đầu |
| Dưới trục | "← bản mới tệ hơn" bên trái |

- Nhãn vẽ sau các vạch và có viền chữ `stroke: var(--panel); stroke-width: 4; paint-order: stroke`, vì hai vạch gần nhau thì vạch này cắt qua nhãn kia. Đo bề rộng bằng `ResizeObserver` và vẽ theo pixel thật, không co chữ bằng `viewBox`.
- Miền trục: từ `min(low, -margin)` đến `max(high, 0)` của các hàng, nới 6% mỗi bên. Mỗi ca một thang; ghi "Thang đo riêng cho từng ca".
- **`no_error` không so với `margin`** nên không có vạch đứt. Tên hiện: "không lỗi" / "no error". Các tên chỉ số khác giữ nguyên mã, kèm giải thích ngắn.
- Lát cắt nằm trong `<details>`, là biểu đồ thứ hai có thang riêng, không vẽ `-margin`. `slices` rỗng thì ẩn cả khối.
- Mỗi hàng là vùng hover và focus (`tabindex="0"`), hiện tooltip đủ số, tên chỉ số và `n`. Tooltip dùng text node. Mọi số đã có sẵn trên hàng, và có bảng HTML trong `<details>` "Xem dạng bảng".
- SVG có `role="group"` và `aria-label` tóm tắt; mỗi hàng có `aria-label` đọc đủ số.

**Chú thích bắt buộc dưới biểu đồ.** Khoảng này là 90% (`alpha = 0,05` mỗi phía; tính từ `alpha` của contract). Để kết luận bản mới tệ hơn, cổng cần bằng chứng mạnh hơn hình vẽ vì có hiệu chỉnh khi xét nhiều chỉ số cùng lúc. Vì vậy **không tự suy kết luận từ hình**, luôn hiện `verdict.decision` và `verdict.reasons`. Hai ca dễ gây hiểu nhầm phải có câu riêng:

- `massive-json-wrong-template-100`: khoảng của `intent` nằm hẳn dưới 0 nhưng vẫn `HOLD`, vì 100 câu còn ít hơn 300 câu contract cần. Cùng bản này trên 600 câu là `ROLLBACK`.
- `massive-json-good-reworded`: lát `qa/intent` nằm hẳn dưới 0 nhưng vẫn `PROMOTE`, vì sau hiệu chỉnh nhiều lát cắt thì mức tụt chưa đủ rõ.

`margin`, `alpha`, `min_samples`, `primary` **không có trong bản ghi**. Lấy từ `contracts/<contract>.toml` bằng `?raw` (Task 5.3 cũng cần chuỗi này) và đọc các dòng ở đầu file; test đủ năm contract. Không chép số vào TypeScript. Khi chạy dev cần `server.fs.allow: [".."]`.

## 7. Các màn

**Màn 1, ca thật `massive-json-no-calendar`.** Mọi số đọc từ bản ghi.

- H1: "600 câu không lỗi. Vẫn bị chặn." / "600 rows, no errors. Still blocked."
- Câu đầu tiên dưới H1 nói sản phẩm là gì, vì người xem chỉ có 60 giây.
- Dẫn: "Mọi yêu cầu đều trả 200 OK, JSON đúng định dạng. Nhưng bản mới thiếu nhóm lịch trong schema: ý định của câu hỏi về lịch đúng 82% ở bản cũ, còn 0% ở bản mới." Có căn cứ: `no_error` = 1,0 ở cả hai bản, `calendar/intent` 0,822 → 0, 90 câu.
- Câu ví dụ là `failures[0]`: "có đúng là sinh nhật của hoa là vào tháng ba ngày một không", bản cũ `calendar_query`, bản mới `general_quirky`. Hiện nguyên output.
- Kết luận ghi "bản mới không được phát hành", không ghi là nó đã chạy thật rồi bị gỡ: đây là so sánh trên file. Hai nút: "Xem 8 bản phát hành", "Thử với file của bạn".
- Thứ tự: dải `.hero.dye` (H1, giới thiệu, kết luận, biểu đồ rộng, chú thích, dòng bản ghi); một câu sai; tám bản ghi (`CaseLinks`, từ `data/index.json`); lệnh chép nguyên từ README và liên kết tới màn kết quả. Ở 1440×900 thấy H1, kết luận và đủ ba hàng biểu đồ mà không cuộn.

**Màn 2, phát lại.** Thứ tự chi tiết: tên ca, kết luận, thay đổi (cột trái), dòng bản ghi và hai model (cột phải); lý do; biểu đồ; lát cắt; câu sai; nguồn và giấy phép.

- Dòng bản ghi luôn mở: "Bản ghi ngày 2026-12-24, không chạy trực tiếp. Kaggle, 2x Tesla T4, llama.cpp b13701. 600 câu. Bản cũ: `<file>`. Bản mới: `<file>`."
- Lý do: câu dễ hiểu trước, mã `worse:intent` ở sau bằng font data. Mã lạ thì hiện nguyên mã.
- Câu sai: tiêu đề "Câu bản mới kém hơn bản cũ", "hiện 3 trên `failures_total`", mở rộng thì "hiện 20 trên ..." (luôn là số câu đang thấy trên màn hình, có ca chỉ 14). Bản cũ cũng có thể chưa đúng hẳn, nên không gắn dấu tích cho bản cũ. Hiện 3 câu đầu, nút mở phần còn lại.
- `PROMOTE`: "Bản được phát hành vẫn kém hơn ở vài câu; cổng xét trên cả bộ." `summary-free`: "`failures_total` câu, không hiện vì giấy phép CC BY-NC-SA." `qa-short`: "F1 của bản cũ chỉ 0,37, nên ca này chỉ cho thấy mức tụt, không cho thấy model giỏi."

Chú giải bốn kết luận nằm cuối màn 2.

**Màn 3, tự thử.** Thứ tự: dạng output, file mẫu, câu riêng tư và hai vùng thả, định dạng file, nút chạy. Chọn dạng output, thả hai file, bấm "Kiểm định", đọc kết quả bằng đúng `VerdictBadge` và `IntervalChart` của màn 2.

- Câu "File được xử lý trong trình duyệt, không gửi đi đâu." đặt ngay trên hai vùng thả, cỡ thân bài. Giới hạn 10 MB và 20.000 dòng ghi trong vùng thả.
- "Dùng file mẫu" là nút phụ, cạnh nó ghi nguồn của mẫu.
- Đang tải hoặc đang chạy: một vạch chạy ở mép trên ô kết quả, kèm dòng trạng thái.

**Màn canary** (Task 9.4). Dữ liệu: `web/public/data/canary.json`, sinh bằng `scripts/export_canary.py` từ lượt chạy của ADR 0004. Luôn ghi ngày, phần cứng, số cặp câu và "traffic mô phỏng", trong khung `.note` ngay dưới câu dẫn. Không làm nút "phát".

- `WeightChart`: đường bậc thang 2px `accent`, tô nhạt bên dưới (`<polygon>`), vẽ một lần khi hiện (700ms), cho phần trăm traffic của bản mới, lưới ở đúng các mức 0/10/50/100, một chấm cho mỗi mốc. Hai ca dùng chung thang thời gian. Không tô theo kết luận; chữ kết luận ghi cạnh chấm.
- Mỗi chấm hover và focus được như hàng của `IntervalChart`. Bảng "Từng bước" luôn mở và là bản chữ của biểu đồ: lúc, việc, điểm cũ → mới, kết luận.
- Bộ điều khiển không ghi điểm ở mốc chưa kết luận, nên script tính lại từ câu trả lời đã ghi, và trang nói rõ điều đó.

**Màn kết quả** (Task 9.4). Đọc thẳng `docs/results.json` do `experiments/gate/analyze.py` ghi, lấy lúc build. Chưa có file thì chỉ ghi "Chưa có kết quả nào được công bố", không có số nào. Số bịa để test chỉ nằm ở `tests/fakes/fake-results.json`.

- Thứ tự: cảnh báo chạy thử hoặc thiếu dữ liệu; điều kiện đo; so với cổng của repo (cổng nào hơn cổng của repo thì nằm đầu); bảng phần giữ kín; các cách đếm khác; lớp canary; từng bản. `RateChart` (đứng ngay trên bảng phần giữ kín): hai ô "Bắt đúng / bản xấu" và "Chặn nhầm / bản tốt", mỗi cổng một dòng gồm khoảng Wilson 95% trên thang 0–100%, chấm và `k/n`. Bốn cổng cùng màu, không tô cổng của repo. `aria-hidden`, vì bảng ngay dưới đọc đủ số. Bảng từng bản hiện quyết định bằng `VerdictBadge` nhỏ.

## 8. Thành phần chung

| Thành phần | Quy cách |
|---|---|
| Nút | cao 44px, đệm ngang 16, bo 6, chữ 600. Chính: nền `accent`, chữ `panel`, hover pha `ink` (trong `.dye` đổi sang `muted`). Phụ: viền `rule-strong`, hover nền `well`. Nhấn: dịch 1px. Tắt: `disabled`, mờ 0.55, `cursor: not-allowed` |
| Focus | `outline: 2px solid var(--accent)`, cách 2px, hiện ngay |
| Liên kết | màu `accent`, gạch chân 1px, hover 2px |
| Tab | chữ `muted`; đang chọn: chữ `ink` đậm, gạch dưới `accent` |
| Danh sách ca | liên kết, cao ít nhất 44px, `aria-current="page"` thì nền `tint`, chữ đậm |
| `<details>` | mũi tên vẽ bằng `border`, quay 90° khi mở |
| Bảng | tiêu đề `muted`, hover dòng nền `well`; bảng kết quả cố định cột đầu từ 720 |
| Ghi chú `.note` | nền `tint`, bo góc, không sọc cạnh |
| Vùng thả | `<label>` bọc `<input type="file">`, viền đứt `rule-strong`, cao ít nhất 120px; kéo vào thì nền `well` |
| Khối output | `<pre>` nền `well`, `pre-wrap`, cao tối đa 320px, `tabindex="0"`. Chỉ dùng text node. `expected` không phải chuỗi thì in JSON một dòng |
| Lỗi | `role="alert"`, bắt đầu bằng "Lỗi:" / "Error:", viền 1px `ink`, có nút thử lại. Không dùng màu `ROLLBACK` |
| Đang tải | dòng chữ nêu đang làm gì, `aria-live="polite"`; không khung xương |

**Chuyển động:** mọi `transition` và `animation` nằm trong `@media (prefers-reduced-motion: no-preference)`; nền và màu 120ms, gạch chân và mũi tên 220ms, vạch khoảng 520ms, đường canary 700ms, vạch chờ 1,2s lặp. Chữ không mờ dần, số không đếm lên, không hiện dần khi cuộn.

**`forced-colors`:** hình kết luận dùng `CanvasText`/`Canvas`; khoảng, chấm, vạch dùng `CanvasText`; vùng cho phép bỏ nền, còn hai vạch.
