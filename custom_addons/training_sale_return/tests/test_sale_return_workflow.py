from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import TestSaleReturnCommon


@tagged('post_install', '-at_install')
class TestSaleReturnWorkflow(TestSaleReturnCommon):
    """Bước 3: gửi duyệt, duyệt, từ chối, sửa lại, huỷ. Mỗi bước chạy bằng đúng vai."""

    def test_01_submit_creates_activity_for_approver(self):
        request = self._submitted_request()
        self.assertEqual(request.state, 'to_approve')
        self.assertEqual(request.holder, 'manager')
        approvers = request.activity_ids.user_id
        self.assertTrue(approvers)
        self.assertNotIn(self.cskh, approvers)
        managers = self.env.ref('training_sale_return.group_return_manager').users
        self.assertTrue(approvers <= managers)

    def test_02_approve(self):
        request = self._submitted_request()
        request.with_user(self.manager).action_approve()
        self.assertEqual(request.state, 'approved')
        self.assertEqual(request.holder, 'stock')
        self.assertEqual(request.approver_id, self.manager)
        self.assertTrue(request.date_approve)
        self.assertFalse(request.activity_ids, "Approval activity must be closed")

    # Kịch bản bắt buộc 2: người tạo tự duyệt yêu cầu của mình
    def test_03_cannot_approve_own_request(self):
        request = self._submitted_request(user=self.manager)
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_approve()
        self.assertEqual(request.state, 'to_approve')
        # Quản lý khác thì duyệt được
        request.with_user(self.manager2).action_approve()
        self.assertEqual(request.state, 'approved')

    def test_04_only_manager_can_approve_or_reject(self):
        request = self._submitted_request()
        with self.assertRaises(AccessError):
            request.with_user(self.cskh).action_approve()
        with self.assertRaises(AccessError):
            request.with_user(self.cskh).action_open_reject_wizard()
        # Gọi thẳng wizard (không qua nút): CSKH không có quyền trên model wizard
        with self.assertRaises(AccessError):
            self.env['sale.return.request.reject'].with_user(self.cskh).create({
                'request_id': request.id, 'reason': 'x'})

    # Kịch bản bắt buộc 3: gửi duyệt số lớn hơn số còn trả được
    def test_05_cannot_submit_more_than_returnable(self):
        request = self._create_request(self.cskh, qty=6)
        with self.assertRaises(UserError):
            request.with_user(self.cskh).action_submit()
        self.assertEqual(request.state, 'draft')
        # Yêu cầu khác đang mở 3 hộp (của CSKH khác) thì chỉ còn trả được 2
        self._create_request(self.cskh2, qty=3)
        request.line_ids.with_user(self.cskh).qty_request = 3
        with self.assertRaises(UserError):
            request.with_user(self.cskh).action_submit()
        request.line_ids.with_user(self.cskh).qty_request = 2
        request.with_user(self.cskh).action_submit()
        self.assertEqual(request.state, 'to_approve')

    def test_06_submit_checks(self):
        empty = self._create_request(self.cskh, qty=0)
        with self.assertRaises(UserError):
            empty.with_user(self.cskh).action_submit()
        request = self._submitted_request()
        with self.assertRaises(UserError):
            request.with_user(self.cskh).action_submit()
        request.with_user(self.manager).action_approve()
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_approve()

    # Kịch bản bắt buộc 4: từ chối có lý do, sửa lại, gửi duyệt lần nữa
    def test_07_reject_edit_again_resubmit(self):
        request = self._submitted_request()
        self._reject(request, self.manager, 'Hết hạn đổi trả')
        self.assertEqual(request.state, 'rejected')
        self.assertEqual(request.holder, 'cs')
        self.assertEqual(request.reject_reason, 'Hết hạn đổi trả')
        self.assertFalse(request.activity_ids)
        self.assertIn('Hết hạn đổi trả', request.message_ids[0].body)

        # Từ chối rồi thì không duyệt được nữa
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_approve()

        request.with_user(self.cskh).action_reset_draft()
        self.assertEqual(request.state, 'draft')
        self.assertFalse(request.reject_reason)
        request.line_ids.with_user(self.cskh).qty_request = 1
        request.with_user(self.cskh).action_submit()
        self.assertEqual(request.state, 'to_approve')
        request.with_user(self.manager).action_approve()
        self.assertEqual(request.state, 'approved')

    def test_08_reset_draft_only_from_rejected(self):
        request = self._submitted_request()
        with self.assertRaises(UserError):
            request.with_user(self.cskh).action_reset_draft()

    def test_09_direct_write_of_workflow_fields_is_blocked(self):
        # Ẩn nút không chặn được RPC: write/create thẳng cũng phải bị chặn.
        request = self._submitted_request(user=self.manager)
        Request = self.env['sale.return.request']
        for vals in ({'state': 'approved'}, {'user_id': self.cskh.id},
                     {'approver_id': self.manager2.id}, {'reject_reason': 'x'}):
            with self.assertRaises(UserError):
                request.with_user(self.manager).write(vals)
        with self.assertRaises(UserError):
            Request.with_user(self.manager).create({
                'sale_order_id': self.so.id, 'reason_id': self.reason.id, 'state': 'approved'})
        with self.assertRaises(UserError):
            Request.with_user(self.manager).create({
                'sale_order_id': self.so.id, 'reason_id': self.reason.id,
                'user_id': self.cskh.id})
        self.assertEqual(request.state, 'to_approve')
        self.assertEqual(request.user_id, self.manager)
        # Field thường vẫn sửa được
        request.with_user(self.manager).note = 'Hộp móp'
        self.assertEqual(request.note, 'Hộp móp')

    def test_10_cancel_rights_by_state(self):
        # draft: người tạo huỷ được
        request = self._create_request(self.cskh)
        request.with_user(self.cskh).action_cancel()
        self.assertEqual(request.state, 'cancel')
        self.assertEqual(request.holder, 'none')
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_cancel()

        # to_approve: người tạo rút lại được, activity duyệt bị xoá
        request = self._submitted_request()
        request.with_user(self.cskh).action_cancel()
        self.assertEqual(request.state, 'cancel')
        self.assertFalse(request.activity_ids)

        # approved: CSKH không huỷ được, manager huỷ được
        request = self._submitted_request()
        request.with_user(self.manager).action_approve()
        with self.assertRaises(AccessError):
            request.with_user(self.cskh).action_cancel()
        request.with_user(self.manager).action_cancel()
        self.assertEqual(request.state, 'cancel')

        # rejected: người tạo huỷ được
        request = self._submitted_request()
        self._reject(request, self.manager, 'Không đúng chính sách')
        request.with_user(self.cskh).action_cancel()
        self.assertEqual(request.state, 'cancel')

    def test_11_cancel_blocked_after_received(self):
        request = self._submitted_request()
        request.with_user(self.manager).action_approve()
        request._workflow_write({'state': 'received'})
        with self.assertRaises(UserError):
            request.with_user(self.manager).action_cancel()

    def test_12_copy_resets_workflow(self):
        request = self._submitted_request()
        request.with_user(self.manager).action_approve()
        # CSKH khác không thấy yêu cầu này (record rule), nên cho quản lý 2 copy.
        copy = request.with_user(self.manager2).copy()
        self.assertEqual(copy.state, 'draft')
        self.assertEqual(copy.user_id, self.manager2)
        self.assertFalse(copy.approver_id)
        self.assertEqual(len(copy.line_ids), 1)

    def test_13_stock_and_accountant_cannot_cancel_or_reset_requests(self):
        # Kho và kế toán có quyền ghi yêu cầu (ACL) và không bị rule "chỉ của mình",
        # nên chỉ còn kiểm tra trong Python chặn được họ.
        pending = self._submitted_request()
        rejected = self._submitted_request()
        self._reject(rejected, self.manager, 'Không đúng chính sách')
        for user in (self.stock_user, self.accountant):
            with self.assertRaises(AccessError):
                pending.with_user(user).action_cancel()
            with self.assertRaises(AccessError):
                rejected.with_user(user).action_reset_draft()
            with self.assertRaises(AccessError):
                rejected.with_user(user).action_cancel()
        self.assertEqual(pending.state, 'to_approve')
        self.assertEqual(rejected.state, 'rejected')

    def test_14_reject_wizard(self):
        request = self._submitted_request()
        Wizard = self.env['sale.return.request.reject'].with_user(self.manager)
        # Mở từ nút: active_id đủ để điền sẵn yêu cầu
        defaults = Wizard.with_context(
            active_model='sale.return.request', active_id=request.id).default_get(['request_id'])
        self.assertEqual(defaults['request_id'], request.id)
        # Người không phải quản lý không xác nhận được dù cầm được wizard
        wizard = Wizard.create({'request_id': request.id, 'reason': 'Quá hạn'})
        with self.assertRaises(AccessError):
            wizard.with_user(self.cskh).action_confirm()
        self.assertEqual(request.state, 'to_approve')
        wizard.action_confirm()
        self.assertEqual(request.state, 'rejected')
        self.assertEqual(request.reject_reason, 'Quá hạn')
