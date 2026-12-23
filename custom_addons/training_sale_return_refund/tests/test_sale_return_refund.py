from odoo import Command
from odoo.addons.training_sale_return.tests.common import TestSaleReturnCommon
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged


@tagged('post_install', '-at_install')
class TestSaleReturnRefund(TestSaleReturnCommon):
    """Module _refund: hoá đơn giảm và điều kiện Hoàn tất. Số liệu theo notes/buoc1_but_toan.md:
    trả 2 hộp, hoá đơn giảm 220.000. Mỗi bước chạy bằng with_user của đúng vai."""

    # ------------------------------------------------------------------
    # Hàm dùng chung
    # ------------------------------------------------------------------

    def _received_request(self, so=None, qty=2.0, receive=None):
        """Đi từ tạo yêu cầu tới `received`. receive: số kho thực nhận (mặc định đủ `qty`);
        nhận thiếu thì kho chọn No Backorder."""
        so = so or self.so
        request = self._create_request(self.cskh, qty=qty, so=so)
        request.with_user(self.cskh).action_submit()
        request.with_user(self.manager).action_approve()
        action = request.with_user(self.stock_user).action_create_return()
        picking = self.env['stock.picking'].with_user(self.stock_user).browse(action['res_id'])
        picking.move_ids.quantity_done = qty if receive is None else receive
        res = picking.button_validate()
        if isinstance(res, dict) and res.get('res_model') == 'stock.backorder.confirmation':
            wizard = Form(self.env['stock.backorder.confirmation'].with_user(self.stock_user)
                          .with_context(res['context'])).save()
            wizard.process_cancel_backorder()
        self.assertEqual(request.state, 'received')
        return request

    def _create_credit_note(self, request):
        action = request.with_user(self.accountant).action_create_credit_note()
        return self.env['account.move'].browse(action['res_id'])

    def _register_payment(self, move, amount=None):
        wizard = Form(self.env['account.payment.register'].with_user(self.accountant).with_context(
            active_model='account.move', active_ids=move.ids))
        if amount:
            wizard.amount = amount
        wizard.save().action_create_payments()

    def _qty_in_stock(self):
        return self.product.with_context(location=self.stock_location.id).qty_available

    def _assert_cannot_done(self, request):
        with self.assertRaises(UserError):
            request.with_user(self.accountant).action_done()
        self.assertEqual(request.state, 'received')

    # ------------------------------------------------------------------
    # Kịch bản bắt buộc 1: khách đã trả, đi hết luồng
    # ------------------------------------------------------------------

    def test_01_full_flow_customer_paid(self):
        invoice = self.so.invoice_ids
        self._register_payment(invoice)  # quán A đã trả 550.000 trước khi trả hàng
        self.assertIn(invoice.payment_state, ('paid', 'in_payment'))
        self.assertEqual(self._qty_in_stock(), 5)

        request = self._received_request(qty=2)
        self.assertEqual(self._qty_in_stock(), 7)
        self.assertEqual(self.so_line.qty_delivered, 3)
        self.assertEqual(request.with_user(self.accountant).refund_status, 'none')
        self.assertEqual(request.with_user(self.accountant).refund_method, 'refund')
        self.assertIn(self.accountant, request.activity_ids.user_id)

        credit = self._create_credit_note(request)
        self.assertEqual(credit.move_type, 'out_refund')
        self.assertEqual(credit.state, 'draft')
        self.assertEqual(credit.amount_total, 220000)
        self.assertEqual(credit.amount_untaxed, 200000)
        self.assertEqual(credit.return_request_id, request)
        self.assertEqual(request.with_user(self.accountant).credit_note_ids, credit)
        self.assertEqual(request.with_user(self.accountant).refund_status, 'draft')
        self.assertFalse(request.activity_ids, "Accountant activity closes once the credit note exists")

        self._assert_cannot_done(request)  # mới có bản nháp
        credit.with_user(self.accountant).action_post()
        self.assertEqual(request.with_user(self.accountant).refund_status, 'to_pay')
        self._assert_cannot_done(request)  # đã vào sổ nhưng chưa hoàn tiền

        self._register_payment(credit)  # hoàn 220.000
        self.assertIn(credit.payment_state, ('paid', 'in_payment'))
        self.assertEqual(request.with_user(self.accountant).refund_status, 'done')
        request.with_user(self.accountant).action_done()
        self.assertEqual(request.state, 'done')
        self.assertEqual(request.holder, 'none')

    # ------------------------------------------------------------------
    # Cấn trừ: khách chưa trả (đơn S00002 trong buoc1_but_toan.md)
    # ------------------------------------------------------------------

    def test_02_offset_against_unpaid_invoice(self):
        invoice = self.so.invoice_ids
        self.assertEqual(invoice.payment_state, 'not_paid')
        request = self._received_request(qty=2)
        self.assertEqual(request.with_user(self.accountant).refund_method, 'offset')

        credit = self._create_credit_note(request)
        credit.with_user(self.accountant).action_post()
        credit_line = credit.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable')
        invoice.with_user(self.accountant).js_assign_outstanding_line(credit_line.id)

        self.assertEqual(credit.payment_state, 'paid')
        self.assertEqual(invoice.payment_state, 'partial')
        self.assertEqual(invoice.amount_residual, 330000)
        request.with_user(self.accountant).action_done()
        self.assertEqual(request.state, 'done')

    # ------------------------------------------------------------------
    # Hoàn tất bị chặn
    # ------------------------------------------------------------------

    def test_03_done_blocked_until_refunded(self):
        request = self._received_request(qty=2)
        self._assert_cannot_done(request)  # chưa có hoá đơn giảm

        credit = self._create_credit_note(request)
        self._assert_cannot_done(request)  # bản nháp

        credit.with_user(self.accountant).action_post()
        self.assertEqual(credit.payment_state, 'not_paid')
        self._assert_cannot_done(request)

        self._register_payment(credit, amount=100000)
        self.assertEqual(credit.payment_state, 'partial')
        self._assert_cannot_done(request)  # hoàn một phần chưa đủ

        self._register_payment(credit)
        request.with_user(self.accountant).refund_method = False
        self._assert_cannot_done(request)  # chưa chọn hình thức xử lý

        request.with_user(self.accountant).refund_method = 'refund'
        request.with_user(self.accountant).action_done()
        self.assertEqual(request.state, 'done')

    def test_04_return_manager_can_close_too(self):
        request = self._received_request(qty=2)
        credit = self._create_credit_note(request)
        credit.with_user(self.accountant).action_post()
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_done()
        self._register_payment(credit)
        request.with_user(self.manager).action_done()
        self.assertEqual(request.state, 'done')

    # ------------------------------------------------------------------
    # Hoá đơn giảm chỉ gồm dòng của yêu cầu
    # ------------------------------------------------------------------

    def test_05_credit_note_only_has_request_lines(self):
        other = self.env['product.product'].create({
            'name': 'Hộp cà phê', 'detailed_type': 'product', 'invoice_policy': 'delivery',
            'list_price': 50000, 'standard_price': 30000})
        self.env['stock.quant']._update_available_quantity(other, self.stock_location, 10)
        so = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [
                Command.create({'product_id': self.product.id, 'product_uom_qty': 5, 'price_unit': 100000}),
                Command.create({'product_id': other.id, 'product_uom_qty': 3, 'price_unit': 50000}),
            ],
        })
        so.action_confirm()
        for move in so.picking_ids.move_ids:
            move.quantity_done = move.product_uom_qty
        so.picking_ids.button_validate()
        invoice = so._create_invoices()
        # Dòng cà phê gỡ khỏi hoá đơn nháp: nó vẫn chờ xuất hoá đơn (số dương)
        invoice.invoice_line_ids.filtered(lambda l: l.product_id == other).with_context(
            check_move_validity=False).unlink()
        invoice.action_post()
        other_line = so.order_line.filtered(lambda l: l.product_id == other)
        self.assertEqual(other_line.qty_to_invoice, 3)

        request = self._received_request(so=so, qty=2)
        # Không có context của yêu cầu: hàm chạy y như Odoo (cả dòng cà phê lẫn dòng trà)
        self.assertEqual(so._get_invoiceable_lines(final=True).product_id, self.product | other)
        only_request = so.with_context(return_request_id=request.id)._get_invoiceable_lines(final=True)
        self.assertEqual(only_request.product_id, self.product)
        credit = self._create_credit_note(request)
        self.assertEqual(credit.move_type, 'out_refund')
        self.assertEqual(credit.invoice_line_ids.product_id, self.product)
        self.assertEqual(credit.amount_total, 220000)
        self.assertEqual(other_line.qty_to_invoice, 3, "The other line stays pending")

    # ------------------------------------------------------------------
    # Đơn chưa xuất hoá đơn (câu 1 gửi BA)
    # ------------------------------------------------------------------

    def test_06_order_not_invoiced(self):
        so = self._create_delivered_order(qty=5, invoice=False)
        request = self._received_request(so=so, qty=2)
        as_accountant = request.with_user(self.accountant)
        self.assertFalse(as_accountant.credit_note_required)
        self.assertEqual(as_accountant.refund_status, 'not_required')
        with self.assertRaises(UserError):
            request.with_user(self.accountant).action_create_credit_note()
        # Không có hoá đơn giảm nào mà vẫn Hoàn tất được
        as_accountant.action_done()
        self.assertEqual(request.state, 'done')

    # ------------------------------------------------------------------
    # Chặn Create Credit Note
    # ------------------------------------------------------------------

    def test_07_create_credit_note_guards(self):
        request = self._create_request(self.cskh)
        with self.assertRaises(UserError):  # chưa received
            request.with_user(self.accountant).action_create_credit_note()

        request = self._received_request(qty=2)
        self.product.invoice_policy = 'order'
        with self.assertRaises(UserError):  # sản phẩm không theo số đã giao
            request.with_user(self.accountant).action_create_credit_note()
        self.product.invoice_policy = 'delivery'

        credit = self._create_credit_note(request)
        with self.assertRaises(UserError):  # đã có hoá đơn giảm
            request.with_user(self.accountant).action_create_credit_note()

        credit.with_user(self.accountant).button_cancel()  # huỷ rồi tạo lại được
        self.assertEqual(request.with_user(self.accountant).refund_status, 'none')
        again = self._create_credit_note(request)
        self.assertNotEqual(again, credit)
        self.assertEqual(again.amount_total, 220000)

    # ------------------------------------------------------------------
    # Quyền
    # ------------------------------------------------------------------

    def test_08_permissions(self):
        request = self._received_request(qty=2)
        for user in (self.cskh, self.stock_user):
            with self.assertRaises(AccessError):
                request.with_user(user).action_create_credit_note()
        # Kho mở form yêu cầu không bị lỗi (không đọc được account.move) và không thấy field kế toán
        form = Form(request.with_user(self.stock_user))
        self.assertNotIn('refund_status', form._view['fields'])
        with self.assertRaises(AccessError):
            request.with_user(self.stock_user).write({'refund_method': 'offset'})
        # CSKH đọc được trạng thái hoàn tiền của yêu cầu mình tạo
        self.assertEqual(request.with_user(self.cskh).refund_status, 'none')

    # ------------------------------------------------------------------
    # Kho nhận thiếu: hoàn theo số thực nhận (buoc2 mục 3)
    # ------------------------------------------------------------------

    def test_09_credit_note_follows_received_quantity(self):
        request = self._received_request(qty=2, receive=1)
        self.assertEqual(request.line_ids.qty_received, 1)
        self.assertEqual(request.line_ids.qty_diff, 1)
        credit = self._create_credit_note(request)
        self.assertEqual(credit.amount_total, 110000)

    # ------------------------------------------------------------------
    # Bổ sung: tiền trên từng dòng, hoá đơn xuất thiếu, gợi ý hình thức, giao diện
    # ------------------------------------------------------------------

    def test_10_credit_note_amounts(self):
        """Doanh thu giảm 200.000, thuế giảm 20.000, quán nợ ít đi 220.000 (buoc1_but_toan.md
        bước 4). Kiểm theo loại tài khoản, không theo mã, để không phụ thuộc chart."""
        request = self._received_request(qty=2)
        credit = self._create_credit_note(request)
        credit.with_user(self.accountant).action_post()
        lines = credit.line_ids
        receivable = lines.filtered(lambda l: l.account_id.account_type == 'asset_receivable')
        revenue = lines.filtered(lambda l: l.account_id.account_type == 'income')
        tax = lines.filtered('tax_line_id')
        self.assertEqual(sum(receivable.mapped('credit')), 220000)
        self.assertEqual(sum(revenue.mapped('debit')), 200000)
        self.assertEqual(sum(tax.mapped('debit')), 20000)

    def test_11_original_partly_paid_suggests_offset(self):
        self._register_payment(self.so.invoice_ids, amount=100000)
        self.assertEqual(self.so.invoice_ids.payment_state, 'partial')
        request = self._received_request(qty=2)
        self.assertEqual(request.with_user(self.accountant).refund_method, 'offset')

    def test_12_invoiced_for_less_than_kept_needs_no_credit_note(self):
        """Hoá đơn xuất 3 trên 5 đã giao, trả 2: còn giữ 3 = số đã xuất, không có gì để giảm.
        Nếu vẫn đòi hoá đơn giảm thì yêu cầu kẹt ở "received" mãi."""
        so = self._create_delivered_order(qty=5, invoice=False)
        invoice = so._create_invoices()
        invoice.invoice_line_ids.quantity = 3
        invoice.action_post()
        request = self._received_request(so=so, qty=2)
        as_accountant = request.with_user(self.accountant)
        self.assertEqual(so.order_line.qty_to_invoice, 0)
        self.assertFalse(as_accountant.credit_note_required)
        self.assertEqual(as_accountant.refund_status, 'not_required')
        with self.assertRaises(UserError):
            as_accountant.action_create_credit_note()
        as_accountant.action_done()
        self.assertEqual(request.state, 'done')

    def test_13_invoiced_for_less_than_delivered_credits_only_the_difference(self):
        """Hoá đơn xuất 3 trên 5, trả 3: còn giữ 2, đã xuất 3, chỉ giảm 1 hộp (110.000)."""
        so = self._create_delivered_order(qty=5, invoice=False)
        invoice = so._create_invoices()
        invoice.invoice_line_ids.quantity = 3
        invoice.action_post()
        request = self._received_request(so=so, qty=3)
        self.assertEqual(so.order_line.qty_to_invoice, -1)
        credit = self._create_credit_note(request)
        self.assertEqual(credit.amount_total, 110000)

    def test_14_done_blocked_while_another_credit_note_is_draft(self):
        request = self._received_request(qty=2)
        first = self._create_credit_note(request)
        first.with_user(self.accountant).action_post()
        self._register_payment(first)
        # Có thêm một bản nháp (kế toán lập tay rồi gắn vào yêu cầu): chưa được Hoàn tất
        extra = first.with_user(self.accountant).copy({'return_request_id': request.id})
        self.assertEqual(extra.state, 'draft')
        self.assertEqual(request.with_user(self.accountant).refund_status, 'draft')
        self._assert_cannot_done(request)
        extra.with_user(self.accountant).button_cancel()
        request.with_user(self.accountant).action_done()
        self.assertEqual(request.state, 'done')

    def test_15_view_credit_notes_action(self):
        request = self._received_request(qty=2)
        first = self._create_credit_note(request)
        action = request.with_user(self.accountant).action_view_credit_notes()
        self.assertEqual(action['res_id'], first.id)
        self.assertEqual(action['res_model'], 'account.move')
        # Huỷ rồi lập lại: có hai hoá đơn giảm, mở danh sách thay vì một form
        first.with_user(self.accountant).button_cancel()
        again = self._create_credit_note(request)
        action = request.with_user(self.accountant).action_view_credit_notes()
        self.assertFalse(action.get('res_id'))
        self.assertCountEqual(action['domain'][0][2], (first | again).ids)
        self.assertEqual(request.with_user(self.accountant).credit_note_count, 2)

    def test_16_forms_as_accountant(self):
        request = self._received_request(qty=2)
        form = Form(request.with_user(self.accountant))
        self.assertEqual(form.refund_status, 'none')
        form.refund_method = 'refund'  # kế toán đổi tay được khi đang received
        form.save()
        self.assertEqual(request.with_user(self.accountant).refund_method, 'refund')

        credit = self._create_credit_note(request)
        credit_form = Form(credit.with_user(self.accountant))
        self.assertEqual(credit_form.return_request_id, request)

        credit.with_user(self.accountant).action_post()
        self._register_payment(credit)
        request.with_user(self.accountant).action_done()
        # Đã done thì hình thức xử lý khoá lại
        with self.assertRaises(AssertionError):
            Form(request.with_user(self.accountant)).refund_method = 'offset'
