from odoo import Command
from odoo.tests import Form, TransactionCase, new_test_user


class TestSaleReturnCommon(TransactionCase):
    """Dữ liệu chung theo ví dụ PDF C.2.3 / C.6.9.

    Quán A mua 5 hộp trà, 100.000/hộp, đã giao đủ 5 và đã xuất hoá đơn (đã post).
    Phần dựng dữ liệu chạy bằng admin; các bước của quy trình trong test chạy bằng
    with_user của đúng vai.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.cskh = new_test_user(
            cls.env, login='test_cskh', name='CSKH 1',
            groups='training_sale_return.group_return_user')
        cls.cskh2 = new_test_user(
            cls.env, login='test_cskh2', name='CSKH 2',
            groups='training_sale_return.group_return_user')
        cls.manager = new_test_user(
            cls.env, login='test_ql', name='Quan ly',
            groups='sales_team.group_sale_manager,training_sale_return.group_return_manager')
        cls.manager2 = new_test_user(
            cls.env, login='test_ql2', name='Quan ly 2',
            groups='sales_team.group_sale_manager,training_sale_return.group_return_manager')
        cls.stock_user = new_test_user(
            cls.env, login='test_kho', name='Kho', groups='stock.group_stock_user')
        cls.accountant = new_test_user(
            cls.env, login='test_kt', name='Ke toan', groups='account.group_account_invoice')

        cls.reason = cls.env.ref('training_sale_return.reason_damaged')
        cls.stock_location = cls.env.ref('stock.stock_location_stock')
        cls.product = cls.env['product.product'].create({
            'name': 'Hộp trà',
            'detailed_type': 'product',
            'invoice_policy': 'delivery',
            'list_price': 100000,
            'standard_price': 60000,
        })
        cls.env['stock.quant']._update_available_quantity(cls.product, cls.stock_location, 10)
        cls.partner = cls.env['res.partner'].create({'name': 'Quán A'})
        cls.so = cls._create_delivered_order(qty=5)
        cls.so_line = cls.so.order_line

    @classmethod
    def _create_delivered_order(cls, qty=5, invoice=True):
        so = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [Command.create({
                'product_id': cls.product.id,
                'product_uom_qty': qty,
                'price_unit': 100000,
            })],
        })
        so.action_confirm()
        delivery = so.picking_ids
        delivery.move_ids.quantity_done = qty
        delivery.button_validate()
        if invoice:
            so._create_invoices().action_post()
        return so

    def _cancel_invoice(self):
        """Test của lõi không bàn tới hoá đơn giảm. Huỷ hoá đơn bán để nếu module _refund
        đang cài thì yêu cầu cũng không đòi hoá đơn giảm khi Hoàn tất."""
        invoices = self.so.invoice_ids
        invoices.button_draft()
        invoices.button_cancel()

    def _submitted_request(self, user=None, qty=2.0):
        request = self._create_request(user or self.cskh, qty=qty)
        request.with_user(user or self.cskh).action_submit()
        return request

    def _reject(self, request, user, reason):
        action = request.with_user(user).action_open_reject_wizard()
        Wizard = self.env['sale.return.request.reject'].with_user(user)
        with Form(Wizard.with_context(**action['context'])) as wizard:
            wizard.reason = reason
        return wizard.save().action_confirm()

    def _create_request(self, user, qty=2.0, so=None):
        so = so or self.so
        return self.env['sale.return.request'].with_user(user).create({
            'sale_order_id': so.id,
            'reason_id': self.reason.id,
            'line_ids': [Command.create({
                'sale_line_id': so.order_line[0].id,
                'qty_request': qty,
            })],
        })
