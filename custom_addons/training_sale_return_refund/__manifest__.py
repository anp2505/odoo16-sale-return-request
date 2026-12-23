{
    'name': 'Sale Return Approval - Credit Note',
    'version': '16.0.1.0.0',
    'summary': 'Credit note and refund check for sales return requests (training)',
    'category': 'Sales/Sales',
    'author': 'Team Dev Odoo',
    'license': 'LGPL-3',
    'depends': ['training_sale_return'],
    'data': [
        'views/sale_return_request_views.xml',
        'views/account_move_views.xml',
    ],
    'installable': True,
    'auto_install': False,
}
