# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class FixOverRecognitionWizard(models.TransientModel):
    _name = 'fix.over.recognition.wizard'
    _description = 'Fix Over-Recognition Issues'

    def action_fix_all_records(self):
        """Fix all records with over-recognition issues"""
        # Find all records with over-recognition
        records = self.env['prepaid.employee.record'].search([
            ('recognized_amount', '>', 0)
        ])
        
        fixed_count = 0
        total_count = len(records)
        
        for record in records:
            if record.recognized_amount > record.total_amount:
                try:
                    # Cancel draft moves
                    draft_moves = record.recognition_move_ids.filtered(lambda m: m.state == 'draft')
                    if draft_moves:
                        draft_moves.button_cancel()
                    
                    # Reset tracking
                    record.last_recognition_date = False
                    
                    # Create new entries
                    result = record._create_all_recognition_entries()
                    
                    if result:
                        fixed_count += 1
                        record.message_post(
                            body=_('Over-recognition issue fixed automatically.'),
                            message_type='notification'
                        )
                        
                except Exception as e:
                    record.message_post(
                        body=_('Error fixing record: %s', str(e)),
                        message_type='notification'
                    )
        
        # Show result
        if fixed_count > 0:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Success',
                    'message': f'Fixed {fixed_count} out of {total_count} records with over-recognition issues.',
                    'type': 'success',
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Info',
                    'message': 'No over-recognition issues found.',
                    'type': 'info',
                }
            }


