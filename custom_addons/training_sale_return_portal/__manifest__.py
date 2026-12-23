{
    'name': 'Sale Return Portal',
    'version': '16.0.1.0.0',
    'summary': 'Customers submit return requests from the portal (bonus)',
    'category': 'Sales/Sales',
    'author': 'Team Dev Odoo',
    'license': 'LGPL-3',
    'depends': ['training_sale_return', 'portal'],
    # Thứ tự nạp: security -> csv -> views.
    'data': [
        'security/portal_security.xml',
        'security/ir.model.access.csv',
        'views/sale_return_request_views.xml',
        'views/portal_templates.xml',
    ],
    'installable': True,
    'auto_install': False,
}
