from odoo import api, fields, models


class SaleReturnRequest(models.Model):
    _name = 'sale.return.request'
    _inherit = ['sale.return.request', 'portal.mixin']

    origin = fields.Selection(
        [('backend', 'Backend'), ('portal', 'Portal')], string='Source',
        default='backend', readonly=True, copy=False,
        help="Portal: the customer submitted the request; backend: created by staff.")

    def _compute_access_url(self):
        super()._compute_access_url()
        for rec in self:
            rec.access_url = '/my/returns/%s' % rec.id
