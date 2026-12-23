from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, new_test_user, tagged

from .common import TestSaleReturnCommon


@tagged('post_install', '-at_install')
class TestSaleReturnUi(TestSaleReturnCommon):
    """Bước 2: nút Return Request trên đơn bán, form, smart button."""

    def test_01_return_request_needs_delivery(self):
        so = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [Command.create({'product_id': self.product.id, 'product_uom_qty': 3})],
        })
        # Đơn nháp: chưa xác nhận
        with self.assertRaises(UserError):
            so.with_user(self.cskh).action_open_return_request()
        # Đơn đã xác nhận nhưng chưa giao gì
        so.action_confirm()
        with self.assertRaises(UserError):
            so.with_user(self.cskh).action_open_return_request()

    def test_02_open_form_from_order_and_save(self):
        action = self.so.with_user(self.cskh).action_open_return_request()
        self.assertEqual(action['res_model'], 'sale.return.request')
        Request = self.env['sale.return.request'].with_user(self.cskh)
        with Form(Request.with_context(**action['context'])) as form:
            self.assertEqual(form.sale_order_id, self.so)
            self.assertEqual(len(form.line_ids), 1)
            form.reason_id = self.reason
            with form.line_ids.edit(0) as line:
                self.assertEqual(line.qty_returnable, 5)
                line.qty_request = 2
        request = form.save()
        self.assertEqual(request.state, 'draft')
        self.assertEqual(request.user_id, self.cskh)
        self.assertEqual(request.line_ids.sale_line_id, self.so_line)
        self.assertEqual(request.line_ids.qty_request, 2)
        self.assertAlmostEqual(request.amount_total, 200000)
        self.assertEqual(self.so.with_user(self.cskh).return_request_count, 1)

    def test_03_discard_leaves_no_record(self):
        self.so.with_user(self.cskh).action_open_return_request()
        self.assertFalse(self.env['sale.return.request'].search([('sale_order_id', '=', self.so.id)]))

    def test_04_smart_button(self):
        request = self._create_request(self.cskh)
        action = self.so.with_user(self.cskh).action_view_return_requests()
        self.assertEqual(action['res_id'], request.id)
        self._create_request(self.cskh)
        action = self.so.with_user(self.cskh).action_view_return_requests()
        self.assertFalse(action.get('res_id'))
        self.assertEqual(action['view_mode'], 'kanban,tree,form')
        self.assertEqual(
            self.env['sale.return.request'].with_user(self.cskh).search(action['domain']),
            self.so.return_request_ids)

    def test_05_salesman_without_return_group_opens_order(self):
        # Nhân viên bán hàng không thuộc nhóm trả hàng vẫn mở được form đơn bán
        # (field return_request_count có groups nên bị bỏ khỏi view của họ).
        salesman = new_test_user(
            self.env, login='sale_only', groups='sales_team.group_sale_salesman_all_leads')
        form = Form(self.so.with_user(salesman))
        self.assertEqual(form.partner_id, self.partner)

    def test_06_picking_form_for_stock_user(self):
        form = Form(self.so.picking_ids.with_user(self.stock_user))
        self.assertFalse(form.return_request_id)
