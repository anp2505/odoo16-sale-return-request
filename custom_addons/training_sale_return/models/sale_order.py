from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


# Ai có quyền đọc sale.return.request (xem ir.model.access.csv). Người khác mở đơn bán
# thì không thấy hai field này, thay vì bị AccessError khi form tính return_request_count.
RETURN_READ_GROUPS = ('training_sale_return.group_return_user,'
                      'stock.group_stock_user,account.group_account_invoice')


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    return_request_ids = fields.One2many(
        'sale.return.request', 'sale_order_id', string='Return Requests',
        groups=RETURN_READ_GROUPS)
    return_request_count = fields.Integer(
        string='Return Request Count', compute='_compute_return_request_count',
        groups=RETURN_READ_GROUPS)

    @api.depends('return_request_ids')
    def _compute_return_request_count(self):
        for order in self:
            order.return_request_count = len(order.return_request_ids)

    def action_open_return_request(self):
        """Nút "Return Request": mở form yêu cầu mới, chưa tạo bản ghi nào.

        Giá trị mặc định truyền qua context, người dùng bấm Discard thì không có rác trong DB.
        """
        self.ensure_one()
        if self.state != 'sale':
            raise UserError(_("Only confirmed sales orders can be returned."))
        lines = [
            Command.create({'sale_line_id': sol.id})  # qty_request để CSKH tự gõ
            for sol in self.order_line
            if not sol.display_type and sol.qty_delivered > 0
        ]
        if not lines:
            raise UserError(_("Nothing has been delivered on this order yet."))
        return {
            'type': 'ir.actions.act_window',
            'name': _("Return Request"),
            'res_model': 'sale.return.request',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_sale_order_id': self.id,
                'default_line_ids': lines,
            },
        }

    def action_view_return_requests(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'training_sale_return.action_sale_return_request')
        action['domain'] = [('sale_order_id', '=', self.id)]
        action['context'] = {'default_sale_order_id': self.id}
        if self.return_request_count == 1:
            action.update({
                'view_mode': 'form',
                'views': [(False, 'form')],
                'res_id': self.return_request_ids.id,
            })
        return action
