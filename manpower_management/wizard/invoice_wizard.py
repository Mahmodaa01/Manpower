from odoo import models, fields, api, _
from odoo.exceptions import UserError

class AssignmentInvoiceWizard(models.TransientModel):
    _name = 'assignment.invoice.wizard'
    _description = 'Generate Assignment Invoices'

    def action_generate_invoices(self):
        Assignment = self.env['employee.assignment']
        assignments = Assignment.search([
            ('state', '=', 'confirmed'),
            ('invoice_created', '=', False),
            ('end_date', '<=', fields.Date.today())
        ])
        
        
        if not assignments:
            raise UserError(_('No assignments found that are ready for invoicing.'))
        
        invoices_created = 0
        for assignment in assignments:
            if not assignment.product_id:
                raise UserError(_('No product set for assignment: %s') % assignment.name)
            
            invoice_lines = []
            
            if assignment.total_attended_hours > 0:
                invoice_lines.append({
                    'product_id': assignment.product_id.id,
                    'total_attended_hours': assignment.total_attended_hours,
                    'attended_amount': assignment.attended_amount,
                    'price_unit': assignment.product_id.list_price,
                })
            
            if assignment.total_overtime_hours > 0:
                invoice_lines.append({
                    'overtime_product_id': assignment.overtime_product_id.id,
                    'total_overtime_hours': assignment.total_overtime_hours,
                    'overtime_amount': assignment.overtime_amount,
                    'price_unit': assignment.overtime_product_id.list_price,
                })
            
            invoice_vals = {
                'move_type': 'out_invoice',
                'partner_id': assignment.partner_id.id,
                'project_id': assignment.project_id.id,
                'invoice_line_ids': [(0, 0, invoice_line) for invoice_line in invoice_lines],
                'invoice_origin': assignment.name,
            }
            invoice = self.env['account.move'].create(invoice_vals)
            assignment.write({
                'invoice_id': invoice.id,
                'invoice_created': True
            })
            invoices_created += 1
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Success'),
                'message': _('%d invoices have been generated successfully.') % invoices_created,
                'type': 'success',
                'sticky': False,
            }
        }
