# Thiết kế lại web demo: "Mực lấy dấu"

**Mục tiêu:** web đẹp, có cá tính riêng, đọc được kết luận trong vài giây, và vẫn đúng luật "số liệu phải thật".
**Phạm vi:** chỉ `web/` và `docs/design-system.md`. Không đụng `src/lrg`, dữ liệu, ngưỡng, workflow. Không thêm dependency.
**Viết ngày:** 2026-12-26. Người viết đã đọc toàn bộ `web/src`, test, và chụp 5 trang của bản build có sẵn trong `web/dist` (1440 px nền sáng, 390 px nền tối). Chưa code, chưa chạy lại test.

## Cách chạy phase này bằng Sonnet

1. **Điều kiện:** nhánh `main` sạch, đã có `node`, `pnpm`, `uv`. Người dùng không phải chuẩn bị gì.
2. **Mở:** terminal ở `D:\fpt\intern\llm-release-guard`, chạy `claude`, rồi `/model sonnet`.
3. **Dán prompt:**

```text
Dùng skill superpowers:executing-plans để làm plan docs/superpowers/plans/web-redesign.md trên nhánh web-redesign (tạo từ main nếu chưa có).
Đọc CLAUDE.md, file plan, docs/design-system.md, web/src, web/e2e, web/index.html, web/vite.config.ts. Không cần đọc phần khác của repo.
Làm lần lượt từ task đầu tiên còn "- [ ]". Mỗi task: sửa code, chạy đúng mục "Kiểm", đạt thì đánh "- [x]" và commit một lần.
Giữ nguyên câu chữ và số liệu đang có, trừ các khoá i18n mà plan nêu. Không thêm dependency, không tải model, không chạy Docker.
Test đỏ thì dùng superpowers:systematic-debugging; chỉ sửa test ở những chỗ mục 9 cho phép.
Xong hết: push, mở PR, chờ CI xanh, cho một subagent review diff, rồi merge vào main theo docs/superpowers/plans/phases/00-shared.md. Dừng để hỏi nếu phải đổi hướng thiết kế hoặc có khả năng phát sinh phí.
```

4. **Bị ngắt:** mở lại và dán đúng prompt đó, nó chạy tiếp từ ô chưa đánh dấu. **Xong phase:** mở trang Pages, xem 5 trang ở hai nền.

## 1. Vấn đề của giao diện hiện tại

| # | Vấn đề | Chỗ |
|---|---|---|
| 1 | Không có màu nhận diện. Nền, ô, nút đều xám xanh nhạt; trang trông như bản nháp | `web/src/tokens.css:4-6`, `app.css:183-188` |
| 2 | Biểu đồ là hình chính nhưng nằm ở cột 7/12, rộng khoảng 635 px, nên luôn rơi vào kiểu hẹp (`wide = width >= 720`). Vạch 0 và vạch mức cho phép bị cắt vụn bởi ô che | `IntervalChart.tsx:83,155`, `app.css:576-580` |
| 3 | Vùng "trong mức cho phép" không được tô, người xem phải tự suy từ hai vạch | `IntervalChart.tsx:117-120` |
| 4 | Màn 1 hết ngay sau biểu đồ: không dẫn vào 8 ca, không cho biết cách dùng thật | `Home.tsx:20-51` |
| 5 | Màn 2: chú giải bốn kết luận chiếm chỗ đầu trang, ca đang xem bắt đầu ở khoảng 500 px, biểu đồ nằm dưới màn hình đầu | `Replay.tsx:18-26` |
| 6 | Đầu mỗi ca là các dòng chữ cùng cỡ; điều kiện đo và tên file lẫn vào thân bài | `Replay.tsx:89-104`, `Canary.tsx:32-39` |
| 7 | Màn kết quả chỉ có bảng và chữ, dài khoảng 3600 px; quyết định trong bảng là chữ trơn; cuộn ngang thì mất tên bản | `Results.tsx:175-207,217-260`, `app.css:418-431` |
| 8 | Màn tự thử là một cột form phẳng; file mẫu (cách thử nhanh nhất) nằm dưới cùng; ô kết quả trống chỉ có một dòng chữ | `TryPage.tsx:146-187,206` |
| 9 | H1 dòng cao 1.1: dấu ngã của "lỗi" gần chạm đuôi chữ "g" ở dòng trên | `app.css:38` |
| 10 | Chuyển động gần như không có, và thẻ thu gọn dùng mũi tên mặc định của trình duyệt | `app.css:118,173,223` |
| 11 | Người đã chọn nền khác với hệ thống có thể thấy nháy nền, vì chủ đề đặt trong module chạy sau CSS | `main.tsx:10-11` |
| 12 | Với mắt deutan, `HOLD` và `ROLLBACK` ở nền sáng gần như một màu (ΔE OKLab 1) | `tokens.css:7` |

Giữ lại vì đang tốt: hình và chữ của kết luận, bản chữ cho mọi biểu đồ, lỗi có `role="alert"`, focus về H1, CSP, không gọi host khác.

## 2. Nghiên cứu đã dùng

| Ý lấy vào thiết kế | Nguồn đã đọc |
|---|---|
| Giảm màu nhấn trong khung, chữ đậm hơn ở nền sáng và sáng hơn ở nền tối | [Linear, cách làm lại UI](https://linear.app/now/how-we-redesigned-the-linear-ui) |
| Điều hướng lùi lại, bớt đường kẻ và icon, xám ít bão hoà | [Linear, lần làm mới gần nhất](https://linear.app/now/behind-the-latest-design-refresh) |
| Không `transition: all`; chỉ `transform`/`opacity`; số thẳng cột; vùng chạm 44 px; `theme-color`; đặt nền cho `select` | [Vercel Web Interface Guidelines](https://vercel.com/design/guidelines) |
| Màu chia theo vai trò: nền, nền thành phần, viền, chữ | [Vercel Geist, màu](https://vercel.com/geist/colors) |
| Đi từ tổng quát tới chi tiết; biểu đồ phải giảm tải nhận thức | [Grafana, best practices](https://grafana.com/docs/grafana/latest/dashboards/build-dashboards/best-practices/) |
| So bản mới với bản nền; tóm tắt trước, từng câu sau | [Braintrust, compare experiments](https://docs.braintrust.dev/evaluate/compare-experiments), [Langfuse, compare experiments](https://langfuse.com/docs/evaluation/experiments/compare-experiments) |
| Trạng thái gồm hình, màu và chữ; vẫn phân biệt được khi in xám | [Carbon, status indicator](https://carbondesignsystem.com/patterns/status-indicator-pattern/) |
| Tránh dựa vào cặp đỏ và lục; màu dữ liệu tách khỏi màu trạng thái | [GitLab Pajamas, màu biểu đồ](https://design.gitlab.com/data-visualization/color) |
| Không chỉ dùng màu; hình cần tương phản 3:1 | [WCAG 1.4.1](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html), [WCAG 1.4.11](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html) |
| Cố định cột đầu, tô dòng khi rê chuột | [NN/g, data tables](https://www.nngroup.com/articles/data-tables/) |
| Chuyển động nằm trong `prefers-reduced-motion: no-preference`, tự dừng | [Chrome, motion](https://developer.chrome.com/docs/modern-web-guidance/guides/ui-behaviors/motion.md), [Primer, motion](https://primer.style/accessibility/design-guidance/motion-and-animation) |
| Dấu trên chữ hoa và dấu chồng cần khoảng dòng | [Vietnamese Typography](https://www.vietnamesetypography.com/design-challenges/) |
| Dưỡng "lọt / không lọt" chỉ trả lời đạt hay loại | [Wikipedia, go/no-go gauge](https://en.wikipedia.org/wiki/Go/no_go_gauge) |

Hình ảnh "mực lấy dấu" lấy từ kết quả tìm kiếm về layout fluid, chưa mở được trang gốc (403). Thời lượng chuyển động và font theo `hallmark` (`motion.md`) và file CSS của gói font đã cài; các trang Material 3 và Fontsource không cho số cần dùng.

## 3. Hướng: "Mực lấy dấu"

Thợ cơ khí quét một lớp mực xanh đậm lên thép rồi vạch đường chuẩn và dung sai lên đó để thấy rõ. Cổng này làm đúng việc ấy với một bản phát hành: có vạch 0, có mức cho phép, có số đo.

- **Một mảng màu mạnh, dùng một lần.** Màn 1 mở đầu bằng dải xanh mực tràn ngang; biểu đồ khoảng tin cậy thật được vạch bằng nét sáng trên dải đó. Các trang còn lại là nền thép trung tính, xanh mực chỉ ở liên kết, nút chính, mục đang chọn và dấu đo.
- **Chữ Archivo mở rộng** (trục `wdth` có sẵn trong gói đã cài) cho H1, H2 và từ kết luận; JetBrains Mono cho số và output.
- **Một chuyển động có nghĩa:** khoảng tin cậy được vạch ra từ chấm đo khi biểu đồ hiện lần đầu. Ngoài ra chỉ có phản hồi thao tác.

Loại: nền tối kèm màu neon (giống phần lớn trang AI), nền kem với serif (không hợp dụng cụ đo), giấy kẻ ô kiểu blueprint (trang trí). Không gradient, kính mờ, bóng phát sáng, thẻ lồng thẻ, sọc màu cạnh trái, nhãn nhỏ trên tiêu đề, khung trình duyệt giả.

Thay đổi so với `docs/design-system.md` cũ: có màu nhấn; biểu đồ có màu dữ liệu (không phải màu kết luận) và chuyển động một lần; màn kết quả có biểu đồ; chú giải kết luận chuyển xuống cuối màn 2. Task 8 cập nhật file đó.

## 4. Token

### Màu

| Token | Sáng | Tối | Dùng cho |
|---|---|---|---|
| `--paper` | `#eff0f2` | `#111317` | nền trang |
| `--panel` | `#fcfcfd` | `#1a1d22` | vùng nội dung |
| `--well` | `#e3e5e9` | `#252930` | output, hover |
| `--rule` | `#c9ccd3` | `#383d47` | ngăn cách |
| `--rule-strong` | `#70757f` | `#7b828f` | viền nút, ô nhập |
| `--ink` | `#16181d` | `#e9ebef` | chữ |
| `--muted` | `#50555f` | `#a8aeb9` | chữ phụ |
| `--accent` | `#2c3da8` | `#aab6ff` | liên kết, nút chính, dấu đo, focus |
| `--tint` | `#dfe3f7` | `#2a3052` | mục đang chọn, vùng trong mức cho phép |
| `--promote` | `#006d5b` | `#45cbb0` | chỉ cho kết luận |
| `--hold` | `#806000` | `#f2cf63` | chỉ cho kết luận |
| `--rollback` | `#8f0f2f` | `#ff7d7a` | chỉ cho kết luận |
| `--pause` | `#7a3b9a` | `#d4a0f0` | chỉ cho kết luận |
| `--dye` | `#25338f` | `#232f80` | nền dải mở đầu |

Trong `.dye` chỉ ghi đè token, nên component không phải biết mình nằm trên nền nào. Giá trị giống nhau ở cả hai chủ đề:

```css
.dye {
  color-scheme: dark;
  --paper: var(--dye); --panel: var(--dye); --well: #1b2774; --tint: #3342a3;
  --rule: #4c5abb; --rule-strong: #8f9be8;
  --ink: #f4f5ff; --muted: #bcc5f2; --accent: #f4f5ff;
  --promote: #5fe0c4; --hold: #f2cf63; --rollback: #ff9d99; --pause: #dcb0f4;
  background: var(--dye); color: var(--ink);
}
```

**Tương phản WCAG đã tính** (chữ cần 4,5; hình và viền cần 3):

| | paper | panel | well | tint |
|---|---|---|---|---|
| Sáng: ink | 15,57 | 17,32 | 14,08 | 13,93 |
| Sáng: muted | 6,56 | 7,30 | 5,93 | 5,87 |
| Sáng: rule-strong | 4,06 | 4,51 | 3,67 | 3,63 |
| Sáng: accent | 7,87 | 8,75 | 7,12 | 7,04 |
| Sáng: promote | 5,52 | 6,13 | 4,99 | 4,93 |
| Sáng: hold | 5,13 | 5,70 | 4,64 | 4,59 |
| Sáng: rollback | 8,09 | 8,99 | 7,31 | 7,23 |
| Sáng: pause | 6,31 | 7,01 | 5,70 | 5,64 |
| Tối: ink | 15,58 | 14,16 | 12,23 | 10,71 |
| Tối: muted | 8,34 | 7,58 | 6,55 | 5,73 |
| Tối: rule-strong | 4,81 | 4,37 | 3,78 | 3,31 |
| Tối: accent | 9,60 | 8,73 | 7,54 | 6,60 |
| Tối: promote | 9,23 | 8,39 | 7,25 | 6,34 |
| Tối: hold | 12,29 | 11,17 | 9,65 | 8,45 |
| Tối: rollback | 7,50 | 6,81 | 5,89 | 5,15 |
| Tối: pause | 8,93 | 8,12 | 7,01 | 6,14 |

- Trên `--dye` sáng / tối: ink 9,93 / 10,81; muted 6,37 / 6,93; rule-strong 4,12 / 4,48; promote 6,64 / 7,23; hold 7,12 / 7,76; rollback 5,41 / 5,89; pause 5,93 / 6,46. Nút chính trên dải (chữ `--dye`, nền `#f4f5ff`): 9,93.
- Chữ `--panel` trên nút `--accent`: 8,75 sáng, 8,73 tối.
- Mù màu, ΔE OKLab ×100 (ma trận Machado): `HOLD` với `ROLLBACK` ở deutan từ 1 lên 10 (sáng), 14 (tối). Cặp yếu nhất giữa bốn màu là 7 (sáng) và 8 (tối), đều là `PROMOTE` với `ROLLBACK` ở deutan. Vì vậy hình và chữ vẫn bắt buộc.
- `--rule` và ranh giới của `--tint` thấp hơn 3:1, nên không được là dấu hiệu duy nhất: vùng cho phép luôn có hai vạch và nhãn, mục đang chọn luôn có chữ đậm.

### Chữ

Đổi `@fontsource-variable/archivo/wght.css` thành `.../wdth.css` (cùng tên họ font, có cả trục đậm và rộng 62–125%, có subset tiếng Việt). Nặng thêm khoảng 76 KB cho Latin và tiếng Việt (90+34 KB thay cho 35+13 KB). JetBrains Mono giữ nguyên.

| Vai trò | Cỡ / dòng | Đậm, rộng |
|---|---|---|
| H1 màn 1 | `clamp(2.125rem, 1.3rem + 3.4vw, 4rem)` / 1.18 | 700, 112% |
| H1 trang khác | `clamp(1.875rem, 1.5rem + 1.6vw, 2.75rem)` / 1.2 | 700, 112% |
| H2 | 1.5rem / 1.3 | 700, 108% |
| H3 | 1.125rem / 1.4 | 650, 100% |
| Từ kết luận lớn | 1.75rem / 1.2 | 750, 112% |
| Câu dẫn đầu trang | 1.125rem / 1.6, tối đa 62ch | 400 |
| Thân bài | 1rem / 1.6, tối đa 65ch | 400 |
| Chú thích | 0.875rem / 1.55 | 400 |
| Số, output, mã | 0.875rem / 1.55, `tabular-nums` | 400 |
| Chữ trong biểu đồ | 12px | 400 |

Không siết `letter-spacing` quá `-0.01em`, vì dấu tiếng Việt dễ chạm nhau.

### Khoảng cách, bo góc, độ nổi

Giữ `--s1…--s16`; thêm `--s24: 96px`. `--radius: 6px` (nút, ô nhập, ô output), `--radius-lg: 10px` (vùng nội dung). Độ nổi bằng độ sáng của mặt (`paper` → `panel`) và viền 1px `rule`; chỉ tooltip có bóng `0 4px 16px rgb(0 0 0 / .18)`.

### Chuyển động

```css
--ease-out: cubic-bezier(.16, 1, .3, 1);
--t-fast: 120ms var(--ease-out);   /* nền, màu, nhấn nút */
--t-base: 220ms var(--ease-out);   /* gạch chân tab, mũi tên thẻ thu gọn */
--t-draw: 520ms var(--ease-out);   /* vạch khoảng tin cậy, một lần */
```

## 5. Bố cục từng trang

**Khung chung.** `#root` bỏ `max-width`; `header`, `footer` tự canh bằng `padding-inline: max(var(--gutter), (100% - 1200px) / 2)`. `main` là lưới có tên cột:

```css
main { grid-template-columns: [full-start] minmax(var(--gutter), 1fr) [page-start] minmax(0, 1200px) [page-end] minmax(var(--gutter), 1fr) [full-end]; column-gap: 0; }
main > * { grid-column: page; min-width: 0; }
main > .dye { grid-column: full; padding-inline: max(var(--gutter), (100% - 1200px) / 2); }
```

`--gutter` là 16px, từ 1024 là 32px. Không dùng `100vw`, vì nó gây cuộn ngang khi có thanh cuộn.

**Đầu trang.** Dấu hiệu mới 24px (ô vuông xanh mực, vạch 0, khoảng và chấm) cạnh tên. Tab: chữ `muted`, khi chọn thì chữ `ink` đậm và gạch chân `accent`; bỏ nền xám. Hai nút đổi thành kiểu phẳng, vẫn cao 44px và vẫn có chữ. Không dính khi cuộn, để không che focus.

**Màn 1.** Thứ tự:
1. Dải `.hero.dye`. Hàng một: H1 chạy hết bề ngang (một dòng ở 1440). Hàng hai: trái 7/12 là `home.what`, `home.lede` và hai nút; phải 5/12 là kết luận lớn và `home.verdict`. Hàng ba: `IntervalChart` rộng hết khung, nên dùng kiểu rộng và vạch liền từ trên xuống; dưới nó là chú thích và dòng bản ghi.
2. "Một câu trong số đó": hàng trên câu hỏi và mong đợi, hàng dưới bản cũ và bản mới cạnh nhau.
3. "Tám bản phát hành đã ghi lại": danh sách từ `data/index.json`, mỗi dòng là một liên kết tới `#/replay/<id>` gồm tên ca và `VerdictBadge`; hai cột từ 720. Không ghi tổng số viết tay.
4. "Chạy trên máy của bạn": lệnh ba dòng chép nguyên từ README, một câu nói nó in `ROLLBACK` và thoát với mã 1, ghi rõ file ví dụ là số bịa theo luật, liên kết repo. Cạnh đó là liên kết chữ tới màn kết quả với lời trung tính "Kết quả thí nghiệm so bốn cổng".

**Màn 2.** H1 và câu dẫn, rồi ngay tới danh sách ca và chi tiết. Danh sách: mục chọn nền `tint`, chữ đậm. Chi tiết: `.case-head` hai cột từ 1024 (trái: H2, kết luận, thay đổi; phải: dòng bản ghi và hai tên model); rồi lý do, ghi chú, biểu đồ, lát cắt, câu sai, nguồn. Chú giải bốn kết luận chuyển xuống cuối trang, vẫn đủ `PAUSE` và câu "Chưa có ca nào".

**Canary.** Dòng "mô phỏng" và "chạy một lần" đặt trong khung ghi chú ngay dưới câu dẫn. Mỗi ca là một vùng `panel`: đầu ca như màn 2, `WeightChart` có tô nhạt dưới đường, bảng từng bước, lý do, biểu đồ lần đo cuối. Không làm nút "phát", vì dễ bị hiểu là chạy trực tiếp.

**Kết quả.** Sau "So với cổng của repo" thêm `RateChart` từ đúng `main["held-out"]`: hai ô cạnh nhau "Bắt đúng / bản xấu" và "Chặn nhầm / bản tốt", mỗi cổng một dòng gồm tên, khoảng Wilson 95% trên thang 0–100%, chấm, và `k/n`. Bốn cổng cùng màu; không tô cổng của repo, vì ở phần giữ kín cổng điểm trung bình đang tốt hơn. Bảng gốc vẫn ở ngay dưới. Bảng từng bản: quyết định hiện bằng `VerdictBadge` nhỏ, cột tên cố định từ 720.

**Tự thử.** Trái: form trong `panel`, thứ tự dạng output → file mẫu → câu riêng tư và hai vùng thả → định dạng → nút chạy. Phải: kết quả, `position: sticky` chỉ khi đang trống. Ô trống: viền đứt, câu hiện có. Khi đang tải hoặc đang chạy: một vạch chạy ở mép trên ô kết quả, kèm dòng chữ trạng thái đã có.

**Chân trang.** Hai cột từ 720: nguồn dữ liệu; mã, font, Pyodide.

## 6. Thành phần

| Thành phần | Thay đổi |
|---|---|
| `IntervalChart` | Thêm `<rect class="tolerance">` từ `-margin` tới 0, chỉ qua các hàng chỉ số chính, vẽ trước lưới. Khoảng: nét 4px `accent`; chấm bán kính 6. Hàng rê chuột hoặc focus: `row-area` tô `ink` 6%. Giữ `.margin`, `.zero`, `.row`, `.tooltip`, cao hàng 48/64 và các ô che ở kiểu hẹp. Đặt `transform-origin` của khoảng tại chấm bằng thuộc tính `style` của React (CSP cho phép vì đi qua CSSOM) |
| `WeightChart` | Thêm vùng tô bằng `<polygon>`, không dùng `<path>`, vì test đọc `path` đầu tiên |
| `RateChart` (mới, trong `Results.tsx`) | SVG dùng toạ độ phần trăm, không cần đo bề rộng. `aria-hidden="true"`, vì bảng ngay dưới đọc đủ số. Khoảng `null` thì hiện `results.empty` |
| `CaseLinks` (mới, trong `Replay.tsx`) | Tách danh sách ca đang có để màn 1 dùng lại |
| `VerdictBadge` | Giữ hình và câu; chỉ đổi cỡ chữ và màu |
| Nút | Chính: nền `accent`, chữ `panel`; hover tối đi bằng `color-mix(in oklab, var(--accent) 88%, var(--ink))`; trong `.dye` hover đổi nền sang `--muted`. Phụ: viền `rule-strong`, hover nền `well`. Nhấn: `translateY(1px)`. Tắt: như cũ |
| Focus | `outline: 2px solid var(--accent)`, cách 2px, hiện ngay |
| Liên kết | màu `accent`, gạch chân 1px; hover dày 2px |
| `<details>` | mũi tên vẽ bằng CSS (`border`), quay 90° khi mở; bỏ mũi tên gốc cả ở WebKit |
| Bảng | tiêu đề `muted`, hover dòng nền `well`, cột tên `position: sticky; left: 0` với nền đặc từ 720 |
| Ghi chú `.note` | nền `tint`, chữ `ink`, bo góc; không sọc cạnh |

**Khoá i18n mới, thêm vào cả `vi.json` và `en.json`:** `home.cases`, `home.cli`, `home.cli.text`, `home.results`, `results.chart.note`. Không khoá nào chứa số đo. Các khoá cũ giữ nguyên.

## 7. Chuyển động

| Lúc | Cái gì | Thời lượng |
|---|---|---|
| Biểu đồ hiện lần đầu | khoảng `scaleX(0 → 1)` từ chấm, hàng sau trễ 60ms, tổng tối đa 700ms | `--t-draw` |
| Ca canary hiện | đường traffic vẽ một lần bằng `pathLength="1"` và `stroke-dashoffset` | 700ms |
| Tab, danh sách, nút, dòng bảng | nền, màu; gạch chân tab `scaleX` | `--t-fast`, `--t-base` |
| Mở `<details>` | mũi tên quay | `--t-base` |
| Đang tải hoặc chạy ở màn tự thử | vạch chạy, chỉ trong lúc chờ | 1,2s, lặp |

- Mọi `transition` và `animation` nằm trong `@media (prefers-reduced-motion: no-preference)`. Người tắt chuyển động thấy ngay trạng thái cuối, và chữ trạng thái vẫn nói đang chạy.
- Không cho chữ mờ dần: axe có thể đo tương phản giữa chừng, và chữ phải đọc được ngay.
- Không đếm số chạy lên, không hiện dần khi cuộn, không phát lại như đang chạy thật.

## 8. Điện thoại và tiếp cận

- 320, 375, 414, 768 px không tràn ngang. Dưới 720: một cột; hai nút của dải mở đầu xếp dọc và rộng hết khung; biểu đồ dùng kiểu hẹp; ô `RateChart` xếp dọc.
- Ô nhập, `select`, `textarea` chữ từ 16px để iOS không tự phóng to. Riêng `textarea` hiện là 14px.
- Vùng chạm 44px cho tab, nút, dòng danh sách, `summary`.
- `forced-colors: active`: giữ luật của kết luận; khoảng, chấm và vạch dùng `CanvasText`; vùng cho phép bỏ nền, còn hai vạch.
- Giữ: skip link, focus về H1, `aria-current`, `aria-label` của từng hàng, bảng chữ của biểu đồ, `lang` của câu dữ liệu.
- `theme-color` có hai thẻ theo `prefers-color-scheme`; người tự chọn nền khác hệ thống thì thanh trình duyệt vẫn theo hệ thống.

## 9. Test: phần giữ và phần được sửa

Phải qua nguyên vẹn: toàn bộ `web/src/web.test.tsx`, `web/e2e/try.spec.ts`, axe ở hai nền, 320px, một origin duy nhất, tắt chuyển động.

Được sửa đúng một chỗ: `web/e2e/replay.spec.ts:50`, đổi `main .verdict-word` thành `.hero .verdict-word`, vì màn 1 giờ còn danh sách tám ca nên có nhiều kết luận.

Selector mà test dựa vào, không đổi tên: `.skip`, `.tabs`, `.toggles button` (ngôn ngữ trước, nền sau), `.case`, `.case h2`, `.case-list`, `.chart`, `.row`, `.tooltip`, `.margin`, `.zero`, `.rollout`, `.reasons li`, `.failure`, `.drop`, `.result`, `.verdict-word`, `[data-decision]`. Màn 2 chỉ có một `select`; màn tự thử cũng vậy. `aria-live` chỉ ở dòng tải và dòng trạng thái.

## 10. Việc cần làm

Lệnh kiểm chung **(K)**: `pnpm -C web typecheck && pnpm -C web test && pnpm -C web build && pnpm -C web e2e`. `build` cần `uv`; không cần model hay Docker.

- [x] **Task 1. Token, font, khung.** `web/src/tokens.css`, `web/src/app.css`, `web/src/main.tsx`. Thêm token mục 4 (hai khối tối phải giống nhau), `.dye`, lưới `main`, cỡ chữ, nút, liên kết, focus, `details`, ghi chú. Sửa dòng đầu của `tokens.css` theo hướng mới. **Kiểm:** (K); chụp 5 trang ở 1440 sáng và 390 tối, không trang nào vỡ.
- [x] **Task 2. Nháy nền, dấu hiệu, đầu và chân trang.** `web/public/theme.js` (mới, đọc `localStorage.theme` trong `try`, chỉ nhận `light` hoặc `dark`), `web/index.html` (script thường trong `<head>`, trước CSS; hai thẻ `theme-color`), `web/src/main.tsx` (bỏ hai dòng cũ), `web/public/favicon.svg`, `web/src/App.tsx`. **Kiểm:** (K); trong `web/dist/index.html` script có tiền tố `/llm-release-guard/`; chọn nền tối trên hệ thống sáng rồi tải lại thì `data-theme` có trước khi React chạy; console không báo CSP.
- [x] **Task 3. Biểu đồ.** `web/src/IntervalChart.tsx`, `web/src/Canary.tsx` (`WeightChart`), `web/src/app.css`. Vùng cho phép, dấu đo màu `accent`, vùng tô, chuyển động. Thêm một unit test: `.tolerance` có cao bằng số chỉ số chính × cao hàng, và không có khi thiếu `margin`. **Kiểm:** (K), nhất là "draws the margin…", "draws the way back…" và "reduced motion…".
- [ ] **Task 4. Màn 1.** `web/src/Home.tsx`, `web/src/Replay.tsx` (tách `CaseLinks`), hai file i18n, `web/e2e/replay.spec.ts:50`. **Kiểm:** (K); ở 1440×900 thấy H1, kết luận và cả ba hàng của biểu đồ mà không cuộn; lệnh khớp từng chữ với `README.md`.
- [ ] **Task 5. Màn 2 và canary.** `web/src/Replay.tsx`, `web/src/Canary.tsx`, `web/src/app.css`. **Kiểm:** (K); mở ca `massive-json-wrong-template-100` và `summary-free-16-tokens` ở hai cỡ; chữ "mô phỏng" thấy được mà không cần mở thẻ nào.
- [ ] **Task 6. Màn kết quả.** `web/src/Results.tsx`, `web/src/app.css`, hai file i18n. `RateChart`, nhãn quyết định, cột cố định. Thêm một unit test: `RateChart` hiện đúng `k/n` của dữ liệu giả và không vỡ khi khoảng là `null`. **Kiểm:** (K); đối chiếu tám cặp `k/n` với bảng trong `README.md`.
- [ ] **Task 7. Màn tự thử.** `web/src/try/TryPage.tsx`, `web/src/app.css`. Đổi thứ tự, ô trống, vạch chờ. **Kiểm:** (K), nhất là `try.spec.ts` ở cả hai cỡ; bàn phím đi theo đúng thứ tự nhìn thấy.
- [ ] **Task 8. Rà và ghi lại.** `docs/design-system.md` viết lại theo mục 3–8. Chụp 5 trang × hai nền × 390 và 1440, xem từng ảnh; thử thêm 768 px, tiếng Anh, và `forced-colors`. Chạy `hallmark audit web/src` và sửa lỗi mức Critical, Major. Đo dung lượng font đã tải ở màn 1; quá 300 KB thì quay lại `wght.css` và bỏ độ rộng chữ. **Kiểm:** (K); `git diff --stat main` chỉ có `web/`, `docs/design-system.md` và file plan này.

## 11. Rủi ro và phần bỏ qua

- Chuyển động của biểu đồ có thể bị hiểu là đang đo trực tiếp. Giảm bằng cách chỉ vạch một lần dưới 0,7 giây, và dòng "không chạy trực tiếp" luôn hiện.
- Mảng xanh lớn là lựa chọn thẩm mỹ. Không thích thì đổi riêng `--dye` và `.dye`, các trang khác không ảnh hưởng.
- Bỏ qua, chưa cần: tô khác biệt từng ký tự giữa hai output, lọc và sắp xếp bảng 40 bản, chuyển cảnh giữa các trang, nút phát lại canary, ảnh `og:image`.
