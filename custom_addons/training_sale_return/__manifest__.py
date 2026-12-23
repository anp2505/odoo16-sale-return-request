{
    'name': 'Sale Return Approval',
    'version': '16.0.1.0.0',
    'summary': 'Sales return requests with approval, return picking (training)',
    'category': 'Sales/Sales',
    'author': 'Team Dev Odoo',
    'license': 'LGPL-3',
    # sale_stock kéo theo sale, stock, stock_account, account
    'depends': ['sale_stock'],
    # Thứ tự nạp: security -> csv -> data -> wizard -> views -> menus.
    'data': [
        'security/sale_return_security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence_data.xml',
        'data/sale_return_reason_data.xml',
        'wizard/sale_return_request_reject_views.xml',
        'views/sale_return_request_views.xml',
        'views/sale_return_reason_views.xml',
        'views/sale_order_views.xml',
        'views/stock_picking_views.xml',
        'views/menus.xml',
    ],
    'application': True,
    'installable': True,
    'auto_install': False,
}
