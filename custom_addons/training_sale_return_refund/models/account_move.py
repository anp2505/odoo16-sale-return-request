from odoo import fields, models

# Kho có quyền đọc yêu cầu nhưng không đọc được account.move. Field nối hai bên chỉ hiện với
# người đọc được cả hai, nếu không form yêu cầu của kho báo AccessError.
REFUND_READ_GROUPS = 'training_sale_return.group_return_user,account.group_account_invoice'


class AccountMove(models.Model):
    _inherit = 'account.move'

    return_request_id = fields.Many2one(
        'sale.return.request', string='Return Request', readonly=True, copy=False,
        index=True, ondelete='set null', groups=REFUND_READ_GROUPS)
