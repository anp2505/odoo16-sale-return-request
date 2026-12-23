import json

from odoo import Command
from odoo.exceptions import AccessError
from odoo.http import Request
from odoo.tests import HttpCase, tagged

from odoo.addons.training_sale_return.tests.common import TestSaleReturnCommon


@tagged('post_install', '-at_install')
class TestSaleReturnPortal(TestSaleReturnCommon, HttpCase):
    """Khách gửi yêu cầu trả hàng trên portal; vẫn phải qua Return Manager duyệt."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        portal_group = cls.env.ref('base.group_portal')
        Users = cls.env['res.users'].with_context(no_reset_password=True)
        cls.portal_user = Users.create({
            'name': 'Khach A', 'login': 'test_khach', 'password': 'test_khach',
            'email': 'khach@example.com',
            'partner_id': cls.partner.id,
            'groups_id': [Command.set([portal_group.id])],
        })
        cls.partner2 = cls.env['res.partner'].create({'name': 'Quán B'})
        cls.portal_user2 = Users.create({
            'name': 'Khach B', 'login': 'test_khach2', 'password': 'test_khach2',
            'email': 'khach2@example.com',
            'partner_id': cls.partner2.id,
            'groups_id': [Command.set([portal_group.id])],
        })
        # Đơn refund có thể đã cài: không để hoá đơn bán ảnh hưởng (portal không bàn tới hoá đơn)
        cls.url_form = '/my/orders/%s/return' % cls.so.id
        cls.url_submit = cls.url_form + '/submit'

    # ------------------------------------------------------------------

    def _post(self, url, data=None):
        data = dict(data or {}, csrf_token=Request.csrf_token(self))
        return self.url_open(url, data=data)

    def _submit(self, qty=2, **extra):
        data = {'qty_%s' % self.so_line.id: str(qty), 'reason_id': str(self.reason.id)}
        data.update(extra)
        return self._post(self.url_submit, data)

    def _requests(self):
        self.env.invalidate_all()
        return self.env['sale.return.request'].search([('sale_order_id', '=', self.so.id)])

    def _portal_submit(self, qty=2):
        self.authenticate('test_khach', 'test_khach')
        response = self._submit(qty)
        self.assertEqual(response.status_code, 200)
        return self._requests()

    # ------------------------------------------------------------------

    def test_01_customer_submits_request(self):
        self.authenticate('test_khach', 'test_khach')
        form = self.url_open(self.url_form)
        self.assertEqual(form.status_code, 200)
        self.assertIn('Quantity to return', form.text)

        response = self._submit(qty=2, note='Hộp bị móp')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Waiting for approval', response.text)

        request = self._requests()
        self.assertEqual(len(request), 1)
        self.assertEqual(request.state, 'to_approve')
        self.assertEqual(request.origin, 'portal')
        self.assertEqual(request.user_id, self.portal_user)
        self.assertEqual(request.partner_id, self.partner)
        self.assertEqual(request.reason_id, self.reason)
        self.assertEqual(request.note, 'Hộp bị móp')
        self.assertEqual(request.line_ids.sale_line_id, self.so_line)
        self.assertEqual(request.line_ids.qty_request, 2)
        # Return Manager nhận activity duyệt, khách thì không
        assignees = request.activity_ids.user_id
        self.assertIn(self.manager, assignees)
        self.assertNotIn(self.portal_user, assignees)

    def test_02_over_quantity_is_refused(self):
        self.authenticate('test_khach', 'test_khach')
        response = self._submit(qty=6)
        self.assertEqual(response.status_code, 200)
        self.assertIn('returnable quantity', response.text)
        self.assertFalse(self._requests(), "A refused submission must not leave a draft behind")

    def test_03_invalid_input_is_refused(self):
        self.authenticate('test_khach', 'test_khach')
        for data in (
            {'qty_%s' % self.so_line.id: '0', 'reason_id': str(self.reason.id)},   # không có số
            {'qty_%s' % self.so_line.id: 'abc', 'reason_id': str(self.reason.id)},  # không phải số
            {'qty_%s' % self.so_line.id: '-1', 'reason_id': str(self.reason.id)},   # số âm
            {'qty_%s' % self.so_line.id: '1'},                                       # thiếu lý do
            {'qty_%s' % self.so_line.id: '1', 'reason_id': '99999999'},              # lý do không có
        ):
            response = self._post(self.url_submit, data)
            self.assertEqual(response.status_code, 200)
            self.assertIn('alert-danger', response.text, data)
        self.assertFalse(self._requests())

    def test_04_other_customer_has_no_access(self):
        request = self._portal_submit()
        self.authenticate('test_khach2', 'test_khach2')
        # Đơn và yêu cầu của khách khác: đưa về /my, không lộ nội dung
        response = self.url_open(self.url_form)
        self.assertTrue(response.url.endswith('/my'), response.url)
        response = self._submit(qty=1)
        self.assertTrue(response.url.endswith('/my'), response.url)
        response = self.url_open('/my/returns/%s' % request.id)
        self.assertTrue(response.url.endswith('/my'), response.url)
        self.assertNotIn(request.name, response.text)
        self._post('/my/returns/%s/cancel' % request.id)
        self.assertEqual(self._requests().state, 'to_approve')
        self.assertEqual(len(self._requests()), 1)
        listing = self.url_open('/my/returns')
        self.assertNotIn(request.name, listing.text)

    def test_05_pages_and_counter(self):
        request = self._portal_submit()
        listing = self.url_open('/my/returns')
        self.assertEqual(listing.status_code, 200)
        self.assertIn(request.name, listing.text)
        detail = self.url_open('/my/returns/%s' % request.id)
        self.assertEqual(detail.status_code, 200)
        self.assertIn(request.name, detail.text)
        self.assertIn('o_portal_return_cancel', detail.text)
        home = self.url_open('/my/counters', data=json.dumps({'params': {'counters': ['return_count']}}),
                             headers={'Content-Type': 'application/json'})
        self.assertEqual(home.json()['result']['return_count'], 1)
        order = self.url_open('/my/orders/%s' % self.so.id)
        self.assertIn('o_sale_portal_request_return', order.text)

    def test_06_customer_cancels_only_while_waiting(self):
        request = self._portal_submit()
        self._post('/my/returns/%s/cancel' % request.id)
        self.assertEqual(self._requests().state, 'cancel')

        request2 = self._portal_submit()
        request2 = request2.filtered(lambda r: r.state == 'to_approve')
        self.assertEqual(len(request2), 1)
        request2.with_user(self.manager).action_approve()
        self._post('/my/returns/%s/cancel' % request2.id)
        self.assertEqual(self._requests().filtered(lambda r: r.id == request2.id).state, 'approved')

    def test_07_rejection_reason_is_shown(self):
        request = self._portal_submit()
        self._reject(request, self.manager, 'Quá hạn đổi trả')
        self.authenticate('test_khach', 'test_khach')
        detail = self.url_open('/my/returns/%s' % request.id)
        self.assertIn('Quá hạn đổi trả', detail.text)
        self.assertNotIn('o_portal_return_cancel', detail.text)

    def test_08_returnable_counts_open_requests(self):
        self.assertEqual([(l.id, q) for l, q in self.so.sudo()._get_portal_return_lines()],
                         [(self.so_line.id, 5)])
        self._portal_submit(qty=2)
        self.assertEqual([(l.id, q) for l, q in self.so.sudo()._get_portal_return_lines()],
                         [(self.so_line.id, 3)])
        # Còn 3: gửi 4 thì bị từ chối
        self.assertIn('alert-danger', self._submit(qty=4).text)
        self.assertEqual(len(self._requests()), 1)

    def test_09_portal_orm_access(self):
        request = self._portal_submit()
        self.env.invalidate_all()
        own = request.with_user(self.portal_user)
        self.assertEqual(own.name, request.name)  # đọc được yêu cầu của mình
        with self.assertRaises(AccessError):
            own.write({'note': 'sửa lén'})
        with self.assertRaises(AccessError):
            self.env['sale.return.request'].with_user(self.portal_user).create({
                'sale_order_id': self.so.id, 'reason_id': self.reason.id})
        with self.assertRaises(AccessError):
            request.with_user(self.portal_user2).read(['name'])
        with self.assertRaises(AccessError):
            own.action_approve()

    def test_10_staff_visibility_and_approval(self):
        request = self._portal_submit()
        backend = self._create_request(self.cskh2, qty=1)
        self.env.invalidate_all()
        Request = self.env['sale.return.request']
        # CSKH thấy yêu cầu của khách, không thấy yêu cầu của CSKH khác, và không sửa được
        seen = Request.with_user(self.cskh).search([('sale_order_id', '=', self.so.id)])
        self.assertIn(request, seen)
        self.assertNotIn(backend, seen)
        with self.assertRaises(AccessError):
            request.with_user(self.cskh).write({'note': 'x'})
        self.assertEqual(backend.origin, 'backend')
        # Manager duyệt được (người tạo là khách, không phải manager)
        request.with_user(self.manager).action_approve()
        self.assertEqual(request.state, 'approved')
        self.assertEqual(request.approver_id, self.manager)
