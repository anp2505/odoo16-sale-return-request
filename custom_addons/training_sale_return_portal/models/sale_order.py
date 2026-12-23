from odoo import models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _get_portal_return_lines(self):
        """Dòng đơn còn trả được, cho trang portal: [(dòng đơn, số còn trả được)].

        Dùng lại `qty_returnable` của dòng yêu cầu (đã trừ yêu cầu đang mở của mọi người),
        nên công thức chỉ nằm ở một chỗ. Gọi trên bản ghi sudo.
        """
        self.ensure_one()
        Line = self.env['sale.return.request.line'].sudo()
        result = []
        for sol in self.order_line.filtered(lambda l: not l.display_type and l.qty_delivered > 0):
            returnable = Line.new({'sale_line_id': sol.id}).qty_returnable
            if returnable > 0:
                result.append((sol, returnable))
        return result
