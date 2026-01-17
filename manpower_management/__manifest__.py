{
    'name': 'Manpower Management',
    'version': '1.0',
    'summary': 'Full-Cycle Manpower Management System',
    'description': 'Track employee deployments, generate service invoices, and provide unified dashboard for HR, Sales, and Finance.',
    'author': 'Your Company',
    'category': 'Human Resources',
    'depends': ['hr', 'account', 'sale', 'base', 'product', 'analytic', 'invoice_po_number', 'Prepaid_Employee_Costs','hr_attendance'],
    'data': [
        'security/ir.model.access.csv',
        'security/manpower_security.xml',
        'data/service_products.xml',
        'views/employee_assignment_views.xml',
        'views/hr_employee_views.xml',
        'views/res_partner_views.xml',
        'views/project_views.xml',
        'views/manpower_dashboard_views.xml',
        'views/manpower_menu.xml',
        'wizard/invoice_wizard_views.xml',
    ],
    'assets': {
        'web.assets_backend': ['manpower_management/static/src/project.css']
    },
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
} 