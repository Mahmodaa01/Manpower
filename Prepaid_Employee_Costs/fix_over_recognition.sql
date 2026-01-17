-- SQL script to fix over-recognition issues
-- Run this in your database to clean up problematic prepaid records

-- Step 1: See current problematic records
SELECT 
    id, 
    name, 
    total_amount, 
    recognized_amount,
    remaining_amount,
    state,
    'OVER-RECOGNITION' as issue
FROM prepaid_employee_record 
WHERE recognized_amount > total_amount;

-- Step 2: Cancel all draft recognition moves for problematic records
UPDATE account_move 
SET state = 'cancel'
WHERE prepaid_employee_record_id IN (
    SELECT id FROM prepaid_employee_record 
    WHERE recognized_amount > total_amount
) 
AND state = 'draft';

-- Step 3: Delete draft moves completely (more thorough cleanup)
DELETE FROM account_move 
WHERE prepaid_employee_record_id IN (
    SELECT id FROM prepaid_employee_record 
    WHERE recognized_amount > total_amount
) 
AND state = 'draft';

-- Step 4: Reset recognition tracking for problematic records
UPDATE prepaid_employee_record 
SET last_recognition_date = NULL
WHERE recognized_amount > total_amount;

-- Step 5: Verify the fix
SELECT 
    id, 
    name, 
    total_amount, 
    recognized_amount,
    remaining_amount,
    state,
    CASE 
        WHEN recognized_amount > total_amount THEN 'STILL HAS ISSUE'
        ELSE 'FIXED'
    END as status
FROM prepaid_employee_record 
WHERE id IN (
    SELECT id FROM prepaid_employee_record 
    WHERE recognized_amount > total_amount
);

-- Note: After running this, you'll need to manually create new recognition entries
-- through the Odoo interface or wait for the system to recreate them
