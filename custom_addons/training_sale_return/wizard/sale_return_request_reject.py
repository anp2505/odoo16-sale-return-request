from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class SaleReturnRequestReject(models.TransientModel):
    _name = 'sale.return.request.reject'
    _description = 'Reject Return Request'

    request_id = fields.Many2one(
        'sale.return.request', string='Return Request', required=True, readonly=True)
    reason = fields.Text(string='Reason', required=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'request_id' in fields_list and not res.get('request_id') \
                and self.env.context.get('active_model') == 'sale.return.request':
            res['request_id'] = self.env.context.get('active_id')
        return res

    def action_confirm(self):
        self.ensure_one()
        # Kiểm lại ở đây: ai biết tên hàm vẫn gọi thẳng được, không cần qua nút.
        if not self.env.user.has_group('training_sale_return.group_return_manager'):
            raise AccessError(_("Only return managers can reject return requests."))
        self.request_id._do_reject(self.reason)
        return {'type': 'ir.actions.act_window_close'}
