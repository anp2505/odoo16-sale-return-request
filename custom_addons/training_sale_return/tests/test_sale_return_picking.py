from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged

from .common import TestSaleReturnCommon


@tagged('post_install', '-at_install')
class TestSaleReturnPicking(TestSaleReturnCommon):
    """Bước 4: phiếu nhập trả bằng wizard của Odoo, tự sang received, hoàn tất."""

    def _approved_request(self, qty=2.0):
        request = self._submitted_request(qty=qty)
        request.with_user(self.manager).action_approve()
        return request

    def _create_return(self, request):
        action = request.with_user(self.stock_user).action_create_return()
        return self.env['stock.picking'].browse(action['res_id'])

    def _validate(self, picking, qty, backorder=None):
        """Kho đếm hàng và Validate. backorder: None (nhận đủ), 'create' hoặc 'cancel'."""
        picking = picking.with_user(self.stock_user)
        picking.move_ids.quantity_done = qty
        res = picking.button_validate()
        if isinstance(res, dict) and res.get('res_model') == 'stock.backorder.confirmation':
            self.assertTrue(backorder, "Unexpected backorder wizard")
            wizard = Form(self.env['stock.backorder.confirmation'].with_user(self.stock_user)
                          .with_context(res['context'])).save()
            if backorder == 'create':
                wizard.process()
            else:
                wizard.process_cancel_backorder()
        else:
            self.assertFalse(backorder, "Expected a backorder wizard")

    def _qty_in_stock(self):
        return self.product.with_context(location=self.stock_location.id).qty_available

    # Phần lõi của kịch bản bắt buộc 1 (hoá đơn giảm và hoàn tiền nằm ở module _refund)
    def test_01_full_core_flow(self):
        self._cancel_invoice()
        self.assertEqual(self._qty_in_stock(), 5)
        request = self._approved_request(qty=2)

        picking = self._create_return(request)
        self.assertEqual(picking.picking_type_code, 'incoming')
        self.assertEqual(picking.return_request_id, request)
        self.assertEqual(request.picking_ids, picking)
        self.assertEqual(request.picking_count, 1)
        self.assertEqual(picking.move_ids.product_uom_qty, 2)
        self.assertTrue(picking.move_ids.to_refund)
        self.assertEqual(picking.move_ids.sale_line_id, self.so_line)
        self.assertEqual(request.state, 'approved', "Creating the picking changes nothing yet")

        self._validate(picking, 2)
        self.assertEqual(picking.state, 'done')
        self.assertEqual(request.state, 'received')
        self.assertEqual(request.holder, 'account')
        self.assertIn(self.accountant, request.activity_ids.user_id)

        # Kho và số lượng: chứng từ của Odoo đã làm, mình không tự cộng
        self.assertEqual(self._qty_in_stock(), 7)
        self.assertEqual(self.so_line.qty_delivered, 3)
        line = request.line_ids
        self.assertEqual(line.qty_received, 2)
        self.assertEqual(line.qty_diff, 0)
        # Đã nhận rồi thì không còn bị trừ hai lần: còn trả được 3
        self.assertEqual(line.qty_returnable, 3)

        # Kế toán đọc được yêu cầu và các dòng, rồi hoàn tất
        lines_as_accountant = request.with_user(self.accountant).line_ids
        self.assertEqual(lines_as_accountant.qty_received, 2)
        request.with_user(self.accountant).action_done()
        self.assertEqual(request.state, 'done')
        self.assertEqual(request.holder, 'none')
        self.assertFalse(request.activity_ids)

    def test_02_backorder_waits_for_all_pickings(self):
        request = self._approved_request(qty=2)
        picking = self._create_return(request)
        self._validate(picking, 1, backorder='create')
        self.assertEqual(request.state, 'approved')
        self.assertEqual(len(request.picking_ids), 2)
        backorder = request.picking_ids - picking
        self.assertEqual(backorder.backorder_id, picking)
        self.assertEqual(backorder.return_request_id, request)
        self.assertEqual(request.line_ids.qty_received, 1)

        self._validate(backorder, 1)
        self.assertEqual(request.state, 'received')
        self.assertEqual(request.line_ids.qty_received, 2)
        self.assertEqual(request.line_ids.qty_diff, 0)
        self.assertEqual(self.so_line.qty_delivered, 3)

    def test_03_no_backorder(self):
        request = self._approved_request(qty=2)
        picking = self._create_return(request)
        self._validate(picking, 1, backorder='cancel')
        self.assertEqual(request.state, 'received')
        self.assertEqual(request.line_ids.qty_received, 1)
        self.assertEqual(request.line_ids.qty_diff, 1)
        self.assertEqual(self.so_line.qty_delivered, 4)

    def test_04_backorder_cancelled_later(self):
        request = self._approved_request(qty=2)
        picking = self._create_return(request)
        self._validate(picking, 1, backorder='create')
        backorder = request.picking_ids - picking
        backorder.with_user(self.stock_user).action_cancel()
        self.assertEqual(request.state, 'received')
        self.assertEqual(request.line_ids.qty_diff, 1)

    def test_05_cancel_approved_cancels_open_picking(self):
        request = self._approved_request(qty=2)
        picking = self._create_return(request)
        request.with_user(self.manager).action_cancel()
        self.assertEqual(request.state, 'cancel')
        self.assertEqual(picking.state, 'cancel')
        self.assertEqual(self.so_line.qty_delivered, 5)

    def test_06_cancel_blocked_when_goods_received(self):
        request = self._approved_request(qty=2)
        picking = self._create_return(request)
        self._validate(picking, 1, backorder='create')
        backorder = request.picking_ids - picking
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_cancel()
        self.assertEqual(request.state, 'approved')
        self.assertNotEqual(backorder.state, 'cancel')

    def test_07_create_return_checks(self):
        request = self._submitted_request(qty=2)
        with self.assertRaises(UserError):
            request.with_user(self.stock_user).action_create_return()
        request.with_user(self.manager).action_approve()
        self._create_return(request)
        with self.assertRaises(UserError):
            request.with_user(self.stock_user).action_create_return()

    def test_08_order_with_two_deliveries_is_refused(self):
        so = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {'product_id': self.product.id, 'product_uom_qty': 3})],
        })
        so.action_confirm()
        self._validate(so.picking_ids, 2, backorder='create')
        self._validate(so.picking_ids.filtered(lambda p: p.state != 'done'), 1)
        request = self._create_request(self.cskh, qty=1, so=so)
        request.with_user(self.cskh).action_submit()
        request.with_user(self.manager).action_approve()
        with self.assertRaises(UserError):
            request.with_user(self.stock_user).action_create_return()

    def test_09_return_of_return_is_not_linked(self):
        request = self._approved_request(qty=2)
        picking = self._create_return(request)
        self._validate(picking, 2)
        wizard = Form(self.env['stock.return.picking'].with_user(self.stock_user).with_context(
            active_id=picking.id, active_ids=picking.ids, active_model='stock.picking')).save()
        new_picking_id, _type = wizard._create_returns()
        new_picking = self.env['stock.picking'].browse(new_picking_id)
        self.assertFalse(new_picking.return_request_id)
        self.assertEqual(request.picking_ids, picking)
        self.assertEqual(request.state, 'received')

    def test_10_action_done_rights(self):
        self._cancel_invoice()
        request = self._approved_request(qty=2)
        with self.assertRaises(UserError):
            request.with_user(self.accountant).action_done()
        picking = self._create_return(request)
        self._validate(picking, 2)
        with self.assertRaises(AccessError):
            request.with_user(self.cskh).action_done()
        with self.assertRaises(AccessError):
            request.with_user(self.stock_user).action_done()
        request.with_user(self.manager).action_done()
        self.assertEqual(request.state, 'done')

    def test_11_smart_button(self):
        request = self._approved_request(qty=2)
        picking = self._create_return(request)
        action = request.with_user(self.stock_user).action_view_pickings()
        self.assertEqual(action['res_id'], picking.id)
        self.assertEqual(action['domain'], [('return_request_id', '=', request.id)])

    def test_12_create_return_fails_when_delivery_already_returned(self):
        # Duyệt trả 2, nhưng trước khi kho bấm thì có người trả 4 hộp ngay trên phiếu xuất
        # bằng nút Return của Odoo: phiếu xuất chỉ còn trả được 1.
        request = self._approved_request(qty=2)
        delivery = self.so.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing')
        wizard = Form(self.env['stock.return.picking'].with_user(self.stock_user).with_context(
            active_id=delivery.id, active_ids=delivery.ids, active_model='stock.picking')).save()
        wizard.product_return_moves.quantity = 4
        direct_id, _type = wizard._create_returns()
        self._validate(self.env['stock.picking'].browse(direct_id), 4)
        self.assertEqual(self.so_line.qty_delivered, 1)
        with self.assertRaises(UserError):
            request.with_user(self.stock_user).action_create_return()
        self.assertFalse(request.picking_ids)
        self.assertEqual(request.state, 'approved')
