# Câu hỏi gửi BA (≥ 5)

Mỗi câu có: bối cảnh (tôi đã thấy gì khi bấm thử trên Odoo gốc), câu hỏi, và nếu không hỏi thì code sai ở đâu.

## 1. Trả hàng trước khi xuất hoá đơn thì xử lý thế nào?

- **Bối cảnh:** Đơn S00003 đã giao nhưng chưa xuất hoá đơn. Khi trả hàng, `qty_delivered` giảm nên hoá đơn tạo sau đó chỉ tính số lượng ròng. Odoo không tạo hoá đơn giảm nào cả.
- **Câu hỏi:** Với đơn chưa xuất hoá đơn, yêu cầu trả hàng có được `done` khi `credit_note_id` trống không? Hay quy trình này chỉ áp dụng cho đơn đã xuất hoá đơn?
- **Không hỏi thì code sai ở đâu:** Nếu code chặn `done` khi chưa có hoá đơn giảm paid, yêu cầu loại này kẹt vĩnh viễn ở `received`.
- **Đề xuất xử lý (chờ BA xác nhận):** cho tạo yêu cầu và đi hết các bước, nhưng bỏ bước hoá đơn giảm.
  - Odoo tự trừ `qty_delivered` nên hoá đơn tạo sau chỉ tính số ròng. Không có hoá đơn gốc thì không có gì để giảm.
  - Code: ở `action_done`, nếu các dòng của yêu cầu chưa có hoá đơn đã vào sổ thì bỏ qua kiểm tra hoá đơn giảm.
  - Sơ đồ: nhánh "Chưa xuất" của cổng hoá đơn đi thẳng tới Hoàn tất.

## 2. Kho nhận thiếu hàng (backorder / No Backorder) thì chuyển `received` khi nào và hoàn tiền theo số nào?

- **Bối cảnh:** Quản lý duyệt trả 4 nhưng Kho chỉ nhận 3.
  - Chọn Create Backorder: phiếu gốc giữ số đã nhận, còn lại sang phiếu mới.
  - Chọn No Backorder: không có phiếu mới, SO còn cảnh báo Exception.
- **Câu hỏi:**
  - (a) Nhận thiếu thì yêu cầu chuyển `received` ngay hay chờ nhận đủ?
  - (b) Phần thiếu xử lý ra sao: tạo backorder, bỏ qua, hay phải duyệt lại?
  - (c) Hoàn tiền theo số Kho **thực nhận** hay số Quản lý **đã duyệt**?
- **Không hỏi thì code sai ở đâu:**
  - Hàm `_action_done` có thể chuyển `received` quá sớm khi mới nhận một phần.
  - Hoá đơn giảm có thể hoàn nhiều hơn số hàng thực nhận.
- **Đề xuất xử lý (chờ BA xác nhận):**
  - (a) Chỉ sang `received` khi không còn phiếu nhập trả nào đang mở (mọi phiếu của yêu cầu đã done hoặc cancel). Create Backorder thì yêu cầu ở lại `approved` tới khi phiếu backorder xong. No Backorder thì sang `received` ngay.
  - (b) Kho tự chọn Backorder hay không và ghi lý do trên chatter. Chênh lệch giữa số duyệt và số nhận được báo cho Quản lý (xem câu 3).
  - (c) Hoàn theo số thực nhận. Khớp với Odoo vì hoá đơn giảm tự tính theo `qty_delivered`.
  - Code: trong `_action_done`, sau `super()`, kiểm tất cả `picking_ids`. Phiếu backorder do Odoo tạo bằng copy, nên `return_request_id` phải có `copy=True` để phiếu mới vẫn gắn về yêu cầu.
  - Lý do: kế toán chỉ lập hoá đơn giảm một lần, không phải theo dõi nhiều đợt.

## 3. Số lượng đã duyệt lưu ở đâu?

- **Bối cảnh:** Khi có backorder, Odoo ghi lại phiếu gốc với demand bằng số đã nhận. Con số "Quản lý đã duyệt" không còn trên phiếu kho.
- **Câu hỏi:** Có cần lưu số lượng đã duyệt trên dòng của yêu cầu để đối chiếu với số thực nhận không?
- **Không hỏi thì code sai ở đâu:** Sau này không thể kiểm tra Kho có nhận đúng số đã duyệt, và không báo được chênh lệch.
- **Đề xuất xử lý:** không cần field mới cho số đã duyệt, chỉ thêm số thực nhận.
  - Dòng chỉ sửa được ở `draft`, nên `qty` trên dòng chính là số đã duyệt. Bị từ chối rồi gửi lại thì được duyệt lại số mới.
  - Code: thêm `qty_received` (tính từ các move đã done của các phiếu) và `qty_diff = qty - qty_received`. Hiện chênh lệch trên form và chatter.

## 4. Ai được huỷ yêu cầu ở từng trạng thái, và huỷ ở `approved` thì phiếu nhập trả xử lý ra sao?

- **Bối cảnh:** Tài liệu cho huỷ ở `draft`, `to_approve` và `approved`. Bị từ chối (`rejected`) thì CSKH chọn sửa lại hoặc huỷ.
- **Câu hỏi:**
  - Mỗi trạng thái do vai trò nào được huỷ?
  - Huỷ ở `approved` khi phiếu nhập trả đã tạo thì có huỷ luôn phiếu đó không?
  - Nếu phiếu đã Validate (kho đã nhận) thì cấm huỷ đúng không?
- **Không hỏi thì code sai ở đâu:** Phiếu nhập trả mồ côi vẫn ở trạng thái chờ, Kho vẫn nhận hàng của yêu cầu đã huỷ. Hoặc huỷ nhầm khi hàng đã vào kho nên tồn kho lệch.
- **Đề xuất xử lý (chờ BA xác nhận):**

  | Trạng thái | Ai được huỷ |
  |---|---|
  | `draft` | Người tạo hoặc Return Manager |
  | `to_approve` | Người tạo (rút lại) hoặc Return Manager |
  | `approved` | Return Manager |
  | `rejected` | CSKH |
  | `received`, `done` | Không ai |

  - Ở `approved`: phiếu chưa Validate thì huỷ luôn phiếu trong cùng giao dịch. Phiếu đã Validate thì chặn huỷ.
  - Code: kiểm và huỷ phiếu trước, đổi trạng thái sau. Kiểm trong Python, không chỉ ẩn nút.

## 5. Hoá đơn giảm thế nào thì coi là đã hoàn tất: In Payment có được không?

- **Bối cảnh:** `payment_state` có paid, in_payment, partial, not_paid.
  - Đã quan sát: cấn trừ vào hoá đơn gốc thì hoá đơn giảm hiện Paid dù không có tiền ra.
  - Chưa quan sát nhưng cần hỏi: khi Register Payment có thể ở In Payment tới lúc đối chiếu sao kê ngân hàng.
- **Câu hỏi:** Điều kiện `done` là chính xác `paid` hay chấp nhận `in_payment`? Hoàn một phần (`partial`) thì tính sao?
- **Không hỏi thì code sai ở đâu:** Kiểm `== 'paid'` thì yêu cầu kẹt ở `received` chờ đối chiếu ngân hàng. Kiểm quá lỏng thì đóng yêu cầu khi tiền chưa chi.
- **Đề xuất xử lý (cần kế toán xác nhận):** chấp nhận `payment_state` là `paid` hoặc `in_payment`, và hoá đơn phải ở trạng thái posted. Không chấp nhận `partial` và `not_paid`.
  - `in_payment` nghĩa là khoản chi đã ghi sổ, chỉ chờ đối chiếu ngân hàng. Chặn ở đó thì yêu cầu kẹt vô lý.
  - Nếu kế toán muốn chặt hơn thì đổi thành chỉ `paid`.

## 6. Khách đã trả tiền hay chưa thì hoàn tiền hay cấn trừ: ai quyết định, hệ thống có ghi lại không?

- **Bối cảnh:** Có 2 luồng do kế toán chọn. Khách đã trả thì chi tiền (Register Payment). Khách chưa trả thì cấn trừ vào hoá đơn gốc (Outstanding credits). Hai luồng đều có hoá đơn giảm nhưng hoá đơn gốc còn dư nợ khác nhau.
- **Câu hỏi:**
  - Module có cần ghi lại hình thức xử lý (hoàn tiền / cấn trừ) trên yêu cầu không?
  - Kế toán chọn tự do, hay hệ thống phải gợi ý theo `payment_state` của hoá đơn gốc?
- **Không hỏi thì code sai ở đâu:** Không có field ghi hình thức thì báo cáo không phân biệt được tiền ra với cấn trừ. Cấm cấn trừ khi thực tế cần thì kế toán không làm được.
- **Đề xuất xử lý:** thêm field `refund_method` (hoàn tiền / cấn trừ). Hệ thống gợi ý mặc định theo `payment_state` của hoá đơn gốc: đã trả thì hoàn tiền, chưa trả thì cấn trừ. Kế toán được đổi tay, không bị ép.
  - Có field thì báo cáo phân biệt được tiền ra với cấn trừ, kế toán vẫn linh hoạt.
  - Code: đặt trong module `_refund`, bắt buộc có giá trị trước khi Hoàn tất.

## 7. Hàng trả về bị hỏng thì xử lý thế nào?

- **Bối cảnh:** Khi mô tả quy trình, bạn nêu hàng hỏng thì Kho chuyển cancel. Nhưng huỷ phiếu nhập trả thì hàng không vào kho và `qty_delivered` không giảm.
- **Câu hỏi:**
  - Hàng hỏng có vẫn hoàn tiền cho khách không?
  - Nếu có, hàng đi đâu: vào kho thường rồi chuyển kho hàng hỏng/scrap, hay không nhập?
  - Khi Kho huỷ phiếu thì yêu cầu về trạng thái nào?
- **Không hỏi thì code sai ở đâu:** Huỷ phiếu mà không xử lý yêu cầu thì yêu cầu kẹt ở `approved`. Hoặc hoàn tiền cho hàng không nhận.
- **Đề xuất xử lý (chờ BA xác nhận):** không huỷ phiếu. Kho vẫn nhận và Validate bình thường, nhưng đổi vị trí nhập sang kho hàng lỗi (cần tạo sẵn một location).
  - Tồn kho phản ánh đúng thực tế, hàng hỏng không lẫn vào kho bán được. Huỷ phiếu thì `qty_delivered` không giảm.
  - Hoàn tiền hay không theo chính sách: hàng hỏng do công ty thì hoàn, do khách làm hỏng thì có thể không. Nếu không hoàn, Kho nhập số 0 và chọn No Backorder.
  - Nếu Kho vẫn huỷ phiếu: yêu cầu ở lại `approved` và Kho được tạo phiếu mới.

## 8. Kế toán biết yêu cầu đã `received` bằng cách nào?

- **Bối cảnh:** Đề nói "thông báo kế toán" nhưng không nói rõ hình thức. Khi Kho Validate thì yêu cầu tự chuyển `received`.
- **Câu hỏi:** Cần gửi thông báo (activity / message trên chatter) cho nhóm kế toán không, hay họ tự lọc danh sách yêu cầu có `state = received`?
- **Không hỏi thì code sai ở đâu:** Không ai biết để lập hoá đơn giảm nên yêu cầu nằm ở `received` rất lâu. Gửi thông báo thừa thì làm phiền người dùng.
- **Đề xuất xử lý:** tạo activity cho từng người trong nhóm kế toán khi yêu cầu sang `received`, giống cách đã làm cho Quản lý khi gửi duyệt. Activity tự đóng khi hoá đơn giảm được tạo.
  - Code: dùng `activity_schedule` sau `super()` trong `_action_done`.

## 9. Tài khoản kế toán cho kho (Stock Valuation, Stock Input, Stock Output) chọn tài khoản nào?

- **Bối cảnh:** Bật Automated valuation thì Odoo bắt khai 3 tài khoản kho trên danh mục sản phẩm. Chart `l10n_vn` không có sẵn tài khoản trung gian cho kho, nên cả 3 ô ban đầu đều trống. Ô Expense Account mặc định của chart là 1561, trùng tài khoản tồn kho.
  - Nếu đặt Stock Output là 632 (trùng giá vốn) thì khi bật Anglo-Saxon, cặp giá vốn trên hoá đơn thành Nợ 632, Có 632 và tự triệt tiêu.
  - Đã thử trên `train03` với bộ tài khoản riêng, kết quả ở [buoc1_but_toan.md](buoc1_but_toan.md).
- **Câu hỏi:**
  - (a) Công ty dùng tài khoản nào cho Stock Valuation, Stock Input, Stock Output? Có theo TT200 như mặc định của `l10n_vn` không?
  - (b) Tài khoản cho "hàng bán bị trả lại" là 5212 hay ghi giảm thẳng vào 5111?
  - (c) Bút toán khởi tạo tồn kho cũ nên đối ứng vào tài khoản nào?
- **Không hỏi thì code sai ở đâu:** Bảng Nợ/Có ở bước 1 và dữ liệu demo không khớp với kế toán thật. Phần cộng điểm "TK hàng bán bị trả lại" (5212) cũng không có tài khoản để cấu hình.
- **Đề xuất xử lý (cần kế toán xác nhận):** Valuation 1561, Expense 632, hai tài khoản trung gian riêng: Stock Input 15691 *Stock Interim (Received)* và Stock Output 15692 *Stock Interim (Delivered)* (Current Assets, bật Allow Reconciliation). Ghi rõ trong dữ liệu demo là "giả định, chờ kế toán xác nhận".
  - Module không tự chọn tài khoản. Chỉ cần dữ liệu demo và tài liệu nêu rõ bộ tài khoản đang dùng.
  - Bút toán khởi tạo tồn kho cũ đối ứng vào 15691 (Nợ 1561, Có 15691).

## 10. Công ty ghi giá vốn lúc giao hàng hay lúc xuất hoá đơn (bật Anglo-Saxon hay không)?

- **Bối cảnh:** Đề nói Odoo "dùng thêm một hai tài khoản trung gian", nhưng DB mới của Odoo mặc định **tắt** Anglo-Saxon. Ô bật cũng không có trên giao diện bản CE, phải bật bằng shell.
  - Tắt: giá vốn ghi ngay khi giao hàng, thẳng vào tài khoản Stock Output. Hoá đơn không có dòng giá vốn. Với bộ 15691/15692, giá vốn nằm ở 15692 và không bao giờ sang 632.
  - Bật: phiếu giao ghi Nợ 15692, Có 1561. Hoá đơn bán ghi thêm Nợ 632, Có 15692. Giá vốn đi cùng kỳ với doanh thu.
- **Câu hỏi:** Kế toán muốn giá vốn tính vào kỳ giao hàng hay kỳ xuất hoá đơn? Trả hàng sau khi đã xuất hoá đơn thì giá vốn đảo lại ở bước kho hay bước hoá đơn giảm?
- **Không hỏi thì code sai ở đâu:** Bút toán bước 3 và bước 4 khác nhau giữa hai chế độ. Test kiểm số tiền trên Journal Items sẽ sai nếu đoán nhầm chế độ.
- **Đề xuất xử lý (chờ kế toán xác nhận):** bật Anglo-Saxon cho khớp mô tả của đề, dùng 15692 làm Stock Output. Đã chạy thật trên `train03` (xem [buoc1_but_toan.md](buoc1_but_toan.md)):
  - Nhận hàng trả: Nợ 1561, Có 15692 (120.000). Giá vốn 632 chưa đổi.
  - Hoá đơn giảm: thêm Nợ 15692, Có 632 (120.000), nên giá vốn đảo cùng kỳ với doanh thu.
  - Sau hai đơn (một hoàn tiền, một cấn trừ), số dư 15692 về 0 và 632 bằng đúng giá vốn hàng bán ròng.
  - Module lõi và `_refund` không phụ thuộc cờ này, vì chúng chỉ gọi chứng từ của Odoo. Chỉ bảng bút toán và test về giá trị cần ghi rõ chế độ đang dùng.
