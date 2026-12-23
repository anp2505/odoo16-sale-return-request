from odoo import fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    # copy=True (khác PDF): khi kho nhận thiếu và chọn "Create Backorder", Odoo tạo
    # phiếu backorder bằng copy(). Phiếu mới phải vẫn gắn về yêu cầu, để yêu cầu chỉ
    # sang "received" khi mọi phiếu nhập trả đã xong (notes/buoc2_thiet_ke.md mục 1).
    # Wizard Return cũng dùng copy(): chặn ở stock.return.picking (wizard/stock_return_picking.py).
    return_request_id = fields.Many2one(
        'sale.return.request', string='Return Request',
        readonly=True, copy=True, index=True, ondelete='set null')

    def _action_done(self):
        # Sau super(): lúc này phiếu đã done, tồn kho đã cộng, qty_delivered của đơn bán
        # đã tính lại, và phiếu backorder (nếu có) đã được tạo. Đặt trước super() thì
        # validate lỗi (vd. thiếu lô) mà yêu cầu đã đổi trạng thái, và chưa biết có backorder.
        res = super()._action_done()
        self.return_request_id._update_received_state()
        return res

    def action_cancel(self):
        # Kho nhận một phần, tạo backorder rồi huỷ phiếu backorder: phần còn lại sẽ không
        # về nữa, yêu cầu phải sang "received" theo số đã nhận thay vì kẹt ở "approved".
        res = super().action_cancel()
        self.return_request_id._update_received_state()
        return res
