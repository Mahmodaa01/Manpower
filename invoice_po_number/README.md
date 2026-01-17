# Invoice PO Number Module

This module adds a PO Number field to customer invoices (out invoices only) and displays it in both English and Arabic invoice reports.

## Features

- **PO Number Field**: Adds a PO Number field to customer invoices
- **Invoice Reports**: Displays the PO Number in PDF invoice reports
- **Bilingual Support**: Shows the field in both English and Arabic
- **Saudi Arabia Compatible**: Works with the Saudi Arabia accounting module
- **Conditional Display**: Only shows for out invoices (customer invoices)

## Installation

1. Place this module in your `custom_addons` directory
2. Update the addons list in Odoo
3. Install the "Invoice PO Number" module from the Apps menu

## Usage

### Adding PO Number to Invoices

1. Go to **Accounting > Customers > Invoices**
2. Create or edit a customer invoice
3. You will see a new "PO Number" field in the invoice form
4. Enter the purchase order number
5. Save the invoice

### Viewing PO Number in Reports

1. Open any customer invoice
2. Click "Print" or "Send & Print"
3. The PO Number will appear in the PDF report in both English and Arabic

## Technical Details

### Dependencies

- `account` - Base accounting module
- `l10n_sa` - Saudi Arabia accounting module
- `l10n_gcc_invoice` - GCC invoice template

### Files Structure

```
invoice_po_number/
├── __init__.py
├── __manifest__.py
├── README.md
├── models/
│   ├── __init__.py
│   └── account_move.py
└── views/
    ├── account_move_views.xml
    └── report_invoice.xml
```

### Model Extensions

- Extends `account.move` model to add `po_number` field
- Field is only visible for `out_invoice` move types

### View Extensions

- Invoice form view: Adds PO Number field
- Invoice tree view: Adds PO Number column
- Invoice search view: Adds PO Number filter
- Invoice report templates: Adds PO Number to PDF reports

## Field Details

- **Field Name**: `po_number`
- **Type**: Char (Text)
- **Copy**: False (not copied when duplicating)
- **Tracking**: True (changes are tracked)
- **Visibility**: Only for out invoices (customer invoices)

## Report Integration

The PO Number appears in the invoice PDF reports:
- English: "PO Number: [value]"
- Arabic: "رقم أمر الشراء: [value]"

The field is positioned after the due date in the invoice information section.

## Compatibility

- Odoo 18.0
- Saudi Arabia accounting module
- GCC invoice templates
- All standard invoice workflows

## Support

For support or questions, please contact your system administrator or the module developer. 