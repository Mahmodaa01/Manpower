# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Invoice PO Number',
    'version': '1.0',
    'category': 'Accounting',
    'summary': 'Add PO Number field to customer invoices',
    'description': """
        This module adds a PO Number field to customer invoices (out invoices only).
        The PO Number field is displayed in both English and Arabic invoice reports.
        
        Features:
        - PO Number field added to customer invoices
        - Field appears in invoice PDF reports
        - Supports both English and Arabic invoice templates
        - Compatible with Saudi Arabia accounting module
    """,
    'author': 'Your Company',
    'website': 'https://www.yourcompany.com',
    'depends': [
        'account',
        'l10n_sa',  # Saudi Arabia accounting module
        'l10n_gcc_invoice',  # GCC invoice template
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/account_move_views.xml',
        'views/report_invoice.xml',
    ],
    
    'installable': True,
    'auto_install': False,
    'application': False,
    'license': 'LGPL-3',
} 