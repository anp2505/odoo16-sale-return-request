
from psycopg2 import IntegrityError

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import TestSaleReturnCommon


@tagged('post_install', '-at_install')
class TestSaleReturnModel(TestSaleReturnCommon):
    """Bước 1: model, dữ liệu, quyền."""

    def test_00_setup_delivered_and_invoiced(self):
        self.assertEqual(self.so.state, 'sale')
        self.assertEqual(self.so_line.qty_delivered, 5)
        self.assertEqual(self.so_line.qty_invoiced, 5)

    def test_01_sequence_name(self):
        request = self._create_request(self.cskh)
        year = fields.Date.today().year
        self.assertRegex(request.name, r'^RR/%s/\d{5}$' % year)
        other = self._create_request(self.cskh2)
        self.assertNotEqual(request.name, other.name)

    def test_02_holder_follows_state(self):
        request = self._create_request(self.cskh)
        expected = {
            'draft': 'cs', 'to_approve': 'manager', 'approved': 'stock',
            'received': 'account', 'done': 'none', 'rejected': 'cs', 'cancel': 'none',
        }
        for state, holder in expected.items():
            request.sudo().state = state  # dựng dữ liệu; luồng thật đi qua nút ở bước 3
            self.assertEqual(request.holder, holder, "state %s" % state)

    def test_03_defaults_and_related(self):
        request = self._create_request(self.cskh)
        self.assertEqual(request.state, 'draft')
        self.assertEqual(request.user_id, self.cskh)
        self.assertEqual(request.partner_id, self.partner)
        self.assertEqual(request.company_id, self.so.company_id)
        line = request.line_ids
        self.assertEqual(line.product_id, self.product)
        self.assertEqual(line.qty_delivered, 5)
        self.assertEqual(line.price_unit, 100000)

    def test_04_qty_returnable_counts_other_open_requests(self):
        request_a = self._create_request(self.cskh, qty=2)
        # CSKH 2 không thấy yêu cầu của CSKH 1 nhưng vẫn phải bị trừ số đó.
        request_b = self._create_request(self.cskh2, qty=1)
        self.assertEqual(request_b.line_ids.qty_returnable, 3)
        self.assertEqual(request_a.line_ids.qty_returnable, 4)

        # Yêu cầu đã received: qty_delivered tự giảm rồi, không trừ thêm lần nữa.
        request_a.sudo().state = 'received'
        request_b.line_ids.invalidate_recordset(['qty_returnable'])
        self.assertEqual(request_b.line_ids.qty_returnable, 5)

        request_a.sudo().state = 'cancel'
        request_b.line_ids.invalidate_recordset(['qty_returnable'])
        self.assertEqual(request_b.line_ids.qty_returnable, 5)

    def test_05_price_subtotal_with_discount(self):
        self.so_line.discount = 10
        request = self._create_request(self.cskh, qty=2)
        self.assertAlmostEqual(request.line_ids.price_subtotal, 180000)
        self.assertAlmostEqual(request.amount_total, 180000)

    def test_06_record_rules(self):
        own = self._create_request(self.cskh)
        other = self._create_request(self.cskh2)
        Request = self.env['sale.return.request']
        # Chỉ xét đơn của test: DB có thể đã có yêu cầu thật (dữ liệu demo).
        domain = [('sale_order_id', '=', self.so.id)]
        self.assertEqual(Request.with_user(self.cskh).search(domain), own)
        self.assertEqual(Request.with_user(self.cskh2).search(domain), other)
        self.assertEqual(Request.with_user(self.manager).search(domain), own | other)

    def test_07_negative_qty_constraint(self):
        request = self._create_request(self.cskh)
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError), self.cr.savepoint():
            request.line_ids.qty_request = -1
            request.line_ids.flush_recordset()

    def test_08_same_order_line_twice(self):
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError), self.cr.savepoint():
            self.env['sale.return.request'].with_user(self.cskh).create({
                'sale_order_id': self.so.id,
                'reason_id': self.reason.id,
                'line_ids': [
                    Command.create({'sale_line_id': self.so_line.id, 'qty_request': 1}),
                    Command.create({'sale_line_id': self.so_line.id, 'qty_request': 1}),
                ],
            }).flush_recordset()

    def test_09_lines_locked_outside_draft(self):
        request = self._create_request(self.cskh)
        request.sudo().state = 'to_approve'
        with self.assertRaises(UserError):
            request.line_ids.with_user(self.cskh).qty_request = 1
        with self.assertRaises(UserError):
            request.line_ids.with_user(self.cskh).unlink()

    def test_10_reason_data(self):
        reasons = self.env.ref('training_sale_return.reason_damaged') \
            | self.env.ref('training_sale_return.reason_wrong_item') \
            | self.env.ref('training_sale_return.reason_changed_mind')
        self.assertEqual(len(reasons), 3)
        self.assertTrue(all(reasons.mapped('active')))

    def test_11_lines_editable_in_draft(self):
        request = self._create_request(self.cskh)
        request.line_ids.with_user(self.cskh).qty_request = 1
        self.assertEqual(request.line_ids.qty_request, 1)
        request.line_ids.with_user(self.cskh).unlink()
        self.assertFalse(request.line_ids)
