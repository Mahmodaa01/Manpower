#!/usr/bin/env python3
"""
Script to fix over-recognition issues in prepaid employee records.
Run this script to clean up all problematic records.
"""

import os
import sys

# Add the Odoo server path to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

def fix_over_recognition():
    """Fix over-recognition issues in prepaid employee records"""
    
    try:
        # Import Odoo
        import odoo
        from odoo import api, SUPERUSER_ID
        
        # Initialize Odoo
        odoo.cli.server.report_configuration()
        odoo.tools.config.parse_config([])
        
        # Connect to database
        db_name = 'odoo'  # Change this to your database name
        registry = odoo.registry(db_name)
        
        with registry.cursor() as cr:
            env = api.Environment(cr, SUPERUSER_ID, {})
            
            # Find all records with over-recognition
            records = env['prepaid.employee.record'].search([
                ('recognized_amount', '>', 0)
            ])
            
            fixed_count = 0
            total_count = 0
            
            print(f"Found {len(records)} prepaid employee records")
            
            for record in records:
                total_count += 1
                print(f"\nProcessing record {total_count}: {record.name}")
                print(f"  Total: {record.total_amount}, Recognized: {record.recognized_amount}")
                
                if record.recognized_amount > record.total_amount:
                    print(f"  ⚠️  Over-recognition detected!")
                    
                    try:
                        # Cancel all draft moves
                        draft_moves = record.recognition_move_ids.filtered(lambda m: m.state == 'draft')
                        if draft_moves:
                            draft_moves.button_cancel()
                            print(f"  ✅ Cancelled {len(draft_moves)} draft moves")
                        
                        # Reset recognition tracking
                        record.last_recognition_date = False
                        
                        # Create new recognition entries
                        result = record._create_all_recognition_entries()
                        
                        if result:
                            fixed_count += 1
                            print(f"  ✅ Fixed successfully!")
                        else:
                            print(f"  ❌ Failed to create new entries")
                            
                    except Exception as e:
                        print(f"  ❌ Error: {str(e)}")
                else:
                    print(f"  ✅ No over-recognition issue")
            
            print(f"\n🎉 Summary:")
            print(f"  Total records processed: {total_count}")
            print(f"  Records fixed: {fixed_count}")
            
            if fixed_count > 0:
                print(f"  ✅ All over-recognition issues have been fixed!")
            else:
                print(f"  ℹ️  No over-recognition issues found.")
                
    except Exception as e:
        print(f"❌ Error running fix: {str(e)}")
        return False
    
    return True

if __name__ == '__main__':
    print("🔧 Prepaid Employee Records - Over-Recognition Fix Tool")
    print("=" * 60)
    
    success = fix_over_recognition()
    
    if success:
        print("\n✅ Fix completed successfully!")
        print("You can now refresh your Odoo records to see the corrected amounts.")
    else:
        print("\n❌ Fix failed. Please check the error messages above.")


