# Hệ thiết kế web demo

**Người chọn:** `opus`, theo uỷ quyền của người dùng ngày 2026-12-25 (Task 5.1). Người dùng có thể đổi hướng sau khi xem.
**Dùng cho:** Task 5.2, 5.3, 5.4. Code và file này mâu thuẫn thì sửa một trong hai, không để lệch.

## 1. Hướng đã chọn

| Hướng | Hình dung | Kết quả |
|---|---|---|
| **A. Bàn đo** | Trang là một dụng cụ đo. Mọi ca đọc trên cùng một kiểu thước: vạch 0 và vạch mức cho phép. Nền xám thép nhạt, mực đen, chỉ kết luận mới có màu | **Chọn** |
| B. Phiếu kiểm định | Biên bản trên giấy: khung kẻ, con dấu kết luận, chữ serif | Loại: con dấu là trang trí, lấn át số liệu; bảng kẻ kín khó đọc ở 390 px |
| C. Dây chuyền | Sơ đồ ngang, bản phát hành chạy qua cổng rồi bị gạt ra | Loại: chuyển động khiến người xem tưởng đang chạy trực tiếp, trong khi dữ liệu là bản ghi; sơ đồ ngang không vừa điện thoại |

Lý do chọn A: khoảng tin cậy là bằng chứng của sản phẩm, nên nó làm hình chính của trang. Trang không màu thì màu kết luận nổi ngay trong vài giây đầu. Ba màn dùng chung một biểu đồ nên ít code nhất. Rủi ro: hơi khô. Bù bằng một câu sai cụ thể ngay màn 1.

Theo `hallmark`: thể loại modern-minimal, bố cục Workbench với dữ liệu thật thay cho ảnh chụp, theme riêng (nền sáng, chữ grotesk, không màu nhấn). Dòng đầu CSS: `/* Hallmark · macrostructure: Workbench · theme: custom "bàn đo" · accent: none */`.

## 2. Token

Đặt trong `web/src/tokens.css`. Component chỉ dùng `var(--...)`, không ghi màu hay font trực tiếp.

```css
:root {
  color-scheme: light;
  --paper: #eff5f5;  --panel: #fafcfc;  --well: #e1eaea;
  --rule: #c2cdcd;   --rule-strong: #748485;
  --ink: #121f23;    --muted: #4a5c5f;
  --promote: #146d34; --hold: #865901; --rollback: #b7191c; --pause: #30599d;

  --font-ui: "Archivo Variable", system-ui, sans-serif;
  --font-data: "JetBrains Mono Variable", ui-monospace, monospace;

  --s1: 4px; --s2: 8px; --s3: 12px; --s4: 16px; --s6: 24px; --s8: 32px; --s12: 48px; --s16: 64px;
  --radius: 4px;
  --t-fast: 120ms cubic-bezier(.2, 0, 0, 1);
}
/* lặp cùng khối dark cho @media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) } */
:root[data-theme="dark"] {
  color-scheme: dark;
  --paper: #0e1517;  --panel: #141e20;  --well: #1e292b;
  --rule: #334043;   --rule-strong: #6d7e81;
  --ink: #e5eded;    --muted: #a0aeb0;
  --promote: #67d283; --hold: #edb755; --rollback: #fa7d71; --pause: #89b7f3;
}
```

- `paper` nền trang, `panel` vùng nội dung, `well` ô chứa output và nền hover. `rule` chỉ để ngăn cách; viền của nút, ô nhập và vùng thả file dùng `rule-strong`.
- Không có màu nhấn. Nút chính: nền `ink`, chữ `panel`. Liên kết: chữ `ink`, gạch chân. Mục đang chọn: nền `well`, chữ đậm, gạch dưới 2px `ink`.
- Bốn màu kết luận chỉ dùng cho kết luận, không dùng cho chỉ số, liên kết hay lỗi form.

**Tương phản WCAG đã tính, giá trị thấp nhất trên cả ba nền** (chữ cần 4,5; viền và hình cần 3):

| | ink | muted | rule-strong | promote | hold | rollback | pause |
|---|---|---|---|---|---|---|---|
| Sáng | 13,77 | 5,74 | 3,19 | 5,25 | 4,98 | 5,41 | 5,64 |
| Tối | 12,55 | 6,52 | 3,52 | 7,90 | 8,18 | 5,85 | 7,20 |

Với người mù màu, đỏ và hổ phách ở nền sáng gần như trùng nhau (ΔE 0,8, deutan, đo bằng validator của `dataviz`). Vì vậy **không bao giờ** hiện màu kết luận mà thiếu hình và chữ.

## 3. Chữ

Hai font OFL, tự host qua npm, có đủ dấu tiếng Việt: `@fontsource-variable/archivo` và `@fontsource-variable/jetbrains-mono` (5.3.1). Chỉ `import ".../wght.css"`; trình duyệt tự chọn subset. Bốn file cần cho VI/EN nặng khoảng 96 KB. Không gọi Google Fonts hay CDN nào.

| Vai trò | Font | Cỡ / dòng | Đậm |
|---|---|---|---|
| H1 | ui | `clamp(2rem, 1.4rem + 2.6vw, 3.5rem)` / 1.1 | 700 |
| H2 | ui | 1.5rem / 1.25 | 700 |
| H3, tên ca | ui | 1.125rem / 1.35 | 600 |
| Thân bài | ui | 1rem / 1.6, tối đa 65ch | 400 |
| Chú thích, nguồn | ui | 0.875rem / 1.5 | 400 |
| Số đo, output, tên chỉ số, tên file | data | 0.875rem / 1.55 | 400 |
| Chữ trong biểu đồ | data | 12px | 400 |

Tiêu đề không nghiêng, `text-wrap: balance`, `overflow-wrap: anywhere`. Không viết hoa toàn bộ trừ bốn từ kết luận. Không đánh số mục hay đặt nhãn nhỏ trên tiêu đề.

**Số:** thang 0–1, 3 chữ số thập phân như `lrg gate`: `0,803 → 0,687`, `−0,117 [−0,140; −0,094]`. Tiếng Việt dùng dấu phẩy, tiếng Anh dùng dấu chấm (`Intl.NumberFormat`), dấu trừ là `−`. Chỉ câu dẫn ở màn 1 được đổi sang phần trăm.

## 4. Bố cục

| | 390 px (dưới 720) | 1440 px (từ 1024) |
|---|---|---|
| Khung | lề 16px, một cột | rộng tối đa 1200px, giữa trang, lề 32px |
| Đầu trang | hàng 1: tên và nút VI/EN, sáng/tối; hàng 2: năm tab, xuống dòng khi quá hẹp | một hàng: tên, năm tab, hai nút |
| Màn 1 | H1, kết luận, câu ví dụ, biểu đồ, nút | trái 5/12: H1, kết luận, nút; phải 7/12: câu ví dụ, biểu đồ |
| Màn 2 | `<select>` chọn ca ở trên, chi tiết ở dưới | danh sách 8 ca 320px bên trái (sticky), chi tiết bên phải |
| Câu sai | xếp dọc: câu hỏi, mong đợi, bản cũ, bản mới | câu hỏi và mong đợi ở trên; bản cũ và bản mới hai cột bằng nhau |
| Màn 3 | các bước xếp dọc | trái: contract và hai vùng thả; phải: kết quả |

Từ 720 đến 1023 dùng bố cục một cột, câu sai và hai vùng thả đã chia hai cột. Cột lưới luôn là `minmax(0, 1fr)`. Trang không tràn ngang từ 320px. Khoảng cách: trong nhóm 8–12, giữa nhóm 24, giữa phần 48 (điện thoại) hoặc 64. Các phần ngăn bằng một đường `rule`; không lồng thẻ trong thẻ, không bóng đổ, không sọc màu cạnh trái.

Tuyến: `#/`, `#/replay/<id>`, `#/canary`, `#/results`, `#/try`. `id` lạ thì hiện thông báo và liên kết về danh sách. Đổi tuyến thì đưa focus về H1. Chân trang hai dòng: nguồn và giấy phép dữ liệu, liên kết repo.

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
- Tám bản ghi không có ca `PAUSE`. Đặt chú giải đủ bốn trạng thái ở đầu màn 2, ghi "chưa có ca nào trong tám bản ghi này"; không dựng ca giả.
- Kết luận lạ: hiện nguyên chữ với hình của `HOLD`, không bao giờ dùng hình `PROMOTE`.

## 6. Biểu đồ khoảng tin cậy (`IntervalChart`)

SVG viết tay, không thư viện. Mỗi chỉ số một hàng: chấm là `delta`, thanh ngang là `low` đến `high`. Một loại dữ liệu nên không cần chú giải màu; tất cả màu `ink`, **không tô theo kết luận**.

| Phần | Quy cách |
|---|---|
| Khoảng | nét 2px `ink`, hai đầu có vạch đứng cao 10px |
| Chấm | bán kính 5, viền 2px màu `panel` |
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

**Màn 2, phát lại.** Thứ tự chi tiết: tên ca và kết luận; thay đổi; dòng bản ghi; lý do; biểu đồ; lát cắt; câu sai; nguồn và giấy phép.

- Dòng bản ghi luôn mở: "Bản ghi ngày 2026-12-24, không chạy trực tiếp. Kaggle, 2x Tesla T4, llama.cpp b13701. 600 câu. Bản cũ: `<file>`. Bản mới: `<file>`."
- Lý do: câu dễ hiểu trước, mã `worse:intent` ở sau bằng font data. Mã lạ thì hiện nguyên mã.
- Câu sai: tiêu đề "Câu bản mới kém hơn bản cũ", "hiện 3 trên `failures_total`", mở rộng thì "hiện 20 trên ..." (luôn là số câu đang thấy trên màn hình, có ca chỉ 14). Bản cũ cũng có thể chưa đúng hẳn, nên không gắn dấu tích cho bản cũ. Hiện 3 câu đầu, nút mở phần còn lại.
- `PROMOTE`: "Bản được phát hành vẫn kém hơn ở vài câu; cổng xét trên cả bộ." `summary-free`: "`failures_total` câu, không hiện vì giấy phép CC BY-NC-SA." `qa-short`: "F1 của bản cũ chỉ 0,37, nên ca này chỉ cho thấy mức tụt, không cho thấy model giỏi."

**Màn 3, tự thử.** Chọn dạng output, thả hai file, bấm "Kiểm định", đọc kết quả bằng đúng `VerdictBadge` và `IntervalChart` của màn 2.

- Câu "File được xử lý trong trình duyệt, không gửi đi đâu." đặt ngay trên hai vùng thả, cỡ thân bài. Giới hạn 10 MB và 20.000 dòng ghi trong vùng thả.
- "Dùng file mẫu" là nút phụ, cạnh nó ghi nguồn của mẫu.

**Màn canary** (Task 9.4). Dữ liệu: `web/public/data/canary.json`, sinh bằng `scripts/export_canary.py` từ lượt chạy của ADR 0004. Luôn ghi ngày, phần cứng, số cặp câu và "traffic mô phỏng".

- `WeightChart`: đường bậc thang 2px `ink` cho phần trăm traffic của bản mới, lưới ở đúng các mức 0/10/50/100, một chấm cho mỗi mốc. Hai ca dùng chung thang thời gian. Không tô theo kết luận; chữ kết luận ghi cạnh chấm.
- Mỗi chấm hover và focus được như hàng của `IntervalChart`. Bảng "Từng bước" luôn mở và là bản chữ của biểu đồ: lúc, việc, điểm cũ → mới, kết luận.
- Bộ điều khiển không ghi điểm ở mốc chưa kết luận, nên script tính lại từ câu trả lời đã ghi, và trang nói rõ điều đó.

**Màn kết quả** (Task 9.4). Đọc thẳng `docs/results.json` do `experiments/gate/analyze.py` ghi, lấy lúc build. Chưa có file thì chỉ ghi "Chưa có kết quả nào được công bố", không có số nào. Số bịa để test chỉ nằm ở `tests/fakes/fake-results.json`.

- Thứ tự: cảnh báo chạy thử hoặc thiếu dữ liệu; điều kiện đo; so với cổng của repo (cổng nào hơn cổng của repo thì nằm đầu); bảng phần giữ kín; các cách đếm khác; lớp canary; từng bản. Chỉ có bảng, không vẽ biểu đồ.

## 8. Thành phần chung

| Thành phần | Quy cách |
|---|---|
| Nút | cao 44px, đệm ngang 16, bo 4, chữ 600, không xuống dòng. Phụ: nền trong, viền 1px `rule-strong`. Hover: phụ đổi nền `well`, chính gạch chân. Nhấn: dịch xuống 1px. Tắt: `disabled`, mờ 0.55, `cursor: not-allowed` |
| Focus | `outline: 2px solid var(--ink); outline-offset: 2px`, hiện ngay, không chuyển động |
| Tab, danh sách ca | là liên kết, `aria-current="page"`; mục cao ít nhất 44px, gồm hình kết luận, tên ca, chữ kết luận |
| Vùng thả | `<label>` bọc `<input type="file">` (bàn phím dùng được), viền 1px đứt `rule-strong`, cao ít nhất 120px; kéo vào thì nền `well`; xong thì hiện tên file và số dòng |
| Khối output | `<pre>` nền `well`, đệm 12, `white-space: pre-wrap; overflow-wrap: anywhere`; cao tối đa 320px, cuộn được và có `tabindex="0"`. Chỉ dùng text node. `expected` không phải chuỗi thì in JSON trên một dòng, để so được với output bên cạnh |
| Lỗi | `role="alert"`, bắt đầu bằng chữ "Lỗi:" / "Error:", viền 1px `ink`, nêu số dòng và cách sửa, nút thử lại. Không dùng màu `ROLLBACK` |
| Đang tải | dòng chữ nêu đang làm gì, `aria-live="polite"`; không khung xương nhấp nháy |

Chuyển động: chỉ `background-color` và `transform` với `--t-fast`. `prefers-reduced-motion: reduce` thì tắt hết. Biểu đồ không chạy hiệu ứng khi hiện.

Không dùng: gradient, kính mờ, bóng đổ, emoji, khung trình duyệt giả, số liệu không có trong bản ghi, lời quảng cáo.
