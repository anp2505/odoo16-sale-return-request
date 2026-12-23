from odoo import models


class StockReturnPicking(models.TransientModel):
    _inherit = 'stock.return.picking'

    def _prepare_picking_default_values(self):
        # _create_returns() tạo phiếu trả bằng picking_id.copy(): vì return_request_id có
        # copy=True, trả hàng ngược lại từ chính phiếu nhập trả sẽ kéo theo yêu cầu.
        # Phiếu mới không thuộc yêu cầu nào; action_create_return tự gắn sau.
        vals = super()._prepare_picking_default_values()
        vals['return_request_id'] = False
        return vals
