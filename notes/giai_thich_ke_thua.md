# Giải thích cơ chế kế thừa trong code

Phần "Hiểu cơ chế" của buổi 2: view nào kế thừa view nào, hàm nào đè hàm nào, logic đặt trước hay sau `super()` và vì sao. Chỉ nói về code của hai module đã làm: `training_sale_return` (lõi) và `training_sale_return_refund`.

Ba cách kế thừa gặp trong code:

| Kiểu | Cách khai báo | Ý nghĩa |
|---|---|---|
| Tạo model mới | `_name = '...'` | Bảng mới trong DB |
| Mở rộng model có sẵn | `_inherit = 'sale.order'` (không có `_name`) | Dùng chung một bảng, thêm field và hàm. Hàm trùng tên thì xếp chồng, `super()` đi xuống class bên dưới |
| Kế thừa view | `<field name="inherit_id" ref="..."/>` + `xpath` | Không sửa view gốc, "vá" thêm một miếng |

Dấu `→` trong chuỗi dưới đây đọc là "gọi `super()` đi tiếp xuống".

---

## Phần 1. Module lõi `training_sale_return`

Manifest: `depends = ['sale_stock']` ([`__manifest__.py`](../custom_addons/training_sale_return/__manifest__.py)). Thứ tự nạp `data`: security, ACL, sequence, dữ liệu lý do, wizard, view, menu. View phải đứng sau security vì nút và field tham chiếu nhóm.

### 1.1 Model mới (4 model, `_name`)

| # | Model | File | Ghi chú |
|---|---|---|---|
| 1 | `sale.return.request` | [`models/sale_return_request.py:26`](../custom_addons/training_sale_return/models/sale_return_request.py) | `_inherit = ['mail.thread', 'mail.activity.mixin']` (**mixin**: nhận thêm chatter, activity, `tracking=True`; vẫn là model mới vì có `_name`) |
| 2 | `sale.return.request.line` | cùng file, dòng 344 | Dòng hàng trả, One2many từ yêu cầu |
| 3 | `sale.return.reason` | [`models/sale_return_reason.py`](../custom_addons/training_sale_return/models/sale_return_reason.py) | Danh mục lý do |
| 4 | `sale.return.request.reject` | [`wizard/sale_return_request_reject.py`](../custom_addons/training_sale_return/wizard/sale_return_request_reject.py) | `TransientModel` (bảng tạm của wizard, tự dọn) |

### 1.2 Model của Odoo bị mở rộng (3 model, `_inherit`)

#### a) `sale.order` ([`models/sale_order.py:11`](../custom_addons/training_sale_return/models/sale_order.py))
- **Thêm field:** `return_request_ids` (One2many), `return_request_count` (compute). Cả hai có `groups=RETURN_READ_GROUPS`: người ngoài các nhóm đó mở đơn bán không bị AccessError vì form tính `return_request_count`.
- **Thêm hàm mới (không đè gì):** `action_open_return_request` (nút trên đơn, trả về action mở form với `default_*` trong context, chưa tạo bản ghi), `action_view_return_requests` (smart button).

#### b) `stock.picking` ([`models/stock_picking.py:4`](../custom_addons/training_sale_return/models/stock_picking.py))
- **Thêm field:** `return_request_id` (Many2one, `copy=True`, `ondelete='set null'`). `copy=True` để phiếu backorder do Odoo tạo bằng `copy()` vẫn gắn về yêu cầu.
- **Đè `_action_done`** (dòng 15). Chuỗi thật trên DB: `training_sale_return.StockPicking → sale_stock.StockPicking → stock.Picking`. Lõi đứng **trên cùng** vì module phụ thuộc `sale_stock` nên nạp sau. Logic đặt **sau `super()`**: lúc đó phiếu đã `done`, tồn kho đã cộng, `qty_delivered` đã tính lại và phiếu backorder (nếu có) đã được tạo. Đặt trước thì validate lỗi (thiếu lô...) mà yêu cầu đã đổi trạng thái, và chưa biết có backorder hay không. Hàm gọi `return_request_id._update_received_state()`.
- **Đè `action_cancel`** (dòng 23). Chuỗi: `training_sale_return.StockPicking → stock.Picking`. Cũng **sau `super()`**: kho huỷ phiếu backorder thì phần còn lại không về nữa, yêu cầu phải sang `received` theo số đã nhận thay vì kẹt ở `approved`.

#### c) `stock.return.picking` (wizard Return của Odoo, [`wizard/stock_return_picking.py`](../custom_addons/training_sale_return/wizard/stock_return_picking.py))
- **Đè `_prepare_picking_default_values`**: sau `super()` đặt `return_request_id = False`. Lý do: `_create_returns()` tạo phiếu bằng `picking.copy(vals)`, mà `return_request_id` có `copy=True`, nên trả ngược lại từ chính phiếu nhập trả sẽ kéo theo yêu cầu. Phiếu mới không thuộc yêu cầu nào; `action_create_return` tự gắn phiếu đúng sau khi tạo.

### 1.3 Hàm quan trọng trong `sale.return.request` (không phải đè Odoo, nhưng là chỗ module `_refund` sẽ đè lại)

| Hàm | Dòng | Việc |
|---|---|---|
| `create` / `write` | 93 / 105 | Chặn ghi thẳng `state`, `user_id`, `approver_id`, `date_approve`, `reject_reason`. Chỉ qua `_workflow_write()` (đặt token trong context; token là object Python nên RPC không giả được) |
| `action_submit` | 162 | Kiểm dòng hợp lệ → `_workflow_write(to_approve)` → `activity_schedule` cho người duyệt |
| `action_approve` | 173 | Kiểm quyền, kiểm "không tự duyệt", ghi `approver_id`, đóng activity |
| `action_open_reject_wizard` → wizard `action_confirm` → `_do_reject` | 187 / 201 | Từ chối theo hai bước, quyền được kiểm cả ở nút lẫn ở wizard |
| `action_create_return` | 252 | Mở wizard `stock.return.picking` bằng code (`with_context(active_id=...)`, `_onchange_picking_id()`), đặt số lượng, gọi `_create_returns()`, gắn `return_request_id` |
| `_update_received_state` | 311 | Gọi từ `stock.picking`: mọi phiếu `done`/`cancel` và có ít nhất một `done` thì sang `received` + activity cho kế toán |
| `_check_done_rights` + `action_done` | 330 / 335 | Kiểm quyền → kiểm trạng thái → sang `done`. `_check_done_rights` tách riêng để module `_refund` gọi trước khi kiểm hoá đơn |

### 1.4 View: cái nào kế thừa cái nào

| File | Loại | `inherit_id` | Vá vào đâu |
|---|---|---|---|
| [`views/sale_return_request_views.xml`](../custom_addons/training_sale_return/views/sale_return_request_views.xml) | form, tree, kanban, search mới | không (view mới) | Cả bốn là view của model mới, không kế thừa. Thêm 3 action: `action_sale_return_request` (CSKH, quản lý), `..._stock` (mở sẵn bộ lọc `to_receive`), `..._account` (mở sẵn `to_refund`) |
| [`views/sale_order_views.xml`](../custom_addons/training_sale_return/views/sale_order_views.xml) | form | `sale.view_order_form` | `//header` `inside`: nút **Return Request**. `//div[@name='button_box']` `inside`: smart button **Returns** |
| [`views/stock_picking_views.xml`](../custom_addons/training_sale_return/views/stock_picking_views.xml) | form | `stock.view_picking_form` | `//field[@name='origin']` `after`: `return_request_id`, ẩn khi trống |
| [`views/sale_return_reason_views.xml`](../custom_addons/training_sale_return/views/sale_return_reason_views.xml) | tree, search mới + action | không | Danh mục lý do, tree `editable="bottom"` |
| [`wizard/sale_return_request_reject_views.xml`](../custom_addons/training_sale_return/wizard/sale_return_request_reject_views.xml) | form mới | không | Wizard từ chối |
| [`views/menus.xml`](../custom_addons/training_sale_return/views/menus.xml) | menu | không | 4 menu: dưới `sale.sale_order_menu`, `stock.menu_stock_warehouse_mgmt`, `account.menu_finance_receivables`, `sale.menu_sale_config` |

Hai view Odoo bị vá (`sale.view_order_form`, `stock.view_picking_form`) đúng với yêu cầu "View cần kế thừa" của đề.

### 1.5 Quyền

| Thứ | Ở đâu | Nội dung |
|---|---|---|
| 2 nhóm mới | [`security/sale_return_security.xml`](../custom_addons/training_sale_return/security/sale_return_security.xml) | `group_return_user` (implied `sales_team.group_sale_salesman_all_leads`), `group_return_manager` (implied `group_return_user`) |
| 3 rule | cùng file | CSKH chỉ thấy của mình (`user_id = user.id`), quản lý thấy hết, rule đa công ty không có nhóm (áp mọi người, kiểu AND) |
| ACL | [`security/ir.model.access.csv`](../custom_addons/training_sale_return/security/ir.model.access.csv) | Kho (`stock.group_stock_user`) và kế toán (`account.group_account_invoice`) dùng nhóm sẵn có của Odoo, chỉ đọc/ghi yêu cầu |

---

## Phần 2. Module `training_sale_return_refund`

Manifest: `depends = ['training_sale_return']` ([`__manifest__.py`](../custom_addons/training_sale_return_refund/__manifest__.py)). Không tạo model mới và không tạo nhóm hay ACL mới, chỉ `_inherit`. Mọi file đều kế thừa thứ đã có.

### 2.1 Model bị mở rộng (3 model, `_inherit`)

#### a) `account.move` ([`models/account_move.py`](../custom_addons/training_sale_return_refund/models/account_move.py))
- **Thêm field** `return_request_id` (Many2one `sale.return.request`, `readonly`, `copy=False`, `index`, `ondelete='set null'`). Không đè hàm nào: chỉ để từ hoá đơn giảm nhìn về yêu cầu.
- `groups=REFUND_READ_GROUPS`: kho đọc được yêu cầu nhưng không đọc được `account.move`, nên field nối hai bên chỉ hiện với nhóm đọc được cả hai.

#### b) `sale.order` ([`models/sale_order.py:7`](../custom_addons/training_sale_return_refund/models/sale_order.py))
- **Đè `_get_invoiceable_lines(final=False)`**. Chuỗi thật: `training_sale_return_refund.SaleOrder → sale.SaleOrder`. Đặt **sau `super()`**: để Odoo tính danh sách dòng cần xuất hoá đơn trước, rồi mới lọc.
- Lọc theo context `return_request_id`: không có context thì trả nguyên kết quả Odoo (không ảnh hưởng hoá đơn bình thường); có thì chỉ giữ dòng thuộc yêu cầu **và** `qty_to_invoice < 0` (nếu không, dòng đã trả nhưng chưa từng xuất hoá đơn có số dương, và `_create_invoices(final=True)` sinh hoá đơn bán thường chứ không phải hoá đơn giảm).
- Hàm này được gọi gián tiếp: `action_create_credit_note` → `sale_order_id.with_context(return_request_id=...)._create_invoices(final=True)` → bên trong gọi `_get_invoiceable_lines`.

#### c) `sale.return.request` (chính model của module lõi, [`models/sale_return_request.py:13`](../custom_addons/training_sale_return_refund/models/sale_return_request.py))
- **Thêm field:** `credit_note_ids` (One2many `account.move` theo `return_request_id`), `credit_note_count`, `credit_note_required`, `refund_status` (cả ba là compute, không lưu), `refund_method` (lưu, compute gợi ý + `readonly=False` để kế toán đổi tay). Tất cả có `groups`.
- **Thêm hàm mới:** `action_create_credit_note` (dòng 102), `action_view_credit_notes` (129), `_check_credit_note_settled` (148).
- **Đè `action_done`** (dòng 162). Chuỗi thật: `training_sale_return_refund.SaleReturnRequest → training_sale_return.SaleReturnRequest`. Đặt **trước `super()`**: phải kiểm hoá đơn giảm xong mới được phép để lõi đổi trạng thái; nếu kiểm sau thì yêu cầu đã `done` rồi mới phát hiện hoá đơn chưa thanh toán. Thứ tự bên trong: `_check_done_rights()` (quyền, của lõi) → `_check_credit_note_settled()` (hoá đơn) → `super().action_done()` (kiểm trạng thái và chuyển `done`). Kiểm quyền đi trước để người không có quyền nhận AccessError chứ không phải lỗi hoá đơn.

### 2.2 View kế thừa

| File | `inherit_id` | Vá vào đâu |
|---|---|---|
| [`views/sale_return_request_views.xml`](../custom_addons/training_sale_return_refund/views/sale_return_request_views.xml) | `training_sale_return.view_sale_return_request_form` (view của **module lõi**) | `//button[@name='action_done']` `before`: nút **Create Credit Note**. `//div[@name='button_box']` `inside`: smart button **Credit Notes**. `//field[@name='holder']` `after`: `refund_status`, `refund_method`, `credit_note_required` (ẩn) |
| [`views/account_move_views.xml`](../custom_addons/training_sale_return_refund/views/account_move_views.xml) | `account.view_move_form` (view của **Odoo**) | `//field[@name='payment_reference']` `after`: `return_request_id`, ẩn khi trống |

Lưu ý: view đầu kế thừa view của module **lõi** (không phải của Odoo), đây là chỗ module con "vá" module cha. Mọi `groups` trên field trong view khớp với `groups` trên field trong model, nếu không người thiếu quyền sẽ làm form báo lỗi.

---

## Phần 3. Bản đồ hàm đè và vì sao trước/sau `super()`

Kết quả in từ DB `train_sr` (đã cài cả hai module). Đọc từ trái sang phải là thứ tự gọi:

| Hàm | Chuỗi class | Trước hay sau `super()` | Vì sao |
|---|---|---|---|
| `stock.picking._action_done` | lõi → `sale_stock` → `stock` | Sau | Cần trạng thái phiếu và backorder do Odoo tạo xong rồi mới đổi yêu cầu |
| `stock.picking.action_cancel` | lõi → `stock` | Sau | Cần biết phiếu đã huỷ thật mới tính lại yêu cầu |
| `stock.return.picking._prepare_picking_default_values` | lõi → `stock` | Sau | Lấy giá trị Odoo chuẩn bị rồi chỉ sửa đúng một khoá |
| `sale.order._get_invoiceable_lines` | `_refund` → `sale` | Sau | Để Odoo tính danh sách trước rồi lọc theo yêu cầu |
| `sale.return.request.action_done` | `_refund` → lõi | **Trước** | Chặn: kiểm xong mới cho lõi đổi trạng thái, lỗi thì chưa đổi gì |

Ba hàm đầu **sau** vì chúng *phản ứng* với kết quả của Odoo. Hàm cuối **trước** vì nó là *điều kiện chặn*.

## Phần 4. Một cú bấm đi qua những file nào

Ví dụ **Create Credit Note** (kế toán bấm):

1. [`views/sale_return_request_views.xml`](../custom_addons/training_sale_return_refund/views/sale_return_request_views.xml): nút `name="action_create_credit_note" type="object"` gọi hàm theo **tên**.
2. [`models/sale_return_request.py:102`](../custom_addons/training_sale_return_refund/models/sale_return_request.py): `action_create_credit_note` kiểm quyền, trạng thái, chính sách xuất hoá đơn, `credit_note_required`.
3. Gọi `sale_order_id.with_context(return_request_id=self.id)._create_invoices(final=True)` (hàm của Odoo, module `sale`).
4. Bên trong gọi `_get_invoiceable_lines` → vào hàm đè ở [`models/sale_order.py:7`](../custom_addons/training_sale_return_refund/models/sale_order.py) → `super()` của `sale` chạy trước → bộ lọc của ta chạy sau.
5. Odoo tạo `account.move` (không phải code của ta) → quay về bước 2: gắn `return_request_id`, đóng activity kế toán, mở form hoá đơn giảm.
6. Form hoá đơn giảm có thêm trường **Return Request** nhờ view kế thừa `account.view_move_form`.

Ví dụ **kho Validate phiếu nhập trả**: nút `button_validate` của Odoo → `_action_done` → class `training_sale_return.StockPicking` chạy `super()` (xuống `sale_stock`, rồi `stock`) → quay lên chạy `return_request_id._update_received_state()` → yêu cầu sang `received` và tạo activity cho kế toán.

## Phần 5. Câu hỏi hay gặp khi bảo vệ

- **Vì sao tách `_refund` khỏi lõi?** Có công ty chỉ muốn quản lý hàng trả về kho, hoá đơn giảm kế toán tự làm. Lõi không bao giờ phải `if` xem `_refund` có cài hay không.
- **Vì sao `_action_done` đè sau `super()` mà `action_done` đè trước?** Xem Phần 3.
- **Vì sao không tự tạo `stock.move` hay `account.move`?** Mọi chứng từ đi qua wizard `stock.return.picking` và `_create_invoices(final=True)` của Odoo, nên tồn kho, giá vốn và công nợ luôn khớp với bút toán Odoo tự sinh (xem [`buoc1_but_toan.md`](buoc1_but_toan.md)).
- **Ẩn nút trong view có đủ chặn không?** Không. `attrs` và `groups` trong view chỉ để vẽ cho gọn. Kiểm trạng thái, quyền, "không tự duyệt" đều nằm trong Python, và test gọi thẳng hàm bằng `with_user`.
- **Vì sao `groups` đặt cả trên field lẫn trong view?** Field có `groups` thì người thiếu quyền không đọc được. View nhắc tới field đó mà không có `groups` tương ứng thì Odoo vẫn cố tải nó và báo lỗi.
