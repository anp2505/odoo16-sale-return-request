# Bước 4 – Kịch bản thao tác trên màn hình

Tài liệu để tự bấm tay toàn bộ quy trình trả hàng trên giao diện Odoo, bằng bốn user khác nhau. Mỗi luồng có: dữ liệu cần chuẩn bị, từng bước (ai làm, vào đâu, bấm gì), kết quả phải thấy. Số tiền lấy từ [buoc1_but_toan.md](buoc1_but_toan.md).

## 0. Chuẩn bị

### 0.1 Chạy server

```bash
cd /Users/besco/Desktop/Besco-intern/B2-training-sale-return
MODULE=training_sale_return_refund ./scripts/odoo.sh update train_sr   # chỉ cần nếu vừa sửa code
./scripts/odoo.sh run train_sr
```

Mở `http://localhost:8069/web?db=train_sr` (có nhiều DB `train*` nên phải chỉ rõ `db=`). Mỗi vai mở một cửa sổ ẩn danh riêng để giữ phiên đăng nhập song song.

### 0.2 Bốn vai

Mật khẩu của tất cả user: `1`.

| Vai | Login | Vào đâu để thấy yêu cầu | Làm gì |
|---|---|---|---|
| CSKH | `cskh` (người thứ hai: `cskh2`) | Sales > Orders > **Return Requests** | Tạo, gửi duyệt, sửa lại, huỷ |
| Quản lý | `ql` (người thứ hai: `ql2`) | Sales > Orders > **Return Requests** | Duyệt, từ chối, huỷ ở mọi trạng thái trước `received` |
| Kho | `kho` | Inventory > Operations > **Return Requests** (mở sẵn bộ lọc *To Receive*) | Tạo phiếu nhập trả, Validate |
| Kế toán | `kt` | Invoicing > Customers > **Return Requests** (mở sẵn bộ lọc *To Refund*) | Tạo hoá đơn giảm, hoàn tiền/cấn trừ, Hoàn tất |

Để xem Journal Items (bút toán) dùng tài khoản admin của bạn: Accounting > Journal Items (user `kt` chỉ có quyền Billing nên không thấy menu này).

### 0.3 Dữ liệu cũ trong `train_sr`: đừng dùng

S00038, S00051, S00052, S00085 đã có phiếu nhập trả hoặc hoá đơn giảm tạo tay, S00113 có hoá đơn nháp. Dùng chúng sẽ ra kết quả lạ (ví dụ RR/2026/00091 kẹt vì hoá đơn giảm tạo tay không gắn về yêu cầu). **Mỗi luồng dưới đây tạo một đơn mới.**

### 0.4 Tạo một đơn "đã giao, đã xuất hoá đơn" (làm bằng admin hoặc `ql`)

Ký hiệu **ĐƠN-HĐ** trong các luồng bên dưới nghĩa là làm đủ các bước này:

1. Sales > Orders > Quotations > New. Customer: **Quán A**. Add a product: **Trà hộp**, Quantity **5**, Unit Price **100.000**, Taxes phải là **10%** (kiểm tra cột Taxes). Bấm **Confirm**.
2. Bấm smart button **Delivery**. Trên phiếu `WH/OUT/...` bấm **Validate**. Nếu hiện hộp thoại *Immediate Transfer?* bấm **Apply**. Quay lại đơn: cột Delivered = 5.
3. Bấm **Create Invoice** > chọn *Regular invoice* > **Create Draft Invoice** > trên hoá đơn bấm **Confirm**. Hoá đơn tổng **550.000**.
4. Ghi lại tên đơn (ví dụ S00120) để tìm lại.

Biến thể:

| Tên | Khác ở bước nào |
|---|---|
| **ĐƠN-CHƯA-HĐ** | Làm bước 1 và 2, **bỏ bước 3** (không xuất hoá đơn) |
| **ĐƠN-HĐ-ĐÃ-TRẢ** | Làm đủ rồi thêm: trên hoá đơn bấm **Register Payment** > **Create Payment**. Hoá đơn sang *In Payment* hoặc *Paid* |
| **ĐƠN-HĐ-THIẾU** | Bước 3: ở hoá đơn nháp, sửa Quantity của dòng từ 5 xuống **3** rồi Confirm (hoá đơn 330.000, đã giao 5) |

Trạng thái ban đầu để đối chiếu: Inventory > Products > Trà hộp, On Hand = `X` (ghi lại số này, hiện đang khoảng 94 trước khi tạo thêm đơn).

---

## 1. Bản đồ các luồng

```
draft ──Submit──▶ to_approve ──Approve──▶ approved ──(kho Validate)──▶ received ──Mark as Done──▶ done
  │                  │  │                    │                           
  │Cancel            │  └─Reject─▶ rejected ─┴─Edit Again─▶ draft         
  ▼                  ▼Cancel          │Cancel        │Cancel (huỷ luôn phiếu chưa xong)
 cancel             cancel           cancel         cancel
```

| Luồng | Nội dung | Mục |
|---|---|---|
| A | Đường chính, khách đã trả: hoàn tiền | 2 |
| B | Đường chính, khách chưa trả: cấn trừ | 3 |
| C | Từ chối, sửa lại, gửi duyệt lại | 4 |
| D | Các chặn khi tạo và gửi duyệt (tự duyệt, trả quá số, rỗng) | 5 |
| E | Huỷ ở từng trạng thái | 6 |
| F | Kho nhận thiếu (Create Backorder / No Backorder) | 7 |
| G | Đơn chưa xuất hoá đơn | 8 |
| H | Hoá đơn xuất thiếu | 9 |
| I | Hoàn tất bị chặn (từng điều kiện) | 10 |
| J | Hoá đơn giảm bị huỷ, tạo lại | 11 |
| K | Quyền: mỗi vai thấy và bấm được gì | 12 |
| L | Hàng hỏng (tuỳ chọn) | 13 |

---

## 2. Luồng A – Khách đã trả, hoàn tiền (kịch bản bắt buộc 1)

Chuẩn bị: **ĐƠN-HĐ-ĐÃ-TRẢ** (hoá đơn 550.000 đã thanh toán). Trả **2 hộp**.

| # | Ai | Thao tác | Kết quả phải thấy |
|---|---|---|---|
| 1 | `cskh` | Mở đơn. Bấm **Return Request** trên thanh nút | Form yêu cầu mới, đã có sẵn Customer và dòng Trà hộp (Delivered 5, Returnable 5). Chưa lưu vào DB |
| 2 | `cskh` | Chọn **Return Reason** (vd. *Damaged goods*). Ở dòng, nhập **Quantity to Return = 2**. Bấm **Save** | Số RR/2026/xxxxx, trạng thái **Draft**, *Waiting On* = Customer Service, Total 200.000 |
| 3 | `cskh` | Bấm **Submit** | Trạng thái **To Approve**, *Waiting On* = Sales Manager. Chatter có activity "Approve return ..." giao cho `ql` (hoặc trưởng nhóm nếu là Return Manager). Không giao cho `cskh` |
| 4 | `ql` | Biểu tượng đồng hồ (activity) hiện 1 việc. Mở yêu cầu, bấm **Approve** | **Approved**, *Waiting On* = Warehouse, hiện *Approved By* = Quản lý và *Approval Date*. Activity của `ql` đã đóng |
| 5 | `kho` | Inventory > Operations > Return Requests, mở yêu cầu. Bấm **Create Return Picking** | Mở phiếu `WH/RET/xxxxx`, loại Receipt, 2 hộp. Smart button **Receipts** xuất hiện trên yêu cầu. Yêu cầu **vẫn Approved** |
| 6 | `kho` | Trên phiếu, cột Quantity nhập **2**, bấm **Validate** (nếu có *Immediate Transfer?* bấm Apply) | Phiếu **Done**. Quay lại yêu cầu: **Received**, *Waiting On* = Accounting, cột **Received = 2**, Difference = 0. On Hand của Trà hộp = `X` + 2. Đơn bán: Delivered còn **3** |
| 7 | `kt` | Chuông activity có việc "Credit note for return ...". Invoicing > Customers > Return Requests, mở yêu cầu | Thấy *Refund Status* = **Not Created**, *Refund Method* = **Refund** (gợi ý vì hoá đơn gốc đã trả). Có nút **Create Credit Note** |
| 8 | `kt` | Bấm **Create Credit Note** | Mở hoá đơn giảm **nháp**, tổng **220.000** (200.000 + thuế 20.000), chỉ 1 dòng Trà hộp × 2. Activity của kế toán tự đóng. Trường *Return Request* hiện tên yêu cầu |
| 9 | `kt` | Quay lại yêu cầu. *Refund Status* = **Draft**. Bấm **Mark as Done** | **Bị chặn**: "Please confirm or cancel the draft credit note first." |
| 10 | `kt` | Mở hoá đơn giảm, bấm **Confirm** | Hoá đơn giảm **Posted**. Mở lại yêu cầu: *Refund Status* = **Waiting Refund**. Mark as Done lúc này vẫn bị chặn: "The credit note is not refunded or reconciled yet." |
| 11 | `kt` | Trên hoá đơn giảm bấm **Register Payment**, giữ số tiền 220.000, **Create Payment** | Hoá đơn giảm *In Payment* hoặc *Paid* |
| 12 | `kt` | Mở yêu cầu: *Refund Status* = **Refunded**. Bấm **Mark as Done** | Trạng thái **Done**, *Waiting On* = Nobody, không còn nút nào |

**Bút toán cần đối chiếu** (admin, Accounting > Journal Items, lọc theo tên hoá đơn giảm và phiếu `WH/RET`). Khớp [buoc1_but_toan.md](buoc1_but_toan.md):

| Chứng từ | Nợ | Có |
|---|---|---|
| Phiếu nhập trả (bước 6) | 1561 Hàng hoá 120.000 | 15692 Stock Interim (Delivered) 120.000 |
| Hoá đơn giảm (bước 11) | 5111 Doanh thu 200.000; 33311 Thuế 20.000; 15692 120.000 | 131 Phải thu 220.000; 632 Giá vốn 120.000 |
| Hoàn tiền | 131 Phải thu 220.000 | 1126 Outstanding Payments 220.000 |

---

## 3. Luồng B – Khách chưa trả, cấn trừ

Chuẩn bị: **ĐƠN-HĐ** (hoá đơn 550.000 **chưa trả**). Trả 2 hộp. Làm bước 1 đến 8 y như luồng A, chỉ khác bước 7: *Refund Method* gợi ý là **Offset Against Invoice**.

Từ bước 9:

| # | Ai | Thao tác | Kết quả |
|---|---|---|---|
| 9 | `kt` | Mở hoá đơn giảm, bấm **Confirm** | Posted |
| 10 | `kt` | **Không** Register Payment. Mở **hoá đơn gốc** (smart button Invoices trên đơn bán). Dưới tổng tiền có khung *Outstanding credits*, bấm **Add** ở dòng hoá đơn giảm | Hoá đơn gốc sang **Partially Paid**, Amount Due **330.000**. Hoá đơn giảm sang **Paid**, không có dòng tiền chi |
| 11 | `kt` | Mở yêu cầu: *Refund Status* = **Refunded**, *Refund Method* = Offset. **Mark as Done** | **Done** |

Không có bút toán mới ở bước 10, chỉ ghép dòng 131 của hai hoá đơn. Công nợ quán A còn **330.000**.

Biến thể (kiểm gợi ý): nếu hoá đơn gốc mới trả **một phần** trước khi trả hàng thì *Refund Method* cũng gợi ý Offset.

Biến thể (kế toán đổi tay): ở bước 7 đổi *Refund Method* sang **Refund** (hoặc ngược lại), Save. Chatter ghi lại thay đổi.

---

## 4. Luồng C – Từ chối có lý do, sửa lại, gửi duyệt lại (kịch bản bắt buộc 4)

Chuẩn bị: **ĐƠN-HĐ**.

| # | Ai | Thao tác | Kết quả |
|---|---|---|---|
| 1 | `cskh` | Tạo yêu cầu trả 3 hộp (như luồng A bước 1 đến 3) và **Submit** | To Approve |
| 2 | `ql` | Mở yêu cầu, bấm **Reject** | Hộp thoại *Reject Return Request*, ô *Reason* bắt buộc |
| 3 | `ql` | Bấm **Reject** khi để trống Reason | Không cho (ô bắt buộc). Nhập "Quá hạn đổi trả" rồi **Reject** |
| 4 | `ql` | Xem yêu cầu | **Rejected**, *Waiting On* = Customer Service, khung đỏ *Rejection Reason: Quá hạn đổi trả*, ruy-băng đỏ *Rejected*. Chatter có "Rejected: ..." |
| 5 | `cskh` | Bấm **Edit Again** | Về **Draft**, lý do từ chối được xoá khỏi khung đỏ (vẫn còn trong chatter) |
| 6 | `cskh` | Đổi Quantity to Return từ 3 xuống **2**, Save, **Submit** | To Approve. Activity duyệt tạo lại cho `ql` |
| 7 | `ql` | **Approve** | Approved |

Kiểm thêm: ở bước 4, `cskh` chỉ còn thấy hai nút **Edit Again** và **Cancel**.

---

## 5. Luồng D – Các chặn khi tạo và gửi duyệt

Chuẩn bị: **ĐƠN-HĐ** (đã giao 5).

| # | Ai | Thao tác | Kết quả phải thấy |
|---|---|---|---|
| D1 | `ql` | Tạo yêu cầu trả 1 hộp, **Submit**, rồi chính `ql` bấm **Approve** (kịch bản bắt buộc 2) | Lỗi "You cannot approve your own return request." Trạng thái vẫn To Approve. Activity duyệt của yêu cầu này đi cho `ql2`, không cho `ql` |
| D1b | `ql2` | Mở yêu cầu đó, **Approve** | Approved (người khác duyệt thì được) |
| D2 | `cskh` | Tạo yêu cầu, Quantity to Return = **6** (đã giao 5), Save, **Submit** (kịch bản bắt buộc 3) | Lỗi "You cannot return more than the returnable quantity: - Trà hộp: 6.0 > 5.0". Vẫn Draft |
| D3 | `cskh` | Tạo yêu cầu, để Quantity = 0 hết, **Submit** | Lỗi "Please enter at least one quantity to return on ..." |
| D4 | `cskh` | Tạo yêu cầu A trả 3 hộp, Submit (chưa duyệt). Tạo yêu cầu B cùng đơn: cột *Returnable* của dòng giờ là **2** (5 − 3 đang chờ). Nhập 3, **Submit** | Lỗi vượt số còn trả được (3 > 2). Nhập 2 thì Submit được |
| D5 | `cskh` | Mở đơn **chưa giao** (Confirm nhưng không Validate phiếu xuất), bấm **Return Request** | Lỗi "Nothing has been delivered on this order yet." |
| D6 | `cskh` | Mở báo giá chưa Confirm | Không có nút **Return Request** (chỉ hiện khi đơn đã *Sales Order*) |
| D7 | `cskh` | Trên yêu cầu **To Approve**, thử sửa dòng | Dòng chỉ đọc (khoá khi không phải Draft) |
| D8 | `cskh` | Trên yêu cầu To Approve, thử bấm Approve | Không có nút (chỉ Return Manager). Nếu gọi bằng RPC thì AccessError |

---

## 6. Luồng E – Huỷ ở từng trạng thái

Mỗi dòng dùng một yêu cầu riêng (đơn ĐƠN-HĐ còn trả được). Nút **Cancel** có hộp xác nhận "Cancel this return request?".

| # | Trạng thái | Ai bấm Cancel | Kết quả |
|---|---|---|---|
| E1 | Draft | `cskh` (người tạo) | **Cancelled**, ruy-băng xám |
| E2 | To Approve | `cskh` (rút lại) | Cancelled, activity duyệt của `ql` biến mất |
| E3 | To Approve | `ql` | Cancelled |
| E4 | Approved, chưa tạo phiếu | `cskh` | Lỗi "Only a return manager can cancel an approved request." |
| E5 | Approved, chưa tạo phiếu | `ql` | Cancelled |
| E6 | Approved, **đã tạo phiếu nhập trả chưa Validate** | `ql` | Cancelled **và** phiếu `WH/RET` tự chuyển **Cancelled** (cùng lúc) |
| E7 | Rejected | `cskh` | Cancelled |
| E8 | Received (kho đã Validate) | `ql` | Không còn nút Cancel. Gọi bằng RPC: lỗi "This return request can no longer be cancelled." |
| E9 | Approved, phiếu **đã Validate** nhưng còn backorder mở | `ql` | Lỗi "Goods have already been received for this request, it cannot be cancelled." |
| E10 | Cancelled hoặc Done | ai cũng | Không còn nút nào |

Kiểm sau E6: tồn Trà hộp không đổi so với trước khi tạo phiếu.

---

## 7. Luồng F – Kho nhận thiếu

Chuẩn bị: **ĐƠN-HĐ**, yêu cầu trả **2 hộp** đã Approved, `kho` đã bấm Create Return Picking.

### F1. Nhận 1/2, **No Backorder**

| # | Ai | Thao tác | Kết quả |
|---|---|---|---|
| 1 | `kho` | Trên phiếu nhập Quantity = **1**, **Validate** | Hộp thoại *Create Backorder?* |
| 2 | `kho` | Bấm **No Backorder** | Phiếu Done. Yêu cầu sang **Received** ngay. Cột *Received* = 1, *Difference* = 1 |
| 3 | `kt` | Mở yêu cầu, **Create Credit Note** | Hoá đơn giảm chỉ **110.000** (1 hộp), không phải 220.000 |
| 4 | `kt` | Confirm, hoàn tiền hoặc cấn trừ, **Mark as Done** | Done |

### F2. Nhận 1/2, **Create Backorder**, nhận nốt

| # | Ai | Thao tác | Kết quả |
|---|---|---|---|
| 1 | `kho` | Quantity = 1, Validate, bấm **Create Backorder** | Phiếu đầu Done, có phiếu backorder mới `WH/RET/...` (1 hộp, Ready) |
| 2 | `kho` | Mở yêu cầu | Vẫn **Approved** (còn phiếu mở). Smart button Receipts = **2** |
| 3 | `kho` | Mở phiếu backorder, Quantity = 1, Validate | Yêu cầu sang **Received**. Received = 2, Difference = 0 |

### F3. Nhận 1/2, Create Backorder, rồi **huỷ** phiếu backorder

| # | Ai | Thao tác | Kết quả |
|---|---|---|---|
| 1 | `kho` | Làm F2 bước 1 | Yêu cầu còn Approved |
| 2 | `kho` | Mở phiếu backorder, bấm **Cancel** | Yêu cầu sang **Received** theo số đã nhận (1), không kẹt ở Approved |

### F4. Kho không nhận được gì (có hạn chế đã biết)

`kho` mở phiếu `WH/RET`, bấm **Cancel** (không Validate). Yêu cầu **ở lại Approved** (chưa nhận hàng nào, không kẹt sang Received), đúng đề xuất câu 7.

**Hạn chế:** nút **Create Return Picking** trên form **không hiện lại**, vì điều kiện ẩn nút đếm cả phiếu đã huỷ (`picking_count != 0`). Code `action_create_return` chỉ chặn khi còn phiếu **chưa huỷ** (`p.state != 'cancel'`), nên về logic vẫn tạo được phiếu mới; chỉ giao diện thiếu nút (chưa có test cho đường này). Cách xử lý tạm: `ql` huỷ yêu cầu rồi CSKH tạo lại. Sửa gọn: ẩn nút theo số phiếu **chưa huỷ** thay vì tổng số phiếu.

---

## 8. Luồng G – Đơn chưa xuất hoá đơn

Chuẩn bị: **ĐƠN-CHƯA-HĐ**. Trả 2 hộp. Làm như luồng A đến bước 6 (kho Validate).

| # | Ai | Thao tác | Kết quả |
|---|---|---|---|
| 1 | `kt` | Mở yêu cầu Received | *Refund Status* = **Not Required**. **Không có** nút Create Credit Note |
| 2 | `kt` | Bấm **Mark as Done** | **Done** ngay, không cần hoá đơn giảm |
| 3 | admin | Mở đơn bán, bấm **Create Invoice** | Hoá đơn chỉ tính 3 hộp (330.000), vì Delivered đã giảm còn 3 |

---

## 9. Luồng H – Hoá đơn xuất thiếu

Chuẩn bị: **ĐƠN-HĐ-THIẾU** (giao 5, hoá đơn chỉ 3).

### H1. Trả 2 hộp (còn giữ 3 = đúng số đã xuất hoá đơn)

Làm như luồng A đến khi `received`. Với `kt`: *Refund Status* = **Not Required**, không có Create Credit Note, **Mark as Done** được ngay. (Trường hợp này trước đây làm yêu cầu kẹt ở Received.)

### H2. Trả 3 hộp (còn giữ 2, đã xuất 3)

Làm đến `received`. `kt` bấm **Create Credit Note**: hoá đơn giảm chỉ **110.000** (1 hộp, phần xuất dư). Rồi Confirm, hoàn tiền hoặc cấn trừ, Mark as Done.

---

## 10. Luồng I – Hoàn tất bị chặn (kiểm từng điều kiện)

Chuẩn bị: một yêu cầu `received` trên **ĐƠN-HĐ**. `kt` bấm **Mark as Done** sau mỗi trạng thái dưới đây, phải bị chặn đến bước cuối:

| # | Tình trạng hoá đơn giảm | Thông báo khi Mark as Done |
|---|---|---|
| I1 | Chưa tạo hoá đơn giảm | "Please create and confirm the credit note first." |
| I2 | Có hoá đơn giảm **nháp** | "Please confirm or cancel the draft credit note first." |
| I3 | **Posted**, chưa thanh toán (Not Paid) | "The credit note is not refunded or reconciled yet." |
| I4 | Posted, mới hoàn **một phần** (Register Payment, sửa Amount = 100.000) | cùng thông báo I3 (trạng thái *Partially Paid*) |
| I5 | Đã hoàn đủ (In Payment/Paid) nhưng **xoá trắng Refund Method** | "Please choose the refund method first." (xoá ô, Save, rồi bấm) |
| I6 | Chọn lại Refund Method, hoàn đủ | **Done** thành công |

Kiểm thêm sau I6: yêu cầu Done, ô *Refund Method* và mọi trường chỉ còn đọc.

Người không có quyền: `cskh` (không phải Return Manager) mở yêu cầu Received: không có nút Mark as Done. `kho` cũng không.

---

## 11. Luồng J – Hoá đơn giảm bị huỷ, tạo lại

Chuẩn bị: yêu cầu `received` trên **ĐƠN-HĐ**.

| # | Ai | Thao tác | Kết quả |
|---|---|---|---|
| 1 | `kt` | **Create Credit Note** (nháp) | Có hoá đơn giảm. Nút Create Credit Note **biến mất** (Refund Status = Draft) |
| 2 | `kt` | Mở hoá đơn giảm nháp, bấm **Cancel** (hoặc Confirm rồi *Reset to Draft* rồi Cancel) | Hoá đơn giảm **Cancelled** |
| 3 | `kt` | Mở lại yêu cầu | *Refund Status* = **Not Created**, nút **Create Credit Note** hiện lại. Smart button Credit Notes còn số 1 |
| 4 | `kt` | Bấm **Create Credit Note** lần nữa | Hoá đơn giảm thứ hai, 220.000. Smart button = **2** (bấm vào ra danh sách 2 hoá đơn) |
| 5 | `kt` | Confirm, hoàn tiền, Mark as Done | Done. Hoá đơn đã huỷ không ảnh hưởng điều kiện Hoàn tất |

Chặn khác: khi đã có hoá đơn giảm **chưa huỷ**, bấm Create Credit Note (nếu nút còn hiện qua RPC) báo "A credit note already exists for ...".

---

## 12. Luồng K – Quyền: mỗi vai thấy và bấm được gì

Kiểm trên cùng một yêu cầu ở các trạng thái. Dấu ✔ là thấy hoặc bấm được.

### Nút theo vai và trạng thái

| Trạng thái | `cskh` | `ql` | `kho` | `kt` |
|---|---|---|---|---|
| Draft | Submit, Cancel | Submit, Cancel | không có nút (menu Kho mở sẵn bộ lọc To Receive nên không thấy; bỏ bộ lọc thì thấy) | không có nút |
| To Approve | Cancel | Approve, Reject, Cancel | không có nút | không có nút |
| Approved | Cancel (bấm sẽ báo lỗi quyền) | Cancel | **Create Return Picking** | không có nút |
| Rejected | Edit Again, Cancel | Edit Again, Cancel | không có nút | không có nút |
| Received | không có nút | Mark as Done | không có nút | **Create Credit Note**, Mark as Done |
| Done / Cancelled | không có nút | không có nút | không có nút | không có nút |

### Nhìn thấy

| Kiểm | Kết quả |
|---|---|
| `cskh2` mở menu Return Requests | **Không** thấy yêu cầu của `cskh` (rule "chỉ của mình"). `ql` và `ql2` thấy tất cả |
| `kho` mở form yêu cầu | Mở được, **không** có *Refund Status*, *Refund Method*, smart button Credit Notes (kho không đọc được hoá đơn) |
| `kt` mở form yêu cầu | Thấy *Refund Status*, *Refund Method*, smart button Credit Notes |
| `kt` mở hoá đơn giảm | Có trường **Return Request** (dưới Payment Reference) trỏ về yêu cầu |
| Hoá đơn bán thường | Không có trường Return Request |
| Menu **Return Reasons** (Sales > Configuration) | Chỉ `ql`, `ql2` thấy |
| `kho` mở đơn bán | Kho không có menu Sales nên kiểm bằng phiếu: phiếu nhập trả có trường **Return Request** trỏ về yêu cầu |
| Nhân viên bán hàng ngoài nhóm Return (nếu có) | Mở đơn bán bình thường, không có nút Return Request, không lỗi |

### Chặn ghi thẳng trạng thái

Kanban của yêu cầu **không kéo thả được** thẻ sang cột khác (kéo sẽ ghi thẳng trạng thái, bỏ qua kiểm tra). Thử kéo: thẻ không nhúc nhích.

---

## 13. Luồng L – Hàng hỏng (tuỳ chọn, theo câu 7 gửi BA)

Đề xuất của câu 7: **không huỷ phiếu**, kho vẫn Validate nhưng đổi vị trí nhập sang kho hàng lỗi. Demo hiện **chưa có** location hàng lỗi (chỉ có `WH/Stock`). Để làm luồng này:

1. Admin: Inventory > Configuration > Settings, bật **Storage Locations**, Save.
2. Inventory > Configuration > Locations > New: Name **Hàng lỗi**, Parent **WH**, Type **Internal**. Save.
3. Làm luồng A đến bước 5 (kho đã tạo phiếu). Trên phiếu `WH/RET`, đổi **Destination Location** sang `WH/Hàng lỗi`, Validate.
4. Kết quả: yêu cầu sang Received như bình thường. Inventory > Products > Trà hộp: On Hand tổng tăng nhưng *Hàng lỗi* nằm riêng, `WH/Stock` không tăng.
5. Hoàn tiền hay không theo chính sách. Nếu không hoàn: lần Validate nhập số 0 và chọn **No Backorder** (yêu cầu sang Received với Received = 0; kế toán không có gì để giảm nên Mark as Done thẳng).

Không có code riêng cho luồng này; chỉ cần dữ liệu và thao tác của kho.

---

## 14. Bảng đối chiếu nhanh sau mỗi luồng

| Kiểm | Ở đâu | Giá trị mong đợi (trả 2/5, đủ số) |
|---|---|---|
| Tồn kho | Inventory > Products > Trà hộp > On Hand | `X` + 2 |
| Delivered trên đơn | Đơn bán, dòng Trà hộp | 3 |
| Hoá đơn giảm | Invoicing > Customers > Credit Notes | 220.000 (200.000 + 20.000), `out_refund`, có Return Request |
| Hoá đơn gốc (luồng B) | Hoá đơn gốc | Còn nợ 330.000, *Partially Paid* |
| 15692 Stock Interim (Delivered) | Journal Items, lọc theo tài khoản | Cộng dồn về **0** sau đủ giao, hoá đơn, nhập trả (xem `buoc1_but_toan.md`) |
| Lịch sử | Chatter của yêu cầu | Ghi từng chuyển trạng thái, người duyệt, lý do từ chối, tên hoá đơn giảm |
| Activity | Biểu tượng đồng hồ của từng user | Mỗi bước giao việc đúng người, tự đóng khi xong |

## 15. Gợi ý thứ tự demo (khoảng 20 phút)

1. Luồng A trọn vẹn với 4 cửa sổ (kịch bản bắt buộc 1), mở Journal Items cho thầy xem.
2. Luồng D1 và D2 (kịch bản bắt buộc 2 và 3), chỉ 2 phút.
3. Luồng C (kịch bản bắt buộc 4).
4. Luồng B để cho thấy cấn trừ khác hoàn tiền thế nào.
5. Luồng F1 (nhận thiếu, hoá đơn giảm theo số thực nhận) và luồng G (đơn chưa xuất hoá đơn) cho thấy các câu hỏi gửi BA đã được xử lý trong code.
