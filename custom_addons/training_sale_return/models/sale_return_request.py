from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare

# Yêu cầu "đang mở": số của chúng chưa được trừ vào qty_delivered của dòng đơn bán.
OPEN_STATES = ('draft', 'to_approve', 'approved')

# Các field chỉ được đổi qua nút của quy trình (action_*), không ghi thẳng được.
# Nếu không chặn, người tạo gọi thẳng write({'state': 'approved'}) qua RPC là lách được
# luật "không tự duyệt"; hoặc đổi user_id sang người khác rồi tự duyệt.
WORKFLOW_FIELDS = {'state', 'user_id', 'approver_id', 'date_approve', 'reject_reason'}

# Token đặt vào context bởi _workflow_write(). Là object Python nên không gửi được qua
# RPC (context RPC chỉ là JSON), và _workflow_write bắt đầu bằng "_" nên RPC không gọi được.
_WORKFLOW_TOKEN = object()

HOLDER_BY_STATE = {
    'draft': 'cs',
    'rejected': 'cs',
    'to_approve': 'manager',
    'approved': 'stock',
    'received': 'account',
}


class SaleReturnRequest(models.Model):
    _name = 'sale.return.request'
    _description = 'Sales Return Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(
        string='Number', required=True, readonly=True, copy=False, index=True,
        default='New')
    sale_order_id = fields.Many2one(
        'sale.order', string='Sales Order', required=True, index=True, tracking=True,
        ondelete='restrict', domain="[('state', '=', 'sale')]")
    partner_id = fields.Many2one(
        related='sale_order_id.partner_id', string='Customer', store=True)
    company_id = fields.Many2one(
        related='sale_order_id.company_id', string='Company', store=True, index=True)
    currency_id = fields.Many2one(related='sale_order_id.currency_id', string='Currency')
    user_id = fields.Many2one(
        'res.users', string='Requested By', required=True, readonly=True, tracking=True,
        copy=False, default=lambda self: self.env.user)
    approver_id = fields.Many2one(
        'res.users', string='Approved By', readonly=True, copy=False, tracking=True)
    date_request = fields.Datetime(
        string='Request Date', required=True, readonly=True, default=fields.Datetime.now)
    date_approve = fields.Datetime(string='Approval Date', readonly=True, copy=False)
    reason_id = fields.Many2one(
        'sale.return.reason', string='Return Reason', required=True, tracking=True)
    note = fields.Text(string='Notes')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('to_approve', 'To Approve'),
        ('approved', 'Approved'),
        ('received', 'Received'),
        ('done', 'Done'),
        ('rejected', 'Rejected'),
        ('cancel', 'Cancelled'),
    ], string='Status', required=True, default='draft', tracking=True, copy=False,
        index=True)
    holder = fields.Selection([
        ('cs', 'Customer Service'),
        ('manager', 'Sales Manager'),
        ('stock', 'Warehouse'),
        ('account', 'Accounting'),
        ('none', 'Nobody'),
    ], string='Waiting On', compute='_compute_holder', store=True)
    line_ids = fields.One2many(
        'sale.return.request.line', 'request_id', string='Lines', copy=True)
    picking_ids = fields.One2many(
        'stock.picking', 'return_request_id', string='Return Pickings', readonly=True)
    picking_count = fields.Integer(string='Receipts', compute='_compute_picking_count')
    reject_reason = fields.Text(
        string='Rejection Reason', readonly=True, copy=False, tracking=True)
    amount_total = fields.Monetary(
        string='Total', compute='_compute_amount_total', currency_field='currency_id')

    # ------------------------------------------------------------------
    # Ghi dữ liệu: chặn đổi trạng thái ngoài các nút của quy trình
    # ------------------------------------------------------------------

    def _is_workflow_call(self):
        return self.env.su or self.env.context.get('sale_return_workflow') is _WORKFLOW_TOKEN

    def _workflow_write(self, vals):
        """Cách duy nhất để đổi WORKFLOW_FIELDS. Gọi sau khi đã kiểm trạng thái và quyền."""
        return self.with_context(sale_return_workflow=_WORKFLOW_TOKEN).write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        if not self._is_workflow_call():
            for vals in vals_list:
                if vals.get('state', 'draft') != 'draft' \
                        or vals.get('user_id', self.env.uid) != self.env.uid \
                        or any(vals.get(f) for f in ('approver_id', 'date_approve', 'reject_reason')):
                    raise UserError(_("A return request must be created in draft, by yourself."))
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('sale.return.request') or 'New'
        return super().create(vals_list)

    def write(self, vals):
        if WORKFLOW_FIELDS.intersection(vals) and not self._is_workflow_call():
            raise UserError(_("The status of a return request can only be changed with its buttons."))
        return super().write(vals)

    @api.depends('state')
    def _compute_holder(self):
        for rec in self:
            rec.holder = HOLDER_BY_STATE.get(rec.state, 'none')

    @api.depends('picking_ids')
    def _compute_picking_count(self):
        for rec in self:
            rec.picking_count = len(rec.picking_ids)

    @api.depends('line_ids.price_subtotal')
    def _compute_amount_total(self):
        for rec in self:
            rec.amount_total = sum(rec.line_ids.mapped('price_subtotal'))


    # ------------------------------------------------------------------
    # Nút của quy trình. Ẩn nút trong view chỉ cho gọn: mọi kiểm tra nằm ở đây.
    # ------------------------------------------------------------------

    def _is_return_manager(self):
        return self.env.user.has_group('training_sale_return.group_return_manager')

    def _check_state(self, states, message):
        if any(rec.state not in states for rec in self):
            raise UserError(message)

    def _check_lines_returnable(self):
        for rec in self:
            lines = rec.line_ids.filtered(
                lambda l: float_compare(l.qty_request, 0.0,
                                        precision_rounding=l.product_uom_id.rounding) > 0)
            if not lines:
                raise UserError(_("Please enter at least one quantity to return on %s.", rec.name))
            too_much = lines.filtered(
                lambda l: float_compare(l.qty_request, l.qty_returnable,
                                        precision_rounding=l.product_uom_id.rounding) > 0)
            if too_much:
                raise UserError(_(
                    "You cannot return more than the returnable quantity:\n%s",
                    "\n".join("- %s: %s > %s" % (l.product_id.display_name, l.qty_request,
                                                   l.qty_returnable) for l in too_much)))

    def _get_approvers(self):
        """Người nhận activity duyệt: trưởng nhóm bán hàng của đơn nếu là Return Manager,
        không thì mọi Return Manager. Không bao giờ là người tạo yêu cầu."""
        self.ensure_one()
        managers = self.env.ref('training_sale_return.group_return_manager').users.filtered(
            lambda u: not u.share and u != self.user_id)
        leader = self.sale_order_id.team_id.user_id
        return leader if leader in managers else managers

    def action_submit(self):
        self._check_state(['draft'], _("Only draft requests can be submitted."))
        self._check_lines_returnable()
        self._workflow_write({'state': 'to_approve'})
        for rec in self:
            for approver in rec._get_approvers():
                rec.activity_schedule(
                    'mail.mail_activity_data_todo', user_id=approver.id,
                    summary=_("Approve return %s", rec.name))
        return True

    def action_approve(self):
        if not self._is_return_manager():
            raise AccessError(_("Only return managers can approve return requests."))
        self._check_state(['to_approve'], _("Only requests waiting for approval can be approved."))
        if any(rec.user_id == self.env.user for rec in self):
            raise UserError(_("You cannot approve your own return request."))
        self._workflow_write({
            'state': 'approved',
            'approver_id': self.env.user.id,
            'date_approve': fields.Datetime.now(),
        })
        self.activity_feedback(['mail.mail_activity_data_todo'])
        return True

    def action_open_reject_wizard(self):
        self.ensure_one()
        if not self._is_return_manager():
            raise AccessError(_("Only return managers can reject return requests."))
        self._check_state(['to_approve'], _("Only requests waiting for approval can be rejected."))
        return {
            'type': 'ir.actions.act_window',
            'name': _("Reject Return Request"),
            'res_model': 'sale.return.request.reject',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_request_id': self.id},
        }

    def _do_reject(self, reason):
        """Gọi từ wizard từ chối, sau khi wizard đã kiểm quyền."""
        self._check_state(['to_approve'], _("Only requests waiting for approval can be rejected."))
        self._workflow_write({'state': 'rejected', 'reject_reason': reason})
        self.activity_feedback(['mail.mail_activity_data_todo'])
        for rec in self:
            rec.message_post(body=_("Rejected: %s", reason))

    def _check_owner_or_manager(self):
        if not self._is_return_manager() and any(rec.user_id != self.env.user for rec in self):
            raise AccessError(_("Only the requester or a return manager can do this."))

    def action_reset_draft(self):
        self._check_state(['rejected'], _("Only rejected requests can be edited again."))
        self._check_owner_or_manager()
        self._workflow_write({'state': 'draft', 'reject_reason': False})
        return True

    def action_cancel(self):
        # Ai được huỷ (notes/buoc2_thiet_ke.md mục 7):
        #   draft, to_approve, rejected: người tạo hoặc manager; approved: chỉ manager;
        #   received, done, cancel: không ai.
        self._check_state(['draft', 'to_approve', 'approved', 'rejected'],
                          _("This return request can no longer be cancelled."))
        self._check_owner_or_manager()
        if not self._is_return_manager() and any(rec.state == 'approved' for rec in self):
            raise AccessError(_("Only a return manager can cancel an approved request."))
        if self.picking_ids.filtered(lambda p: p.state == 'done'):
            raise UserError(_("Goods have already been received for this request, it cannot be cancelled."))
        # Kiểm xong mới huỷ phiếu nhập trả chưa xong, rồi mới đổi trạng thái (cùng giao dịch).
        self.picking_ids.filtered(lambda p: p.state != 'cancel').action_cancel()
        self._workflow_write({'state': 'cancel'})
        self.activity_unlink(['mail.mail_activity_data_todo'])
        return True

    # ------------------------------------------------------------------
    # Phiếu nhập trả
    # ------------------------------------------------------------------

    def _get_delivery_picking(self):
        self.ensure_one()
        deliveries = self.sale_order_id.picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing' and p.state == 'done')
        if len(deliveries) != 1:
            # Bản đầu chỉ lo đơn giao một lần (giao nhiều lần là phần cộng điểm).
            raise UserError(_(
                "Order %(order)s has %(count)s done deliveries. Only orders delivered "
                "in exactly one delivery are supported for now.",
                order=self.sale_order_id.name, count=len(deliveries)))
        return deliveries

    def action_create_return(self):
        """Nút "Create Return Picking" (kho): tạo phiếu nhập trả bằng wizard Return của Odoo,
        y như người dùng bấm Return trên phiếu xuất, với đúng số đã duyệt."""
        self.ensure_one()
        self._check_state(['approved'], _("Only approved requests can be received."))
        if self.picking_ids.filtered(lambda p: p.state != 'cancel'):
            raise UserError(_("A return picking already exists for %s.", self.name))
        delivery = self._get_delivery_picking()

        wizard = self.env['stock.return.picking'].with_context(
            active_id=delivery.id, active_ids=delivery.ids, active_model='stock.picking',
        ).create({})
        wizard._onchange_picking_id()  # tự điền các dòng như lúc mở wizard trên giao diện

        # Số cần trả theo dòng đơn bán, quy về đơn vị của sản phẩm (đơn vị của wizard).
        remaining = {
            line.sale_line_id: line.product_uom_id._compute_quantity(
                line.qty_request, line.product_id.uom_id)
            for line in self.line_ids
        }
        for wizard_line in wizard.product_return_moves:
            sale_line = wizard_line.move_id.sale_line_id
            # Một dòng đơn có thể nằm ở nhiều move: chia dần, không vượt số move đó trả được.
            qty = min(remaining.get(sale_line, 0.0), wizard_line.quantity)
            wizard_line.quantity = qty
            if sale_line in remaining:
                remaining[sale_line] -= qty
        too_much = [sol for sol, qty in remaining.items()
                    if float_compare(qty, 0.0, precision_rounding=sol.product_id.uom_id.rounding) > 0]
        if too_much:
            raise UserError(_(
                "These products cannot be returned from %(picking)s in the requested quantity: %(products)s",
                picking=delivery.name,
                products=", ".join(too_much_line.product_id.display_name for too_much_line in too_much)))

        new_picking_id, _picking_type_id = wizard._create_returns()  # hàm lõi tạo phiếu nhập trả
        picking = self.env['stock.picking'].browse(new_picking_id)
        picking.return_request_id = self
        return {
            'type': 'ir.actions.act_window',
            'name': _("Return Picking"),
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': picking.id,
        }

    def action_view_pickings(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('stock.action_picking_tree_all')
        action['domain'] = [('return_request_id', '=', self.id)]
        action['context'] = {'create': False}
        if len(self.picking_ids) == 1:
            action.update({
                'view_mode': 'form',
                'views': [(self.env.ref('stock.view_picking_form').id, 'form')],
                'res_id': self.picking_ids.id,
            })
        return action

    def _update_received_state(self):
        """Gọi từ phiếu kho sau khi validate hoặc huỷ. Yêu cầu sang "received" khi mọi phiếu
        nhập trả đã xong hoặc huỷ, và có ít nhất một phiếu đã nhận hàng."""
        to_receive = self.filtered(
            lambda r: r.state == 'approved'
            and r.picking_ids
            and all(p.state in ('done', 'cancel') for p in r.picking_ids)
            and any(p.state == 'done' for p in r.picking_ids))
        if not to_receive:
            return
        to_receive._workflow_write({'state': 'received'})
        # Báo kế toán (notes/buoc2_thiet_ke.md mục 8). Activity đóng khi Hoàn tất.
        accountants = self.env.ref('account.group_account_invoice').users.filtered(lambda u: not u.share)
        for rec in to_receive:
            for accountant in accountants:
                rec.activity_schedule(
                    'mail.mail_activity_data_todo', user_id=accountant.id,
                    summary=_("Credit note for return %s", rec.name))

    def _check_done_rights(self):
        if not (self._is_return_manager()
                or self.env.user.has_group('account.group_account_invoice')):
            raise AccessError(_("Only accountants or return managers can close return requests."))

    def action_done(self):
        """Nút "Mark as Done". Module _refund đè hàm này, kiểm hoá đơn giảm trước super()."""
        self._check_done_rights()
        self._check_state(['received'], _("Only received requests can be marked as done."))
        self._workflow_write({'state': 'done'})
        self.activity_feedback(['mail.mail_activity_data_todo'])
        return True


class SaleReturnRequestLine(models.Model):
    _name = 'sale.return.request.line'
    _description = 'Sales Return Request Line'
    _order = 'request_id, id'

    _sql_constraints = [
        ('qty_request_positive', 'CHECK(qty_request >= 0)',
         'Quantity to return cannot be negative.'),
        ('sale_line_unique', 'UNIQUE(request_id, sale_line_id)',
         'Each order line can appear only once in a request.'),
    ]

    request_id = fields.Many2one(
        'sale.return.request', string='Return Request', required=True,
        ondelete='cascade', index=True)
    sale_line_id = fields.Many2one(
        'sale.order.line', string='Order Line', required=True, ondelete='restrict',
        domain="[('order_id', '=', parent.sale_order_id), ('display_type', '=', False)]")
    product_id = fields.Many2one(
        related='sale_line_id.product_id', string='Product', store=True)
    product_uom_id = fields.Many2one(
        related='sale_line_id.product_uom', string='Unit of Measure')
    qty_delivered = fields.Float(
        related='sale_line_id.qty_delivered', string='Delivered',
        digits='Product Unit of Measure')
    qty_returnable = fields.Float(
        string='Returnable', compute='_compute_qty_returnable',
        digits='Product Unit of Measure')
    qty_request = fields.Float(
        string='Quantity to Return', digits='Product Unit of Measure', default=0.0)
    # Thêm theo notes/buoc2_thiet_ke.md mục 2: số kho thực nhận và chênh lệch với số đã duyệt.
    qty_received = fields.Float(
        string='Received', compute='_compute_qty_received',
        digits='Product Unit of Measure')
    qty_diff = fields.Float(
        string='Difference', compute='_compute_qty_received',
        digits='Product Unit of Measure',
        help="Approved quantity minus quantity actually received by the warehouse.")
    price_unit = fields.Float(
        related='sale_line_id.price_unit', string='Unit Price', digits='Product Price')
    discount = fields.Float(related='sale_line_id.discount', string='Discount (%)')
    currency_id = fields.Many2one(related='request_id.currency_id', string='Currency')
    price_subtotal = fields.Monetary(
        string='Subtotal', compute='_compute_price_subtotal', currency_field='currency_id')
    company_id = fields.Many2one(
        related='request_id.company_id', string='Company', store=True)

    @api.depends('sale_line_id.qty_delivered', 'qty_request')
    def _compute_qty_returnable(self):
        for line in self:
            # sudo: CSKH chỉ thấy yêu cầu của mình (record rule), nhưng số còn trả được
            # phải trừ cả yêu cầu đang mở của người khác. Chỉ đọc số lượng, không ghi gì.
            others = self.sudo().search([
                ('sale_line_id', '=', line.sale_line_id.id),
                ('request_id.state', 'in', OPEN_STATES),
                ('id', '!=', line._origin.id),
            ])
            # Không trừ yêu cầu đã "received": qty_delivered đã tự giảm khi nhập trả xong.
            line.qty_returnable = line.sale_line_id.qty_delivered - sum(others.mapped('qty_request'))

    @api.depends('qty_request', 'sale_line_id', 'request_id.picking_ids.move_ids.state',
                 'request_id.picking_ids.move_ids.quantity_done')
    def _compute_qty_received(self):
        for line in self:
            moves = line.request_id.picking_ids.move_ids.filtered(
                lambda m: m.state == 'done' and m.sale_line_id == line.sale_line_id)
            line.qty_received = sum(
                m.product_uom._compute_quantity(m.quantity_done, line.product_uom_id)
                for m in moves)
            line.qty_diff = line.qty_request - line.qty_received

    @api.depends('qty_request', 'price_unit', 'discount')
    def _compute_price_subtotal(self):
        for line in self:
            line.price_subtotal = line.qty_request * line.price_unit * (1 - line.discount / 100.0)

    # Dòng chỉ sửa được khi yêu cầu còn nháp. Chặn trong Python, view chỉ ẩn cho gọn.
    def _check_request_draft(self):
        if any(line.request_id.state != 'draft' for line in self):
            raise UserError(_("Return lines can only be changed while the request is in draft."))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._check_request_draft()
        return lines

    def write(self, vals):
        self._check_request_draft()
        return super().write(vals)

    def unlink(self):
        self._check_request_draft()
        return super().unlink()
