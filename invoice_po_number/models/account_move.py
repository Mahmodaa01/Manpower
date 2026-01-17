# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models, api


class AccountMove(models.Model):
    _inherit = 'account.move'

    po_number = fields.Char(
        string='PO Number',
        copy=False,
        tracking=True,
        help="Purchase Order Number for this invoice",
        domain="[('move_type', '=', 'out_invoice')]",
        required=True,
    )
    
    po_expire_date = fields.Date(
        string='PO Expire Date',
        copy=False,
        tracking=True,
        help="Purchase Order Expire Date for this invoice",
        domain="[('move_type', '=', 'out_invoice')]",
        required=True,
    )
    
    project_id = fields.Char(
        string='Project',
        copy=False,
        tracking=True,
        help="Project for this invoice",
        domain="[('move_type', '=', 'out_invoice')]",
        required=True,
    )
    
    service_description = fields.Char(
        string='Service Description',
        copy=False,
        tracking=True,
        help="Service Description for this invoice",
        domain="[('move_type', '=', 'out_invoice')]",
        required=True,
    )
    

    


    def _get_po_number_domain(self):
        """Return domain to show PO Number field only for out invoices"""

        return [('move_type', '=', 'out_invoice')] 




