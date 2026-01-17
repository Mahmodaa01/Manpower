# -*- coding: utf-8 -*-
{
    'name': 'Prepaid Costs Management',
    'version': '18.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Manage prepaid costs for employees and non-employees with automatic expense recognition',
    'description': """
        Prepaid Costs Management
        ========================
        
        This module provides comprehensive management of prepaid costs for both employees and non-employees such as:
        * Employee salaries and allowances
        * Employee training fees
        * Contractor and consultant costs
        * Other business partner expenses
        
        Key Features:
        * Create prepaid cost models with configurable recognition periods
        * Automatic monthly expense recognition via journal entries
        * Employee and non-employee cost tracking
        * Vendor bill integration for prepaid cost creation
        * Dashboard for monitoring prepaid cost status
        * Reporting with filtering capabilities
        * Early termination handling for departures
        
        Workflow:
        1. Create prepaid cost models in Configuration
        2. Select employee/partner and model when creating vendor bills
        3. System automatically creates prepaid records
        4. Monthly cron job posts expense recognition entries
        5. Monitor progress through dashboard and reports
    """,
    'author': 'FCC Computing',
    'website': '',
    'depends': [
        'base',
        'account',
        'hr',
        'mail',
        'account_accountant',
    ],
    'data': [
        'security/ir.model.access.csv',
        'data/prepaid_employee_costs_data.xml',
        'views/prepaid_cost_model_views.xml',
        'views/prepaid_employee_record_views.xml',
        'views/prepaid_non_employee_record_views.xml',
        'views/account_move_views.xml',
        'views/fix_over_recognition_wizard_views.xml',
        'views/menu_views.xml',
        'wizard/prepaid_termination_wizard_views.xml',
        'reports/prepaid_employee_costs_report.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'Prepaid_Employee_Costs/static/src/js/dashboard.js',
            'Prepaid_Employee_Costs/static/src/css/dashboard.css',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'LGPL-3',
    'sequence': 95,
}
