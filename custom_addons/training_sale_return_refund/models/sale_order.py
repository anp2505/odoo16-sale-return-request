from odoo import models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _get_invoiceable_lines(self, final=False):
        # Sau super(): để Odoo tính danh sách dòng trước, rồi mới lọc theo yêu cầu.
        lines = super()._get_invoiceable_lines(final=final)
        request_id = self.env.context.get('return_request_id')
        if not request_id:
            return lines  # không phải từ yêu cầu trả hàng: Odoo chạy như cũ
        request = self.env['sale.return.request'].browse(request_id)
        # qty_to_invoice < 0: dòng đã trả nhưng chưa từng xuất hoá đơn có qty_to_invoice > 0,
        # nếu không lọc thì _create_invoices(final=True) sinh hoá đơn bán thường, không phải hoá đơn giảm.
        return lines.filtered(
            lambda l: l in request.line_ids.sale_line_id and l.qty_to_invoice < 0)
