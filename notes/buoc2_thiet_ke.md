# Bước 2 – Nhận xét thiết kế khung

## Chuỗi class của hai hàm lõi (in từ DB `train02`, chưa cài module của tôi)

Thứ tự từ trên xuống là thứ tự gọi, `super()` đi xuống dưới.

| Hàm | Chuỗi hiện có | Chỗ hàm của tôi sẽ nằm |
|---|---|---|
| `stock.picking._action_done` | `sale_stock.StockPicking` → `stock.Picking` | Trên cùng, trước `sale_stock`. Module lõi `depends` `sale_stock` nên được nạp sau và đứng đầu chuỗi |
| `sale.order._get_invoiceable_lines` | `sale.SaleOrder` (chỉ một class) | Trên cùng. Module `_refund` đứng trên `sale` |
| `sale.return.request.action_done` | Chỉ có hàm của module lõi | `_refund` đứng trên module lõi |

- `stock.picking._action_done` còn xuống `stock.move._action_done` (qua `stock_account` rồi `stock`). Ở tầng move, kế toán kho sinh bút toán giá trị. Tôi không đụng tầng này.
- `button_validate` gọi `_action_done` hai lần, một lần cho phiếu `No Backorder` và một lần cho phiếu `Create Backorder`. Hàm của tôi chạy cả hai lần.

## Đồng ý với khung

- Tách 3 module (lõi, `_refund`, `_portal`) theo "không dùng thì không cài".
- Không tự tạo `stock.move` hay `account.move`. Phiếu nhập trả gọi wizard `stock.return.picking`, hoá đơn giảm gọi `_create_invoices(final=True)`.
- `_action_done` đặt **sau** `super()`: cần trạng thái phiếu và backorder do Odoo tạo xong rồi mới kiểm.
- `_get_invoiceable_lines` đặt **sau** `super()`: để Odoo tính trước danh sách dòng, rồi tôi lọc theo dòng của yêu cầu.
- `action_done` của `_refund` đặt **trước** `super()`: kiểm hoá đơn giảm trước khi chuyển trạng thái, lỗi thì chưa đổi gì.
- Kiểm trạng thái, quyền và "người tạo không tự duyệt" trong Python, nút ẩn chỉ để đẹp.

## Muốn sửa hoặc bổ sung (theo câu trả lời của BA)

1. **Chuyển `received`** (câu 2): chỉ khi mọi phiếu nhập trả của yêu cầu đã `done` hoặc `cancel`, không chuyển ngay ở lần Validate đầu. `stock.picking.return_request_id` phải `copy=True` để phiếu backorder vẫn gắn về yêu cầu.
2. **Số thực nhận** (câu 2, 3): thêm `qty_received` (tính từ move đã done) và `qty_diff` trên dòng yêu cầu. Không thêm field "số đã duyệt" vì dòng chỉ sửa được ở `draft`.
3. **Hoàn tiền theo số thực nhận**: hoá đơn giảm đã tự theo `qty_delivered`, nên `_get_invoiceable_lines` chỉ cần lọc dòng, không tính lại số.
4. **Điều kiện Hoàn tất** (câu 5): hoá đơn giảm `posted` và `payment_state` thuộc `paid` hoặc `in_payment`. Không nhận `partial`, `not_paid`.
5. **`refund_method`** (câu 6): field trong `_refund`, gợi ý theo `payment_state` hoá đơn gốc, kế toán đổi tay được, bắt buộc có giá trị trước khi Hoàn tất.
6. **Đơn chưa xuất hoá đơn** (câu 1): nếu các dòng của yêu cầu chưa có hoá đơn đã vào sổ thì `action_done` bỏ qua kiểm hoá đơn giảm.
7. **Huỷ** (câu 4): bảng ai được huỷ ở từng trạng thái. Huỷ ở `approved` thì huỷ luôn phiếu chưa Validate trong cùng giao dịch, đã Validate thì chặn.
8. **Thông báo kế toán** (câu 8): tạo activity cho nhóm kế toán khi sang `received`, tự đóng khi hoá đơn giảm được tạo.
9. **Hàng hỏng** (câu 7): không thêm code. Kho tự đổi vị trí nhập khi Validate. Chỉ tạo sẵn location hàng lỗi trong dữ liệu demo.
10. **Hạn đổi trả**: đề chưa nêu nên chưa làm. Nếu BA xác nhận có hạn thì thêm kiểm trong `action_submit`.

## Chưa chắc, muốn hỏi người kèm

- Tên tài khoản trung gian và chế độ Anglo-Saxon (câu 9, 10) chờ kế toán xác nhận. Phần này chỉ ảnh hưởng dữ liệu demo và test về số tiền, không ảnh hưởng code của module.
- Với đơn giao nhiều lần (phần cộng điểm), tôi dự định để wizard trả hàng gọi trên phiếu xuất tương ứng với từng dòng. Chưa thiết kế chi tiết, sẽ làm sau phần bắt buộc.
