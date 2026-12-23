from odoo import fields, models


class SaleReturnReason(models.Model):
    _name = 'sale.return.reason'
    _description = 'Sales Return Reason'
    _order = 'sequence, id'

    name = fields.Char(string='Reason', required=True, translate=True)
    sequence = fields.Integer(string='Sequence', default=10)
    active = fields.Boolean(string='Active', default=True)
    description = fields.Text(string='Description', help="When to choose this reason.")
