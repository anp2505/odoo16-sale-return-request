from odoo import _, http
from odoo.exceptions import AccessError, MissingError, UserError
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager


class SaleReturnPortal(CustomerPortal):

    # ------------------------------------------------------------------
    # Trang chủ /my: số yêu cầu trả hàng
    # ------------------------------------------------------------------

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'return_count' in counters:
            Request = request.env['sale.return.request']
            values['return_count'] = Request.search_count([]) \
                if Request.check_access_rights('read', raise_exception=False) else 0
        return values

    # ------------------------------------------------------------------
    # Danh sách và chi tiết
    # ------------------------------------------------------------------

    def _get_return_searchbar_sortings(self):
        return {
            'date': {'label': _('Request Date'), 'order': 'date_request desc, id desc'},
            'name': {'label': _('Reference'), 'order': 'name desc'},
            'state': {'label': _('Status'), 'order': 'state'},
        }

    @http.route(['/my/returns', '/my/returns/page/<int:page>'], type='http', auth='user', website=True)
    def portal_my_returns(self, page=1, sortby=None, **kw):
        Request = request.env['sale.return.request']
        sortings = self._get_return_searchbar_sortings()
        sortby = sortby if sortby in sortings else 'date'
        # Record rule của nhóm portal đã giới hạn theo khách hàng.
        pager = portal_pager(
            url='/my/returns', url_args={'sortby': sortby},
            total=Request.search_count([]), page=page, step=self._items_per_page)
        returns = Request.search(
            [], order=sortings[sortby]['order'],
            limit=self._items_per_page, offset=pager['offset'])
        values = self._prepare_portal_layout_values()
        values.update({
            'returns': returns.sudo(),
            'page_name': 'return',
            'pager': pager,
            'default_url': '/my/returns',
            'searchbar_sortings': sortings,
            'sortby': sortby,
        })
        return request.render('training_sale_return_portal.portal_my_returns', values)

    @http.route('/my/returns/<int:request_id>', type='http', auth='user', website=True)
    def portal_return_page(self, request_id, access_token=None, **kw):
        try:
            return_sudo = self._document_check_access(
                'sale.return.request', request_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')
        values = self._prepare_portal_layout_values()
        values.update({
            'return_request': return_sudo,
            'page_name': 'return',
            'can_cancel': return_sudo.state == 'to_approve'
                          and return_sudo.user_id == request.env.user,
            'message': kw.get('message'),
        })
        return request.render('training_sale_return_portal.portal_return_page', values)

    @http.route('/my/returns/<int:request_id>/cancel', type='http', auth='user',
                methods=['POST'], website=True)
    def portal_return_cancel(self, request_id, access_token=None, **kw):
        try:
            return_sudo = self._document_check_access(
                'sale.return.request', request_id, access_token=access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')
        # return_sudo.env.user vẫn là khách: action_cancel của lõi kiểm "người tạo hoặc manager".
        try:
            if return_sudo.state != 'to_approve':
                raise UserError(_("Only requests waiting for approval can be cancelled."))
            with request.env.cr.savepoint():
                return_sudo.action_cancel()
        except (AccessError, UserError):
            return request.redirect('/my/returns/%s?message=cancel_failed' % return_sudo.id)
        return request.redirect('/my/returns/%s?message=cancelled' % return_sudo.id)

    # ------------------------------------------------------------------
    # Gửi yêu cầu từ một đơn bán
    # ------------------------------------------------------------------

    def _get_order_for_return(self, order_id):
        """Đơn bán của khách (kiểm quyền như trang đơn hàng). Trả về None nếu không hợp lệ."""
        try:
            order_sudo = self._document_check_access('sale.order', order_id)
        except (AccessError, MissingError):
            return None
        return order_sudo if order_sudo.state == 'sale' else None

    def _render_return_form(self, order_sudo, error=None, posted=None):
        values = self._prepare_portal_layout_values()
        values.update({
            'return_order': order_sudo,
            'return_lines': order_sudo._get_portal_return_lines(),
            'reasons': request.env['sale.return.reason'].sudo().search([]),
            'page_name': 'return',
            'error': error,
            'posted': posted or {},
        })
        return request.render('training_sale_return_portal.portal_return_form', values)

    @http.route('/my/orders/<int:order_id>/return', type='http', auth='user', website=True)
    def portal_return_form(self, order_id, **kw):
        order_sudo = self._get_order_for_return(order_id)
        if not order_sudo:
            return request.redirect('/my')
        return self._render_return_form(order_sudo)

    @http.route('/my/orders/<int:order_id>/return/submit', type='http', auth='user',
                methods=['POST'], website=True)
    def portal_return_submit(self, order_id, **post):
        order_sudo = self._get_order_for_return(order_id)
        if not order_sudo:
            return request.redirect('/my')

        returnable = {sol.id: qty for sol, qty in order_sudo._get_portal_return_lines()}
        line_vals = []
        try:
            for sol_id in returnable:
                qty = float(post.get('qty_%s' % sol_id) or 0.0)
                if qty < 0:
                    raise ValueError
                if qty > 0:
                    line_vals.append((0, 0, {'sale_line_id': sol_id, 'qty_request': qty}))
        except ValueError:
            return self._render_return_form(
                order_sudo, error=_("Please enter valid quantities."), posted=post)

        reason_id = post.get('reason_id') or ''
        reason = request.env['sale.return.reason'].sudo().search(
            [('id', '=', int(reason_id) if reason_id.isdigit() else 0)])
        if not reason:
            return self._render_return_form(
                order_sudo, error=_("Please choose a return reason."), posted=post)
        if not line_vals:
            return self._render_return_form(
                order_sudo, error=_("Please enter a quantity to return for at least one product."),
                posted=post)

        # Tạo bằng sudo nhưng env.user vẫn là khách: lõi ghi khách làm người tạo yêu cầu,
        # và "người tạo không tự duyệt" vẫn đúng. Vẫn phải qua Return Manager duyệt.
        try:
            with request.env.cr.savepoint():
                return_sudo = request.env['sale.return.request'].sudo().create({
                    'sale_order_id': order_sudo.id,
                    'reason_id': reason.id,
                    'note': (post.get('note') or '').strip() or False,
                    'origin': 'portal',
                    'line_ids': line_vals,
                })
                return_sudo.action_submit()
        except UserError as e:
            # Savepoint đã huỷ: không để lại bản nháp.
            return self._render_return_form(order_sudo, error=e.args[0], posted=post)
        return_sudo.message_post(body=_("Submitted by the customer from the portal."))
        return request.redirect('/my/returns/%s?message=submitted' % return_sudo.id)
