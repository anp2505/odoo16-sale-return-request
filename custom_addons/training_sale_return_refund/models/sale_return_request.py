from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from .account_move import REFUND_READ_GROUPS

# Chỉ kế toán và quản lý đổi được hình thức xử lý. Kho có quyền ghi yêu cầu (ACL của lõi),
# nên cần chặn ở mức field.
REFUND_WRITE_GROUPS = 'account.group_account_invoice,training_sale_return.group_return_manager'

PAID_STATES = ('paid', 'in_payment')


class SaleReturnRequest(models.Model):
    _inherit = 'sale.return.request'

    credit_note_ids = fields.One2many(
        'account.move', 'return_request_id', string='Credit Notes', readonly=True,
        groups=REFUND_READ_GROUPS)
    credit_note_count = fields.Integer(
        string='Credit Note Count', compute='_compute_credit_note_count', groups=REFUND_READ_GROUPS)
    credit_note_required = fields.Boolean(
        string='Credit Note Required', compute='_compute_credit_note_required',
        groups=REFUND_READ_GROUPS,
        help="False when there is nothing left to credit: no returned line is invoiced beyond "
             "its delivered quantity (order never invoiced, or invoiced for less than what is kept).")
    refund_status = fields.Selection([
        ('none', 'Not Created'),
        ('not_required', 'Not Required'),
        ('draft', 'Draft'),
        ('to_pay', 'Waiting Refund'),
        ('done', 'Refunded'),
    ], string='Refund Status', compute='_compute_refund_status', groups=REFUND_READ_GROUPS)
    refund_method = fields.Selection([
        ('refund', 'Refund'),
        ('offset', 'Offset Against Invoice'),
    ], string='Refund Method', compute='_compute_refund_method', store=True, readonly=False,
        tracking=True, groups=REFUND_WRITE_GROUPS,
        help="Suggested from the payment status of the original invoice. The accountant can change it.")

    # ------------------------------------------------------------------
    # Tính toán
    # ------------------------------------------------------------------

    def _get_original_invoices(self):
        """Hoá đơn bán đã vào sổ của các dòng trong yêu cầu."""
        self.ensure_one()
        return self.line_ids.sale_line_id.invoice_lines.move_id.filtered(
            lambda m: m.move_type == 'out_invoice' and m.state == 'posted')

    def _get_open_credit_notes(self):
        self.ensure_one()
        return self.credit_note_ids.filtered(lambda m: m.state != 'cancel')

    @api.depends('credit_note_ids')
    def _compute_credit_note_count(self):
        for rec in self:
            rec.credit_note_count = len(rec.credit_note_ids)

    @api.depends('line_ids.sale_line_id.invoice_lines.move_id.state',
                 'line_ids.sale_line_id.qty_to_invoice')
    def _compute_credit_note_required(self):
        # qty_to_invoice < 0: đã xuất hoá đơn nhiều hơn số còn giữ lại. Chỉ cần có hoá đơn đã vào sổ
        # thì chưa đủ: hoá đơn gốc chỉ xuất 3/5 mà trả 2 thì không có gì để giảm, nếu vẫn bắt buộc
        # thì yêu cầu kẹt ở "received". Sau khi hoá đơn giảm vào sổ số này về 0, nhưng lúc đó
        # đã có hoá đơn giảm nên action_done kiểm theo hoá đơn giảm.
        for rec in self:
            rec.credit_note_required = bool(rec._get_original_invoices()) and any(
                l.qty_to_invoice < 0 for l in rec.line_ids.sale_line_id)

    @api.depends('state', 'credit_note_required', 'credit_note_ids.state',
                 'credit_note_ids.payment_state')
    def _compute_refund_status(self):
        for rec in self:
            notes = rec._get_open_credit_notes()
            if not notes:
                rec.refund_status = (
                    'not_required' if rec.state == 'received' and not rec.credit_note_required
                    else 'none')
            elif any(m.state == 'draft' for m in notes):
                rec.refund_status = 'draft'
            elif all(m.payment_state in PAID_STATES for m in notes):
                rec.refund_status = 'done'
            else:
                rec.refund_status = 'to_pay'

    @api.depends('state', 'sale_order_id')
    def _compute_refund_method(self):
        # Chỉ gợi ý một lần khi yêu cầu sang "received", không đè lựa chọn tay của kế toán.
        # Field lưu nên Odoo tính bằng sudo: kho validate phiếu vẫn kích được mà không cần quyền kế toán.
        for rec in self:
            method = rec.refund_method
            if rec.state == 'received' and not method:
                invoices = rec._get_original_invoices()
                paid = invoices and all(m.payment_state in PAID_STATES for m in invoices)
                method = 'refund' if paid else 'offset'
            rec.refund_method = method

    # ------------------------------------------------------------------
    # Nút của kế toán
    # ------------------------------------------------------------------

    def action_create_credit_note(self):
        """Nút "Create Credit Note": lập hoá đơn giảm bằng chính nút Create Invoice của đơn bán,
        chỉ lấy dòng của yêu cầu (xem sale.order._get_invoiceable_lines)."""
        if not self.env.user.has_group('account.group_account_invoice'):
            raise AccessError(_("Only accountants can create credit notes."))
        self.ensure_one()
        self._check_state(['received'], _("A credit note can only be created for a received request."))
        if self._get_open_credit_notes():
            raise UserError(_("A credit note already exists for %s. Cancel it first to create another.", self.name))
        wrong_policy = self.line_ids.product_id.filtered(lambda p: p.invoice_policy != 'delivery')
        if wrong_policy:
            raise UserError(_(
                "Set the invoicing policy to \"Delivered quantities\" on these products first, "
                "otherwise returned goods do not reduce the quantity to invoice:\n%s",
                "\n".join("- %s" % name for name in wrong_policy.mapped('display_name'))))
        if not self.credit_note_required:
            raise UserError(_(
                "There is nothing to credit for %s: the returned lines were never invoiced, or "
                "were invoiced for no more than the quantity kept. You can mark the request as done.",
                self.name))

        moves = self.sale_order_id.with_context(return_request_id=self.id)._create_invoices(final=True)
        moves.return_request_id = self
        self.activity_feedback(['mail.mail_activity_data_todo'])  # kế toán đã bắt tay vào việc
        self.message_post(body=_("Credit note created: %s", ", ".join(moves.mapped('name'))))
        return self._get_credit_notes_action(moves)

    def action_view_credit_notes(self):
        self.ensure_one()
        return self._get_credit_notes_action(self.credit_note_ids)

    def _get_credit_notes_action(self, moves):
        action = self.env['ir.actions.act_window']._for_xml_id('account.action_move_out_refund_type')
        action['domain'] = [('id', 'in', moves.ids)]
        if len(moves) == 1:
            action.update({
                'view_mode': 'form',
                'views': [(self.env.ref('account.view_move_form').id, 'form')],
                'res_id': moves.id,
            })
        return action

    # ------------------------------------------------------------------
    # Hoàn tất: đè hàm của module lõi
    # ------------------------------------------------------------------

    def _check_credit_note_settled(self):
        self.ensure_one()
        notes = self._get_open_credit_notes()
        if not notes:
            if self.credit_note_required:
                raise UserError(_("Please create and confirm the credit note first."))
            return  # đơn chưa xuất hoá đơn: không có gì để giảm (notes/buoc1_cau_hoi_BA.md câu 1)
        if any(m.state == 'draft' for m in notes):
            raise UserError(_("Please confirm or cancel the draft credit note first."))
        if any(m.payment_state not in PAID_STATES for m in notes):
            raise UserError(_("The credit note is not refunded or reconciled yet."))
        if not self.refund_method:
            raise UserError(_("Please choose the refund method first."))

    def action_done(self):
        # Trước super(): lỗi thì lõi chưa đổi trạng thái. Kiểm quyền trước, để người không có
        # quyền nhận AccessError chứ không phải lỗi hoá đơn. Sai trạng thái thì để lõi báo.
        self._check_done_rights()
        for rec in self.filtered(lambda r: r.state == 'received'):
            rec._check_credit_note_settled()
        return super().action_done()
